#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <jni.h>
#include <link.h>
#include <pthread.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {

using Addr = uintptr_t;

constexpr const char* TAG = "AkainePerf73";

// Verified r5 libcocos2dcpp.so invariants (SHA-256 f10e6814...)
constexpr Addr kRxEnd = 0x1b16f24;
constexpr Addr kRwVa = 0x1b19690;
constexpr Addr kRelroEnd = 0x1c3e000;

// Verified r5 vtables (unpinned by all existing Akaine modules)
constexpr Addr kVtDisplayLinkDirector = 0x1ba39c0;
constexpr Addr kVtPackSelectionCell = 0x1b7cb30;
constexpr Addr kVtSongSelectionCell = 0x1b4fcc8;
constexpr Addr kVtSongSelectScene = 0x1b73dd0;
constexpr Addr kVtSelectedSongLayer = 0x1c03f40;
constexpr Addr kVtDiffClosure = 0x1ba9358;
constexpr Addr kVtSongDelegate = 0x1b74518;
constexpr Addr kVtResult = 0x1bb0cc0;  // Result vtable (+0x10 = Result::init)

// Expected original targets for fail-closed vtable verification
constexpr Addr kOrigWidgetVisit = 0xb00754;
constexpr Addr kOrigDiffClosureInvoke = 0x803320;
constexpr Addr kOrigSongSelectedThunk = 0x16a1780;
constexpr Addr kOrigResultInit = 0x96a630;

// Verified r5 direct helpers & globals
constexpr Addr kGlobalContextSlot = 0x1c33348;
constexpr Addr kFnSongHighlight = 0x9af578;
constexpr Addr kFnNeedsDownload = 0xc94bfc;
constexpr Addr kFnPlaySfx = 0xc5c460;

// Minimal GLES .got.plt relocations for VBO orphaning
constexpr Addr kGotBindBuffer = 0x1c36a90;
constexpr Addr kGotBufferData = 0x1c36b50;
constexpr Addr kGotDeleteBuffers = 0x1c36ba8;
constexpr Addr kGotBufferSubData = 0x1c36c88;

struct VboSizeSlot {
    uint32_t buf = 0xffffffffu;
    intptr_t size = -1;
};

std::atomic<Addr> g_base{0};
std::atomic<bool> g_installed{false};
std::atomic<pthread_t> g_owner_thread{0};
char g_files_dir[512] = {};

float g_win_w = 1280.0f;
float g_win_h = 720.0f;
uint64_t g_frame_count = 0;

uint32_t g_array_buf = 0xffffffffu;
VboSizeSlot g_vbo_sizes[256]{};

using FnMainLoop = void (*)(Addr);
using FnVisit5 = void (*)(Addr, Addr, const float*, uint32_t, uint32_t);
using FnGetLocalMat = const float* (*)(Addr);
using FnDiffClosure = void (*)(Addr, Addr*, uint32_t*);
using FnSongSelectedThunk = void (*)(Addr, Addr, uint32_t, uint32_t, Addr, uint32_t, uint32_t);
using FnSongHighlight = void (*)(Addr, Addr, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, int32_t);
using FnNeedsDownload = bool (*)(Addr, uint32_t);
using FnPlaySfx = void (*)(Addr, uint32_t, uint32_t, uint32_t);
using FnResultInit = bool (*)(
    Addr, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t,
    float,
    uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t,
    uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);

FnMainLoop orig_mainLoop = nullptr;
FnVisit5 orig_packCellVisit = nullptr;
FnVisit5 orig_songCellVisit = nullptr;
FnDiffClosure orig_diffClosureInvoke = nullptr;
FnSongSelectedThunk orig_songSelectedThunk = nullptr;
FnResultInit orig_resultInit = nullptr;

