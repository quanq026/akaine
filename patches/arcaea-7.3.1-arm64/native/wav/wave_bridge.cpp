// Private, process-local sound routing + missing-WAV silent fallback for Akaine 7.3.1.
#include "sfx_files.h"
#include "sfx_provider_pins.h"
#include <android/log.h>
#include <atomic>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <dlfcn.h>
#include <fcntl.h>
#include <jni.h>
#include <link.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
using Address = std::uintptr_t;
using CreateSound = int (*)(void*, const char*, unsigned, void*, void**);

constexpr const char* kSilentWavName = "_akaine_silent.wav";
constexpr std::size_t kSilentWavBytes = 172;  // 44-byte RIFF/WAVE header + 128 zero bytes (64 samples @ 8kHz 16-bit mono)

pthread_mutex_t lifecycle = PTHREAD_MUTEX_INITIALIZER;
std::atomic<CreateSound> original{nullptr};
std::atomic<unsigned> active_epoch{0};
std::atomic<unsigned> fallback_log_count{0};
thread_local unsigned render_epoch = 0;
unsigned sequence = 0;
int cache_directory = -1;  // <files_dir>/dl, published once via active_epoch.
int files_directory = -1;  // <files_dir>, published once via active_epoch.
bool installed = false;
bool protection_failed = false;

struct LifecycleLock {
    bool held = pthread_mutex_lock(&lifecycle) == 0;
    ~LifecycleLock() { if (held) pthread_mutex_unlock(&lifecycle); }
};

bool contains(Address start, Address length, Address address, std::size_t size) {
    return address >= start && size <= length && address - start <= length - size;
}

const char* leaf(const char* path) {
    if (!path) return "";
    const char* slash = std::strrchr(path, '/');
    return slash ? slash + 1 : path;
}