void (*orig_glBindBuffer)(uint32_t, uint32_t) = nullptr;
void (*orig_glDeleteBuffers)(int32_t, const uint32_t*) = nullptr;
void (*orig_glBufferData)(uint32_t, intptr_t, const void*, uint32_t) = nullptr;
void (*orig_glBufferSubData)(uint32_t, intptr_t, intptr_t, const void*) = nullptr;

inline bool is_owner() {
    return pthread_self() == g_owner_thread.load(std::memory_order_relaxed);
}

inline int64_t monotonic_now_ns() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000ll + static_cast<int64_t>(ts.tv_nsec);
}

inline void mul_mat4_2d(const float* p, const float* l, float* out16) {
    for (int col = 0; col < 4; ++col) {
        const float l0 = l[col * 4 + 0];
        const float l1 = l[col * 4 + 1];
        const float l2 = l[col * 4 + 2];
        const float l3 = l[col * 4 + 3];
        out16[col * 4 + 0] = p[0] * l0 + p[4] * l1 + p[8] * l2 + p[12] * l3;
        out16[col * 4 + 1] = p[1] * l0 + p[5] * l1 + p[9] * l2 + p[13] * l3;
        out16[col * 4 + 2] = p[2] * l0 + p[6] * l1 + p[10] * l2 + p[14] * l3;
        out16[col * 4 + 3] = p[3] * l0 + p[7] * l1 + p[11] * l2 + p[15] * l3;
    }
}

inline bool is_rect_outside_ortho(const float* m, float w, float h, float margin) {
    if (std::fabs(m[3]) > 1e-4f || std::fabs(m[7]) > 1e-4f ||
        std::fabs(m[11]) > 1e-4f || std::fabs(m[15] - 1.0f) > 1e-4f) {
        return false;
    }
    if (w <= 0.0f || h <= 0.0f) return false;
    const float tx = m[12], ty = m[13];
    const float ax = m[0] * w, ay = m[1] * w;
    const float bx = m[4] * h, by = m[5] * h;
    const float x0 = tx, x1 = tx + ax, x2 = tx + bx, x3 = tx + ax + bx;
    const float y0 = ty, y1 = ty + ay, y2 = ty + by, y3 = ty + ay + by;
    float minx = x0; if (x1 < minx) minx = x1; if (x2 < minx) minx = x2; if (x3 < minx) minx = x3;
    float maxx = x0; if (x1 > maxx) maxx = x1; if (x2 > maxx) maxx = x2; if (x3 > maxx) maxx = x3;
    float miny = y0; if (y1 < miny) miny = y1; if (y2 < miny) miny = y2; if (y3 < miny) miny = y3;
    float maxy = y0; if (y1 > maxy) maxy = y1; if (y2 > maxy) maxy = y2; if (y3 > maxy) maxy = y3;
    return (maxx < -margin) || (minx > g_win_w + margin) || (maxy < -margin) || (miny > g_win_h + margin);
}

inline bool cell_offscreen(Addr node, const float* parent_mat, float margin) {
    if (!node || !parent_mat) return false;
    if (*reinterpret_cast<const uint8_t*>(node + 0x1c1) == 0) return true;
    const float w = *reinterpret_cast<const float*>(node + 0x5c);
    const float h = *reinterpret_cast<const float*>(node + 0x60);
    const Addr vt = *reinterpret_cast<const Addr*>(node);
    const float* local = reinterpret_cast<FnGetLocalMat>(*reinterpret_cast<const Addr*>(vt + 0x3c8))(node);
    if (!local) return false;
    float world[16];
    mul_mat4_2d(parent_mat, local, world);
    return is_rect_outside_ortho(world, w, h, margin);
}

bool read_song_id(Addr song, char (&out)[65]) {
    out[0] = '\0';
    if (!song) return false;
    const uint8_t tag = *reinterpret_cast<const uint8_t*>(song);
    const bool is_long = (tag & 1u) != 0u;
    const size_t len = is_long ? *reinterpret_cast<const size_t*>(song + 8)
                               : static_cast<size_t>(tag >> 1);
    const char* data = is_long ? *reinterpret_cast<const char* const*>(song + 16)
                               : reinterpret_cast<const char*>(song + 1);
    if (!len || len > 64 || !data || data[len] != '\0') return false;
    for (size_t i = 0; i < len; ++i) {
        const char c = data[i];
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                        (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;
    }
    std::memcpy(out, data, len + 1);
    return true;
}

bool is_playable_difficulty(Addr song, uint32_t diff) {
    if (!song || diff >= 5u) return false;
    if (*reinterpret_cast<const uint8_t*>(song + 0x250 + diff) == 0) return false;
    const Addr d = *reinterpret_cast<const Addr*>(song + 0x228 + static_cast<size_t>(diff) * 8);
    if (!d) return false;
    const int32_t rating = *reinterpret_cast<const int32_t*>(d + 0x110);
    const uint32_t rclass = *reinterpret_cast<const uint32_t*>(d + 0x124);
    return rating > 0 && rclass == diff;
}

int find_fallback_difficulty(Addr song, uint32_t requested) {
    static constexpr uint32_t kOrderHigh[5] = {3u, 2u, 4u, 1u, 0u};
    static constexpr uint32_t kOrderLow[5] = {2u, 3u, 1u, 0u, 4u};
    const uint32_t* order = (requested >= 2u) ? kOrderHigh : kOrderLow;
    for (int i = 0; i < 5; ++i) {
        if (is_playable_difficulty(song, order[i])) {
            return static_cast<int>(order[i]);
        }
    }
    return -1;
}

void play_error_sfx() {
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (!base) return;
    const Addr ctx_slot = *reinterpret_cast<const Addr*>(base + kGlobalContextSlot);
    if (!ctx_slot) return;
    const Addr ctx = *reinterpret_cast<const Addr*>(ctx_slot);
    if (!ctx) return;
    const Addr sound_mgr = *reinterpret_cast<const Addr*>(ctx + 0x10);
    if (!sound_mgr) return;
    reinterpret_cast<FnPlaySfx>(base + kFnPlaySfx)(sound_mgr, 0x190u, 0u, 0u);
}

bool check_aff_fd_is_stub_or_corrupt(int fd) {
    struct stat st{};
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) return true;
    if (st.st_size < 48) return true;
    uint8_t hdr[96]{};
    const ssize_t n = pread(fd, hdr, sizeof(hdr), 0);
    if (n < 48) return true;
    if (std::memcmp(hdr, "AKFC", 4) == 0) {
        if (st.st_size < 96 || n < 96) return true;
        uint16_t header_size = 0;
        uint64_t pt_size = 0;
        uint16_t wk_size = 0;
        std::memcpy(&header_size, hdr + 6, sizeof(header_size));
        std::memcpy(&pt_size, hdr + 12, sizeof(pt_size));
        std::memcpy(&wk_size, hdr + 20, sizeof(wk_size));
        const uint8_t nonce_sz = hdr[22];
        const uint8_t tag_sz = hdr[23];
        if (header_size != 96u || pt_size < 48ull) return true;
        const uint64_t expected = 96ull + static_cast<uint64_t>(wk_size) +
                                  static_cast<uint64_t>(nonce_sz) + pt_size +
                                  static_cast<uint64_t>(tag_sz);
        if (expected < pt_size || static_cast<uint64_t>(st.st_size) < expected) return true;
    }
    return false;
}