bool ensure_silent_wav(int dl_fd) {
    if (dl_fd < 0) return false;
    unsigned char wav[kSilentWavBytes] = {
        'R', 'I', 'F', 'F',
        0xa4, 0x00, 0x00, 0x00,  // ChunkSize = 164 (172 - 8)
        'W', 'A', 'V', 'E',
        'f', 'm', 't', ' ',
        0x10, 0x00, 0x00, 0x00,  // Subchunk1Size = 16
        0x01, 0x00,              // AudioFormat = 1 (PCM)
        0x01, 0x00,              // NumChannels = 1 (mono)
        0x40, 0x1f, 0x00, 0x00,  // SampleRate = 8000
        0x80, 0x3e, 0x00, 0x00,  // ByteRate = 16000
        0x02, 0x00,              // BlockAlign = 2
        0x10, 0x00,              // BitsPerSample = 16
        'd', 'a', 't', 'a',
        0x80, 0x00, 0x00, 0x00   // Subchunk2Size = 128 (64 silent samples)
    };
    const int fd = openat(dl_fd, kSilentWavName, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return false;
    std::size_t off = 0;
    while (off < sizeof(wav)) {
        const ssize_t w = write(fd, wav + off, sizeof(wav) - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            close(fd);
            return false;
        }
        off += static_cast<std::size_t>(w);
    }
    return close(fd) == 0;
}

int open_silent_wav(int dl_fd) {
    if (dl_fd < 0) return -1;
    const int fd = openat(dl_fd, kSilentWavName, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    struct stat st{};
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_uid != geteuid() ||
        static_cast<std::size_t>(st.st_size) != kSilentWavBytes) {
        close(fd);
        return -1;
    }
    return fd;
}

struct Provider {
    Address base = 0;
    const ElfW(Phdr)* headers = nullptr;
    std::size_t count = 0;
};

int find_provider(dl_phdr_info* info, size_t, void* data) {
    if (std::strcmp(leaf(info->dlpi_name), "libfmodProvider.so")) return 0;
    *static_cast<Provider*>(data) = {info->dlpi_addr, info->dlpi_phdr, info->dlpi_phnum};
    return 1;
}

bool has_span(const Provider& p, unsigned kind, unsigned flags, Address address, std::size_t size) {
    for (size_t i = 0; i < p.count; ++i) {
        const auto& ph = p.headers[i];
        if (ph.p_type == kind && (ph.p_flags & flags) == flags
            && contains(ph.p_vaddr, ph.p_memsz, address, size)) return true;
    }
    return false;
}

int local_sound(void* system, const char* name, unsigned mode, void* extra, void** sound) {
    const auto call = original.load(std::memory_order_acquire);
    if (!call) return -1;
    if (mode != 0x102 || extra || !render_epoch
        || render_epoch != active_epoch.load(std::memory_order_acquire)) {
        return call(system, name, mode, extra, sound);
    }

    int fd = -1;
    const auto* wave = akaine_sfx71::find_wave(name, AKAINE_SFX_FILES,
                                              sizeof(AKAINE_SFX_FILES) / sizeof(AKAINE_SFX_FILES[0]));
    if (wave) {
        fd = akaine_sfx71::open_wave(cache_directory, *wave);
    } else {
        char song_buf[akaine_sfx71::NAME_LIMIT]{};
        char name_buf[akaine_sfx71::NAME_LIMIT]{};
        if (akaine_sfx71::parse_any_dl_wave(name, song_buf, name_buf)) {
            const akaine_sfx71::WaveFile dynamic_wave{song_buf, name_buf};
            fd = akaine_sfx71::open_wave(cache_directory, dynamic_wave);
        }
    }

    if (fd < 0 && files_directory >= 0) {
        char song_buf[akaine_sfx71::NAME_LIMIT]{};
        char name_buf[akaine_sfx71::NAME_LIMIT]{};
        if (akaine_sfx71::parse_any_asset_song_wave(name, song_buf, name_buf)) {
            fd = akaine_sfx71::open_bundle_wave(files_directory, song_buf, name_buf);
            if (fd < 0 && std::strncmp(song_buf, "dl_", 3) == 0 && song_buf[3] != '\0') {
                fd = akaine_sfx71::open_bundle_wave(files_directory, song_buf + 3, name_buf);
            }
        }
    }

    int result = -1;
    if (fd >= 0) {
        char path[32] = {};
        const int length = std::snprintf(path, sizeof(path), "/proc/self/fd/%d", fd);
        if (length > 0 && static_cast<size_t>(length) < sizeof(path)) {
            result = call(system, path, mode, extra, sound);
        }
        close(fd);
        if (result == 0) return 0;
    }

    result = call(system, name, mode, extra, sound);
    if (result == 0) return 0;

    // Missing/unreadable arc-FX WAV fallback: supply valid silent PCM instead of letting
    // libfmodProvider.so throw an uncaught C++ exception (SIGABRT) on broken fancharts.
    if (cache_directory >= 0 && akaine_sfx71::has_wav_ext(name)) {
        int silent_fd = open_silent_wav(cache_directory);
        if (silent_fd < 0 && ensure_silent_wav(cache_directory)) {
            silent_fd = open_silent_wav(cache_directory);
        }
        if (silent_fd >= 0) {
            char silent_path[32] = {};
            const int length = std::snprintf(silent_path, sizeof(silent_path), "/proc/self/fd/%d", silent_fd);
            int fb = result;
            if (length > 0 && static_cast<size_t>(length) < sizeof(silent_path)) {
                fb = call(system, silent_path, mode, extra, sound);
            }
            close(silent_fd);
            if (fallback_log_count.fetch_add(1u, std::memory_order_relaxed) < 32u) {
                __android_log_print(ANDROID_LOG_WARN, "AkaineWav73",
                    "Missing WAV fallback -> silence: %s (orig_err=%d fb=%d)",
                    name ? name : "<null>", result, fb);
            }
            return fb;
        }
    }
    return result;
}

bool open_directories(JNIEnv* env, jstring files_dir, int& out_files_fd, int& out_dl_fd) {
    out_files_fd = -1;
    out_dl_fd = -1;
    if (!files_dir) return false;
    const char* path = env->GetStringUTFChars(files_dir, nullptr);
    if (!path) return false;
    constexpr auto flags = O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW;
    const int parent = open(path, flags);
    env->ReleaseStringUTFChars(files_dir, path);
    if (parent < 0) return false;
    struct stat st = {};
    if (fstat(parent, &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != geteuid()) {
        close(parent);
        return false;
    }
    int child = openat(parent, "dl", flags);
    if (child < 0 && errno == ENOENT && (!mkdirat(parent, "dl", 0700) || errno == EEXIST)) {
        child = openat(parent, "dl", flags);
    }
    if (child < 0 || fstat(child, &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != geteuid()) {
        if (child >= 0) close(child);
        close(parent);
        return false;
    }
    out_files_fd = parent;
    out_dl_fd = child;
    return true;
}

bool install(JNIEnv* env, jstring files_dir) {
    Provider p;
    dl_iterate_phdr(find_provider, &p);
    if (!p.base) return false;
    for (const auto& pin : AKAINE_SFX_PROVIDER_PINS) {
        if (!has_span(p, PT_LOAD, PF_R | PF_X, pin.address, pin.size)
            || std::memcmp(reinterpret_cast<const void*>(p.base + pin.address), pin.bytes, pin.size)) {
            return false;
        }
    }
    constexpr auto offset = AKAINE_SFX_PROVIDER_CREATE_SOUND_GOT_VA;
    if (!has_span(p, PT_LOAD, PF_R | PF_W, offset, sizeof(Address))
        || !has_span(p, PT_GNU_RELRO, 0, offset, sizeof(Address))) return false;
    auto* slot = reinterpret_cast<Address*>(p.base + offset);
    const Address approved = __atomic_load_n(slot, __ATOMIC_ACQUIRE);
    Dl_info original_id = {};
    if (!approved || !dladdr(reinterpret_cast<void*>(approved), &original_id)
        || original_id.dli_saddr != reinterpret_cast<void*>(approved)
        || std::strcmp(leaf(original_id.dli_fname), "libfmod.so")
        || !original_id.dli_sname
        || std::strcmp(original_id.dli_sname,
                       "_ZN4FMOD6System11createSoundEPKcjP22FMOD_CREATESOUNDEXINFOPPNS_5SoundE")) {
        return false;
    }
    const long page_size = sysconf(_SC_PAGESIZE);
    if (page_size != 4096 && page_size != 16384) return false;
    const Address page = reinterpret_cast<Address>(slot) & ~(static_cast<Address>(page_size) - 1);
    // The reviewed provider's page-rounded RELRO region is 0x50000..0x54000.
    if (page < p.base || !contains(0x50000, 0x4000, page - p.base, page_size)) return false;
    int files_fd = -1;
    int dl_fd = -1;
    if (!open_directories(env, files_dir, files_fd, dl_fd)) return false;
    const bool silent_ok = ensure_silent_wav(dl_fd);
    void* page_address = reinterpret_cast<void*>(page);
    if (mprotect(page_address, page_size, PROT_READ | PROT_WRITE)) {
        close(dl_fd);
        close(files_fd);
        return false;
    }
    original.store(reinterpret_cast<CreateSound>(approved), std::memory_order_release);
    __atomic_store_n(slot, reinterpret_cast<Address>(&local_sound), __ATOMIC_RELEASE);
    if (mprotect(page_address, page_size, PROT_READ)) {
        __atomic_store_n(slot, approved, __ATOMIC_RELEASE);
        const int restore = mprotect(page_address, page_size, PROT_READ);
        if (restore) __android_log_write(ANDROID_LOG_ERROR, "AkaineWav73", "Provider page restore failed");
        close(dl_fd);
        close(files_fd);
        protection_failed = true;
        return false;
    }
    files_directory = files_fd;
    cache_directory = dl_fd;
    __android_log_print(ANDROID_LOG_INFO, "AkaineWav73",
        "WAV bridge ready (cb_active=1 silent_fallback=%d)", silent_ok ? 1 : 0);
    return true;
}
}  // namespace

extern "C" JNIEXPORT void JNICALL
Java_org_cocos2dx_lib_AkaineWav73_nativeResume(JNIEnv* env, jclass, jstring files_dir) {
    LifecycleLock lock;
    if (!lock.held) return;
    if (!installed && !protection_failed) installed = install(env, files_dir);
    if (!installed) return;
    if (render_epoch && render_epoch == active_epoch.load(std::memory_order_relaxed)) return;
    if (sequence == ~0u) return;
    render_epoch = ++sequence;
    active_epoch.store(render_epoch, std::memory_order_release);
}

extern "C" JNIEXPORT void JNICALL
Java_org_cocos2dx_lib_AkaineWav73_nativePause(JNIEnv*, jclass) {
    LifecycleLock lock;
    if (!lock.held) return;
    if (active_epoch.load(std::memory_order_relaxed) == render_epoch) {
        active_epoch.store(0, std::memory_order_release);
    }
    render_epoch = 0;
}