bool is_local_chart_stub_or_missing(Addr song, uint32_t diff) {
    if (g_files_dir[0] == '\0' || diff >= 5u) return false;
    char sid[65]{};
    if (!read_song_id(song, sid)) return false;

    char path[640]{};
    int len = std::snprintf(path, sizeof(path), "%s/dl/%s_%u", g_files_dir, sid, diff);
    if (len > 0 && static_cast<size_t>(len) < sizeof(path)) {
        const int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            const bool bad = check_aff_fd_is_stub_or_corrupt(fd);
            close(fd);
            return bad;
        }
    }

    len = std::snprintf(path, sizeof(path), "%s/cb/active/songs/%s/%u.aff", g_files_dir, sid, diff);
    if (len > 0 && static_cast<size_t>(len) < sizeof(path)) {
        const int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            const bool bad = check_aff_fd_is_stub_or_corrupt(fd);
            close(fd);
            return bad;
        }
    }

    const uint8_t remote_dl = *reinterpret_cast<const uint8_t*>(song + 0x160);
    if (remote_dl != 0) {
        const Addr base = g_base.load(std::memory_order_relaxed);
        const bool needs_dl = reinterpret_cast<FnNeedsDownload>(base + kFnNeedsDownload)(song, diff);
        if (!needs_dl) {
            // Remote song reports ready yet neither dl/<sid>_<diff> nor cb/active/songs/<sid>/<diff>.aff exists.
            return true;
        }
    }
    return false;
}

void hook_mainLoop(Addr director) {
    if ((g_frame_count & 63) == 0) {
        const Addr glview = *reinterpret_cast<const Addr*>(director + 0xf0);
        if (glview) {
            const Addr gv_vt = *reinterpret_cast<const Addr*>(glview);
            if (gv_vt) {
                using FnGetSizeRef = const float* (*)(Addr);
                const float* sz = reinterpret_cast<FnGetSizeRef>(*reinterpret_cast<const Addr*>(gv_vt + 0xb0))(glview);
                if (sz && sz[0] > 100.0f && sz[1] > 100.0f) {
                    g_win_w = sz[0];
                    g_win_h = sz[1];
                }
            }
        }
    }
    ++g_frame_count;
    orig_mainLoop(director);
}

void hook_packCellVisit(Addr self, Addr renderer, const float* parent_mat, uint32_t flags, uint32_t arg4) {
    if (cell_offscreen(self, parent_mat, 160.0f)) return;
    orig_packCellVisit(self, renderer, parent_mat, flags, arg4);
}

void hook_songCellVisit(Addr self, Addr renderer, const float* parent_mat, uint32_t flags, uint32_t arg4) {
    if (cell_offscreen(self, parent_mat, 180.0f)) return;
    orig_songCellVisit(self, renderer, parent_mat, flags, arg4);
}

void hook_diffClosureInvoke(Addr closure, Addr* ref_ptr, uint32_t* event_ptr) {
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (base && closure && event_ptr && *event_ptr == 2u) {
        const Addr layer = *reinterpret_cast<const Addr*>(closure + 8);
        const uint32_t diff = *reinterpret_cast<const uint32_t*>(closure + 0x10);
        if (diff < 3u && layer && *reinterpret_cast<const Addr*>(layer) == base + kVtSelectedSongLayer) {
            const Addr access = *reinterpret_cast<const Addr*>(layer + 0x330);
            const Addr state = access ? *reinterpret_cast<const Addr*>(access) : 0;
            const Addr song = state ? *reinterpret_cast<const Addr*>(state + 0x30) : 0;
            if (song && !is_playable_difficulty(song, diff)) {
                char sid[65]{};
                read_song_id(song, sid);
                __android_log_print(ANDROID_LOG_WARN, TAG,
                    "Blocked unplayable difficulty tap: song=%s diff=%u", sid[0] ? sid : "?", diff);
                play_error_sfx();
                const uint32_t cur = *reinterpret_cast<const uint32_t*>(state + 0x28);
                if (!is_playable_difficulty(song, cur)) {
                    const int best = find_fallback_difficulty(song, diff);
                    if (best >= 0) {
                        reinterpret_cast<FnSongHighlight>(base + kFnSongHighlight)(
                            access, song, static_cast<uint32_t>(best), 0u, 0u, 1u, 0u, 0u, -1);
                    }
                }
                return;
            }
        }
    }
    orig_diffClosureInvoke(closure, ref_ptr, event_ptr);
}

void hook_songSelectedThunk(Addr delegate_this, Addr song, uint32_t diff, uint32_t w3, Addr x4, uint32_t w5, uint32_t w6) {
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (base && delegate_this > 0x308 && song != 0) {
        const Addr scene = delegate_this - 0x308;
        if (*reinterpret_cast<const Addr*>(scene) == base + kVtSongSelectScene) {
            if (!is_playable_difficulty(song, diff)) {
                char sid[65]{};
                read_song_id(song, sid);
                const int best = find_fallback_difficulty(song, diff);
                __android_log_print(ANDROID_LOG_WARN, TAG,
                    "Guarded unplayable difficulty select/start: song=%s diff=%u w5=%u best=%d",
                    sid[0] ? sid : "?", diff, w5 & 1u, best);
                if ((w5 & 1u) != 0u) {
                    play_error_sfx();
                    const Addr access = *reinterpret_cast<const Addr*>(scene + 0x368);
                    if (best >= 0 && access) {
                        reinterpret_cast<FnSongHighlight>(base + kFnSongHighlight)(
                            access, song, static_cast<uint32_t>(best), 0u, 0u, 1u, 0u, 0u, -1);
                    }
                    return;
                }
                if (best >= 0) {
                    diff = static_cast<uint32_t>(best);
                } else {
                    play_error_sfx();
                    return;
                }
            } else if ((w5 & 1u) != 0u && is_local_chart_stub_or_missing(song, diff)) {
                char sid[65]{};
                read_song_id(song, sid);
                __android_log_print(ANDROID_LOG_ERROR, TAG,
                    "Blocked start on missing/stub/corrupt local AFF: song=%s diff=%u",
                    sid[0] ? sid : "?", diff);
                play_error_sfx();
                return;
            }
        }
    }
    orig_songSelectedThunk(delegate_this, song, diff, w3, x4, w5, w6);
}

bool hook_resultInit(
    Addr self, uint32_t w1, uint32_t w2, uint32_t w3,
    uint32_t w4, uint32_t w5, uint32_t w6, uint32_t w7,
    float hp_s0,
    uint64_t stk0, uint64_t stk1, uint64_t stk2, uint64_t stk3,
    uint64_t stk4, uint64_t stk5, uint64_t stk6, uint64_t stk7,
    uint64_t stk8, uint64_t stk9, uint64_t stk10) {
    const uint32_t gauge_mode = static_cast<uint32_t>(stk0 & 0xffffffffu);
    const bool is_hard_like = (gauge_mode == 2u) || (gauge_mode >= 6u && gauge_mode <= 13u);
    bool force_failed = false;
    if (is_hard_like) {
        if (!(hp_s0 > 0.0f)) {
            __android_log_print(ANDROID_LOG_WARN, TAG,
                "Fixed Hard/Nullified song-end 0-HP clear race: mode=%u hp=%.4f -> -1.0f (TRACK LOST)",
                gauge_mode, static_cast<double>(hp_s0));
            hp_s0 = -1.0f;
            force_failed = true;
        } else if (hp_s0 < 1.0f) {
            __android_log_print(ANDROID_LOG_INFO, TAG,
                "Clamped survived fractional Hard/Nullified HP: mode=%u hp=%.4f -> 1.0f",
                gauge_mode, static_cast<double>(hp_s0));
            hp_s0 = 1.0f;
        }
    }
    const bool ok = orig_resultInit(
        self, w1, w2, w3, w4, w5, w6, w7, hp_s0,
        stk0, stk1, stk2, stk3, stk4, stk5, stk6, stk7, stk8, stk9, stk10);
    if (ok && self && force_failed) {
        *reinterpret_cast<uint8_t*>(self + 0xb7) = 1u;
    }
    return ok;
}

void hook_glBindBuffer(uint32_t target, uint32_t buf) {
    if (is_owner() && target == 0x8892) g_array_buf = buf;
    orig_glBindBuffer(target, buf);
}

void hook_glDeleteBuffers(int32_t n, const uint32_t* buffers) {
    if (is_owner() && buffers && n > 0) {
        for (int i = 0; i < n; ++i) {
            if (g_array_buf == buffers[i]) g_array_buf = 0xffffffffu;
            auto& vs = g_vbo_sizes[buffers[i] & 255];
            if (vs.buf == buffers[i]) {
                vs.buf = 0xffffffffu;
                vs.size = -1;
            }
        }
    }
    orig_glDeleteBuffers(n, buffers);
}

void hook_glBufferData(uint32_t target, intptr_t size, const void* data, uint32_t usage) {
    if (is_owner() && target == 0x8892 && g_array_buf != 0xffffffffu && g_array_buf != 0) {
        g_vbo_sizes[g_array_buf & 255] = {g_array_buf, size};
    }
    orig_glBufferData(target, size, data, usage);
}

void hook_glBufferSubData(uint32_t target, intptr_t offset, intptr_t size, const void* data) {
    if (is_owner() && target == 0x8892 && offset == 0 && size >= 512 &&
        g_array_buf != 0xffffffffu && g_array_buf != 0) {
        const auto& vs = g_vbo_sizes[g_array_buf & 255];
        if (vs.buf == g_array_buf && vs.size == size) {
            orig_glBufferData(target, size, data, 0x88e0 /* GL_STREAM_DRAW */);
            return;
        }
    }
    orig_glBufferSubData(target, offset, size, data);
}

int locate_core(dl_phdr_info* module, size_t, void* result) {
    const char* path = module->dlpi_name;
    if (!path) return 0;
    const char* slash = std::strrchr(path, '/');
    if (std::strcmp(slash ? slash + 1 : path, "libcocos2dcpp.so")) return 0;
    bool ok_rx = false, ok_rw = false;
    for (size_t i = 0; i < module->dlpi_phnum; ++i) {
        const auto& p = module->dlpi_phdr[i];
        if (p.p_type != PT_LOAD) continue;
        if (!p.p_vaddr && p.p_flags == (PF_R | PF_X) && p.p_filesz == kRxEnd && p.p_memsz == kRxEnd) ok_rx = true;
        if (p.p_vaddr == kRwVa && p.p_flags == (PF_R | PF_W)) ok_rw = true;
    }
    if (!ok_rx || !ok_rw) return 1;
    *static_cast<Addr*>(result) = module->dlpi_addr;
    return 1;
}

void cache_files_dir(JNIEnv* env) {
    if (!env || g_files_dir[0] != '\0') return;
    jclass helper_cls = env->FindClass("org/cocos2dx/lib/Cocos2dxHelper");
    if (!helper_cls || env->ExceptionCheck()) {
        env->ExceptionClear();
        return;
    }
    jmethodID get_act = env->GetStaticMethodID(helper_cls, "getActivity", "()Landroid/app/Activity;");
    jobject act = (get_act && !env->ExceptionCheck()) ? env->CallStaticObjectMethod(helper_cls, get_act) : nullptr;
    env->DeleteLocalRef(helper_cls);
    if (!act || env->ExceptionCheck()) {
        env->ExceptionClear();
        if (act) env->DeleteLocalRef(act);
        return;
    }
    jclass act_cls = env->GetObjectClass(act);
    jmethodID get_files = act_cls ? env->GetMethodID(act_cls, "getFilesDir", "()Ljava/io/File;") : nullptr;
    jobject file_obj = (get_files && !env->ExceptionCheck()) ? env->CallObjectMethod(act, get_files) : nullptr;
    if (act_cls) env->DeleteLocalRef(act_cls);
    env->DeleteLocalRef(act);
    if (!file_obj || env->ExceptionCheck()) {
        env->ExceptionClear();
        if (file_obj) env->DeleteLocalRef(file_obj);
        return;
    }
    jclass file_cls = env->GetObjectClass(file_obj);
    jmethodID get_abs = file_cls ? env->GetMethodID(file_cls, "getAbsolutePath", "()Ljava/lang/String;") : nullptr;
    jstring path_str = (get_abs && !env->ExceptionCheck())
        ? static_cast<jstring>(env->CallObjectMethod(file_obj, get_abs)) : nullptr;
    if (file_cls) env->DeleteLocalRef(file_cls);
    env->DeleteLocalRef(file_obj);
    if (!path_str || env->ExceptionCheck()) {
        env->ExceptionClear();
        if (path_str) env->DeleteLocalRef(path_str);
        return;
    }
    const char* utf = env->GetStringUTFChars(path_str, nullptr);
    if (utf) {
        const size_t n = std::strlen(utf);
        if (n > 0 && n < 440) {
            std::memcpy(g_files_dir, utf, n + 1);
        }
        env->ReleaseStringUTFChars(path_str, utf);
    }
    env->DeleteLocalRef(path_str);
}

bool patch_slot(Addr slot_addr, void* replacement, void** saved_orig,
                Addr expected_orig = 0, const char* sym_fallback = nullptr) {
    const long pg = sysconf(_SC_PAGESIZE);
    if (pg != 4096 && pg != 16384) return false;
    const Addr page = slot_addr & ~static_cast<Addr>(pg - 1);
    const Addr cur_raw = *reinterpret_cast<const Addr*>(slot_addr);
    if (expected_orig && cur_raw != expected_orig) {
        __android_log_print(ANDROID_LOG_ERROR, TAG,
            "Pin mismatch @ %p: got=%p expected=%p",
            reinterpret_cast<void*>(slot_addr),
            reinterpret_cast<void*>(cur_raw),
            reinterpret_cast<void*>(expected_orig));
        return false;
    }
    if (mprotect(reinterpret_cast<void*>(page), static_cast<size_t>(pg), PROT_READ | PROT_WRITE) != 0) {
        __android_log_print(ANDROID_LOG_ERROR, TAG, "mprotect failed @ %p", reinterpret_cast<void*>(slot_addr));
        return false;
    }
    Addr cur = cur_raw;
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (sym_fallback && cur >= base && cur < base + 0x1c00000) {
        void* sym = dlsym(RTLD_DEFAULT, sym_fallback);
        if (sym) cur = reinterpret_cast<Addr>(sym);
    }
    if (saved_orig) *saved_orig = reinterpret_cast<void*>(cur);
    __atomic_store_n(reinterpret_cast<Addr*>(slot_addr), reinterpret_cast<Addr>(replacement), __ATOMIC_RELEASE);
    // Restore PROT_READ only if the entire page sits strictly inside PT_GNU_RELRO
    // (avoid making trailing .data bytes read-only on 16KB page devices).
    if (page >= base + kRwVa && page + static_cast<Addr>(pg) <= base + kRelroEnd) {
        mprotect(reinterpret_cast<void*>(page), static_cast<size_t>(pg), PROT_READ);
    }
    return true;
}

} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_org_cocos2dx_lib_AkainePerf73_prepareNative(JNIEnv* env, jclass) {
    g_owner_thread.store(pthread_self(), std::memory_order_release);
    g_array_buf = 0xffffffffu;
    cache_files_dir(env);

    if (g_installed.load(std::memory_order_acquire)) {
        return JNI_TRUE;
    }

    Addr base = 0;
    dl_iterate_phdr(locate_core, &base);
    if (!base) {
        __android_log_print(ANDROID_LOG_ERROR, TAG, "libcocos2dcpp.so validation failed");
        return JNI_FALSE;
    }
    g_base.store(base, std::memory_order_release);

    bool ok = true;
    ok &= patch_slot(base + kVtDisplayLinkDirector + 0x38,
                     reinterpret_cast<void*>(&hook_mainLoop),
                     reinterpret_cast<void**>(&orig_mainLoop));
    ok &= patch_slot(base + kVtPackSelectionCell + 0x338,
                     reinterpret_cast<void*>(&hook_packCellVisit),
                     reinterpret_cast<void**>(&orig_packCellVisit),
                     base + kOrigWidgetVisit);
    ok &= patch_slot(base + kVtSongSelectionCell + 0x338,
                     reinterpret_cast<void*>(&hook_songCellVisit),
                     reinterpret_cast<void**>(&orig_songCellVisit),
                     base + kOrigWidgetVisit);
    ok &= patch_slot(base + kVtDiffClosure + 0x30,
                     reinterpret_cast<void*>(&hook_diffClosureInvoke),
                     reinterpret_cast<void**>(&orig_diffClosureInvoke),
                     base + kOrigDiffClosureInvoke);
    ok &= patch_slot(base + kVtSongDelegate + 0x30,
                     reinterpret_cast<void*>(&hook_songSelectedThunk),
                     reinterpret_cast<void**>(&orig_songSelectedThunk),
                     base + kOrigSongSelectedThunk);
    ok &= patch_slot(base + kVtResult + 0x10,
                     reinterpret_cast<void*>(&hook_resultInit),
                     reinterpret_cast<void**>(&orig_resultInit),
                     base + kOrigResultInit);

    ok &= patch_slot(base + kGotBindBuffer, reinterpret_cast<void*>(&hook_glBindBuffer),
                     reinterpret_cast<void**>(&orig_glBindBuffer), 0, "glBindBuffer");
    ok &= patch_slot(base + kGotDeleteBuffers, reinterpret_cast<void*>(&hook_glDeleteBuffers),
                     reinterpret_cast<void**>(&orig_glDeleteBuffers), 0, "glDeleteBuffers");
    ok &= patch_slot(base + kGotBufferData, reinterpret_cast<void*>(&hook_glBufferData),
                     reinterpret_cast<void**>(&orig_glBufferData), 0, "glBufferData");
    ok &= patch_slot(base + kGotBufferSubData, reinterpret_cast<void*>(&hook_glBufferSubData),
                     reinterpret_cast<void**>(&orig_glBufferSubData), 0, "glBufferSubData");

    g_installed.store(ok, std::memory_order_release);
    __android_log_print(ANDROID_LOG_INFO, TAG,
        "Hooks active (base=%p files_dir=%s ok=%d mode=production-r8)",
        reinterpret_cast<void*>(base), g_files_dir[0] ? g_files_dir : "<unset>", ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jlong JNICALL
Java_org_cocos2dx_lib_AkainePerf73_paceCap60(JNIEnv*, jclass, jlong next_target_ns) {
    constexpr int64_t kFrameNs = 16666668ll;
    constexpr int64_t kEarlyWakeNs = 450000ll;
    constexpr int64_t kMaxWaitCapNs = 35000000ll;

    int64_t now = monotonic_now_ns();
    int64_t rem = next_target_ns - now;
    if (rem <= 0) {
        return (now - next_target_ns >= kFrameNs) ? now : next_target_ns;
    }
    if (rem > kMaxWaitCapNs) {
        return now;
    }

    if (rem > kEarlyWakeNs + 400000ll) {
        const int64_t wake_ns = next_target_ns - kEarlyWakeNs;
        timespec ts{};
        ts.tv_sec = static_cast<time_t>(wake_ns / 1000000000ll);
        ts.tv_nsec = static_cast<long>(wake_ns % 1000000000ll);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, nullptr);
    }

    const int64_t hard_limit = next_target_ns + 2000000ll;
    while (true) {
        now = monotonic_now_ns();
        if (now >= next_target_ns || now >= hard_limit) break;
        if (next_target_ns - now > 150000ll) sched_yield();
    }

    return (now - next_target_ns >= kFrameNs) ? now : next_target_ns;
}
