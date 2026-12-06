#include "perf_abi.h"
#ifndef AKAINE_PERF_IS_731
#define AKAINE_PERF_IS_731 1
#endif
#include <android/log.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <jni.h>
#include <link.h>
#include <pthread.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/system_properties.h>
#include <time.h>
#include <unistd.h>

#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#if AKAINE_PERF_IS_731

namespace {

using Addr = uintptr_t;

constexpr const char* TAG = "AkainePerf73";

// Post-Phase-A layout (kRxEnd/kRwVa/kRelroEnd), core vtables, and GLES GOT slots come from perf_abi.h.

// Verified vtables (unpinned by all existing Akaine modules)
constexpr Addr kVtSongSelectScene = 0x1b73dd0;
constexpr Addr kVtStartScene = 0x1b79ec8;
constexpr Addr kVtMainMenuScene = 0x1b8f858;
constexpr Addr kVtSelectedSongLayer = 0x1c03f40;
constexpr Addr kVtDiffClosure = 0x1ba9358;
constexpr Addr kVtSongDelegate = 0x1b74518;
constexpr Addr kVtResult = 0x1bb0cc0;       // Result vtable (+0x10 = Result::init)
constexpr Addr kVtTexture2D = 0x1be3328;    // cocos2d::Texture2D vtable
constexpr Addr kVtCharacter = 0x1b458b8;    // Character model entry vtable

// Expected original targets for fail-closed vtable verification
constexpr Addr kOrigWidgetVisit = 0xb00754;
constexpr Addr kOrigDiffClosureInvoke = 0x803320;
constexpr Addr kOrigSongSelectedThunk = 0x16a1780;
constexpr Addr kOrigResultInit = 0x96a630;

// Verified direct helpers & PLT routines inside libcocos2dcpp.so
constexpr Addr kGlobalContextSlot = 0x1c33348;
constexpr Addr kGlobalCharMgrSlot = 0x1c92968;
constexpr Addr kPinCharMgrAddr0 = 0xb0d6a0;
constexpr uint32_t kPinCharMgrWord0 = 0xf944b508u;  // ldr x8, [x8, #0x968]
constexpr Addr kPinCharMgrAddr8 = 0xb0d6a8;
constexpr uint32_t kPinCharMgrWord8 = 0xf9403d08u;  // ldr x8, [x8, #0x78]

constexpr Addr kFnSongHighlight = 0x9af578;
constexpr Addr kFnGetJacketPath = 0xa41038;
constexpr uint32_t kPinJacket0 = 0xd10303ffu;   // sub sp, sp, #0xc0
constexpr uint32_t kPinJacket28 = 0xaa0803f3u;  // mov x19, x8
constexpr Addr kFnNeedsDownload = 0xc94bfc;
constexpr Addr kFnPlaySfx = 0xc5c460;
constexpr Addr kFnRefRelease = 0x10c1aa0;
constexpr Addr kFnAddImageAsync = 0xe0b21c;
constexpr Addr kPltStringAssignCstr = 0x1b05d40;
constexpr Addr kPltOperatorDelete = 0x1b05b80;

// Exact return addresses in Renderer::drawBatchedTriangles after BL glBufferData
constexpr Addr kRetBatchVboUpload = 0x12814e0;
constexpr Addr kRetBatchIboUpload = 0x1281568;

// GLES .got.plt relocations
constexpr Addr kGotGenBuffers = 0x1c36b48;
constexpr Addr kGotGetIntegerv = 0x1c36b98;
constexpr Addr kGotPixelStorei = 0x1c36cc0;
constexpr Addr kGotTexImage2D = 0x1c370b8;

constexpr uint32_t kGlArrayBuffer = 0x8892u;
constexpr uint32_t kGlElementArrayBuffer = 0x8893u;
constexpr uint32_t kGlDynamicDraw = 0x88e8u;

// ABI-exact 24-byte libc++ std::__ndk1::basic_string<char> layout (little-endian LP64)
struct LibcxxString {
    uint8_t tag = 0;
    uint8_t pad[7]{};
    size_t size = 0;
    char* ptr = nullptr;
};
static_assert(sizeof(LibcxxString) == 24, "LibcxxString must be 24 bytes");

// ABI-exact 48-byte empty libc++ std::function<void(Texture2D*)> (offset +0x20 == nullptr)
struct EmptyStdFunction48 {
    uint64_t words[6]{};
};
static_assert(sizeof(EmptyStdFunction48) == 48, "EmptyStdFunction48 must be 48 bytes");

// Size-bucketed VBO/IBO ring pool for Renderer::drawBatchedTriangles.
struct RingBucket {
    intptr_t cap;
    uint32_t count;
    uint32_t cursor;
    uint32_t* bufs;
    uint8_t* allocd;
};

struct TargetRing {
    uint32_t b0_bufs[256]{};
    uint8_t b0_alloc[256]{};
    uint32_t b1_bufs[96]{};
    uint8_t b1_alloc[96]{};
    uint32_t b2_bufs[24]{};
    uint8_t b2_alloc[24]{};
    uint32_t b3_bufs[8]{};
    uint8_t b3_alloc[8]{};
    RingBucket buckets[4] = {
        {4096, 256, 0, b0_bufs, b0_alloc},
        {32768, 96, 0, b1_bufs, b1_alloc},
        {262144, 24, 0, b2_bufs, b2_alloc},
        {2097152, 8, 0, b3_bufs, b3_alloc},
    };

    void reset_handles() {
        for (auto& b : buckets) {
            b.cursor = 0;
            std::memset(b.bufs, 0, static_cast<size_t>(b.count) * sizeof(uint32_t));
            std::memset(b.allocd, 0, static_cast<size_t>(b.count));
        }
    }
};

// Bounded 3-tier priority LRU pin table for cocos2d::TextureCache::_textures with O(1) hash lookup.
constexpr size_t kMaxPinnedTex = 3584;
constexpr size_t kHashSize = 8192;
constexpr uint16_t kHashEmpty = 0xffffu;

struct PinnedTex {
    Addr tex = 0;
    uint64_t bytes = 0;
    uint64_t last_active_frame = 0;
    uint32_t seen_gen = 0;
    uint8_t priority = 0;  // 2 = core UI/HUD/Pack/Partner, 1 = Stage BG, 0 = per-song jacket/other
};

// Universal engine-driven addImageAsync pre-warmer + predictive song/partner preloader.
constexpr size_t kMaxPrewarmPaths = 1600;
constexpr size_t kMaxLearnedSave = 512;
constexpr size_t kMaxPathLen = 224;
constexpr size_t kPredictRingCap = 48;

#include "prewarm_seed.h"

std::atomic<Addr> g_base{0};
std::atomic<bool> g_installed{false};
std::atomic<pthread_t> g_owner_thread{0};
char g_files_dir[512] = {};

float g_win_w = 1280.0f;
float g_win_h = 720.0f;
uint64_t g_frame_count = 0;
bool g_jacket_helper_ok = false;
bool g_char_mgr_ok = false;

void* (*fn_eglGetCurrentContext)() = nullptr;
void* g_last_egl_ctx = nullptr;
int32_t g_gl_max_tex_size = 0;
int32_t g_forced_max_tex_size = 0;
uint32_t g_tex_downscale_logs = 0;

TargetRing g_vbo_ring{};
TargetRing g_ibo_ring{};
bool g_logged_vbo_ring = false;
bool g_logged_ibo_ring = false;

PinnedTex g_pins[kMaxPinnedTex]{};
uint16_t g_pin_hash[kHashSize]{};
size_t g_pin_count = 0;
uint64_t g_pinned_bytes = 0;
uint64_t g_base_budget_bytes = 288ull * 1024ull * 1024ull;
uint64_t g_tex_budget_bytes = 288ull * 1024ull * 1024ull;
uint64_t g_init_avail_mb = 0;
char g_mem_tier = 'B';
uint32_t g_static_stop_pct = 76u;
uint32_t g_tex_scan_gen = 0;
uint64_t g_tex_evictions = 0;
uint64_t g_last_logged_mb = 0;

// Pre-warmer state (strictly owned by GLThread)
char g_prewarm_paths[kMaxPrewarmPaths][kMaxPathLen]{};
uint64_t g_prewarm_hashes[kMaxPrewarmPaths]{};
uint8_t g_prewarm_from_seed[kMaxPrewarmPaths]{};
size_t g_prewarm_count = 0;
size_t g_prewarm_cursor = 0;
size_t g_prewarm_queued = 0;
bool g_static_prewarm_enabled = false;
bool g_predictive_enabled = false;
bool g_prewarm_loaded = false;
bool g_prewarm_done_logged = false;
bool g_prewarm_dirty = false;
uint64_t g_prewarm_last_save_frame = 0;

// Predictive on-highlight song & equipped partner queue (strictly owned by GLThread)
char g_predict_ring[kPredictRingCap][kMaxPathLen]{};
size_t g_predict_head = 0;
size_t g_predict_tail = 0;
Addr g_last_pred_song = 0;
uint32_t g_last_pred_diff = 0xffffffffu;
int32_t g_last_equipped_char_id = -1;
uint64_t g_predict_queued = 0;
bool g_predict_pending_pin = false;

// Scroll-Idle Gate state (weak-GPU upload protection on SongSelect/PackSelect)
uint64_t g_pack_scroll_frame = 0;
float g_last_pack_scroll_x = 0.0f;
float g_last_pack_scroll_y = 0.0f;
uint64_t g_song_scroll_frame = 0;
float g_last_song_scroll_x = 0.0f;
float g_last_song_scroll_y = 0.0f;
uint64_t g_last_scroll_active_frame = 0;

using FnMainLoop = void (*)(Addr);
using FnVisit5 = void (*)(Addr, Addr, const float*, uint32_t, uint32_t);
using FnGetLocalMat = const float* (*)(Addr);
using FnDiffClosure = void (*)(Addr, Addr*, uint32_t*);
using FnSongSelectedThunk = void (*)(Addr, Addr, uint32_t, uint32_t, Addr, uint32_t, uint32_t);
using FnSongHighlight = void (*)(Addr, Addr, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, int32_t);
using FnNeedsDownload = bool (*)(Addr, uint32_t);
using FnPlaySfx = void (*)(Addr, uint32_t, uint32_t, uint32_t);
using FnRefRelease = void (*)(Addr);
using FnAddImageAsync = void (*)(Addr, const LibcxxString*, const LibcxxString*, const EmptyStdFunction48*);
using FnStringAssignCstr = LibcxxString* (*)(LibcxxString*, const char*);
using FnOperatorDelete = void (*)(void*);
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

void (*orig_glGenBuffers)(int32_t, uint32_t*) = nullptr;
void (*orig_glBindBuffer)(uint32_t, uint32_t) = nullptr;
void (*orig_glDeleteBuffers)(int32_t, const uint32_t*) = nullptr;
void (*orig_glBufferData)(uint32_t, intptr_t, const void*, uint32_t) = nullptr;
void (*orig_glBufferSubData)(uint32_t, intptr_t, intptr_t, const void*) = nullptr;
void (*orig_glGetIntegerv)(uint32_t, int32_t*) = nullptr;
void (*orig_glPixelStorei)(uint32_t, int32_t) = nullptr;
void (*orig_glTexImage2D)(
    uint32_t, int32_t, int32_t, int32_t, int32_t, int32_t,
    uint32_t, uint32_t, const void*) = nullptr;

inline bool is_owner() {
    return pthread_self() == g_owner_thread.load(std::memory_order_relaxed);
}

inline int64_t monotonic_now_ns() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000ll + static_cast<int64_t>(ts.tv_nsec);
}

uint64_t read_mem_available_mb() {
    const int fd = open("/proc/meminfo", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    char buf[512]{};
    const ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) return 0;
    buf[n] = '\0';
    const char* p = std::strstr(buf, "MemAvailable:");
    if (!p) return 0;
    p += 13;
    while (*p == ' ' || *p == '\t') ++p;
    uint64_t kb = 0;
    while (*p >= '0' && *p <= '9') {
        kb = kb * 10ull + static_cast<uint64_t>(*p - '0');
        ++p;
    }
    return kb / 1024ull;
}

void init_memory_tier() {
    const long pages = sysconf(_SC_PHYS_PAGES);
    const long psize = sysconf(_SC_PAGESIZE);
    uint64_t total_mb = 4096ull;
    if (pages > 0 && psize > 0) {
        total_mb = (static_cast<uint64_t>(pages) * static_cast<uint64_t>(psize)) / (1024ull * 1024ull);
    }
    const uint64_t avail_mb = read_mem_available_mb();
    g_init_avail_mb = avail_mb;

    if (total_mb >= 6500ull && (avail_mb == 0ull || avail_mb >= 1650ull)) {
        g_mem_tier = 'S';
        g_base_budget_bytes = 960ull * 1024ull * 1024ull;
        g_static_prewarm_enabled = true;
        g_static_stop_pct = 78u;
        g_predictive_enabled = true;
    } else if (total_mb >= 6500ull && avail_mb >= 1100ull) {
        g_mem_tier = 'A';
        g_base_budget_bytes = 512ull * 1024ull * 1024ull;
        g_static_prewarm_enabled = true;
        g_static_stop_pct = 72u;
        g_predictive_enabled = true;
    } else if (total_mb >= 4500ull && (avail_mb == 0ull || avail_mb >= 850ull)) {
        g_mem_tier = 'B';
        g_base_budget_bytes = 288ull * 1024ull * 1024ull;
        g_static_prewarm_enabled = false;
        g_static_stop_pct = 0u;
        g_predictive_enabled = true;
    } else {
        g_mem_tier = 'C';
        g_base_budget_bytes = 128ull * 1024ull * 1024ull;
        g_static_prewarm_enabled = false;
        g_static_stop_pct = 0u;
        g_predictive_enabled = false;
    }
    g_tex_budget_bytes = g_base_budget_bytes;
}

void check_memory_pressure() {
    const uint64_t avail_mb = read_mem_available_mb();
    if (avail_mb == 0ull) return;

    if (avail_mb < 750ull) {
        constexpr uint64_t kFloorBytes = 128ull * 1024ull * 1024ull;
        const uint64_t drop = (850ull - avail_mb) * 1024ull * 1024ull;
        uint64_t target = (g_pinned_bytes > drop + kFloorBytes) ? (g_pinned_bytes - drop) : kFloorBytes;
        if (target > g_base_budget_bytes) target = g_base_budget_bytes;
        if (target < g_tex_budget_bytes) {
            g_tex_budget_bytes = target;
            g_prewarm_cursor = g_prewarm_count;
            __android_log_print(ANDROID_LOG_WARN, TAG,
                "Memory pressure valve active: avail=%lluMB -> budget=%lluMB",
                static_cast<unsigned long long>(avail_mb),
                static_cast<unsigned long long>(g_tex_budget_bytes / (1024ull * 1024ull)));
        }
    } else if (avail_mb >= 1200ull && g_tex_budget_bytes < g_base_budget_bytes) {
        g_tex_budget_bytes = g_base_budget_bytes;
    }
}

inline uint64_t fnv1a_str(const char* s, size_t len) {
    uint64_t h = 14695981039346656037ull;
    for (size_t i = 0; i < len; ++i) {
        h ^= static_cast<uint8_t>(s[i]);
        h *= 1099511628211ull;
    }
    return h;
}

inline size_t hash_addr(Addr p) {
    uint64_t x = static_cast<uint64_t>(p) >> 4;
    x ^= x >> 33;
    x *= 0xff51afd7ed558ccdull;
    x ^= x >> 33;
    return static_cast<size_t>(x & (kHashSize - 1));
}

void rebuild_pin_hash() {
    std::memset(g_pin_hash, 0xff, sizeof(g_pin_hash));
    for (size_t i = 0; i < g_pin_count; ++i) {
        size_t slot = hash_addr(g_pins[i].tex);
        while (g_pin_hash[slot] != kHashEmpty) {
            slot = (slot + 1) & (kHashSize - 1);
        }
        g_pin_hash[slot] = static_cast<uint16_t>(i);
    }
}

size_t find_pin(Addr tex) {
    size_t slot = hash_addr(tex);
    while (true) {
        const uint16_t idx = g_pin_hash[slot];
        if (idx == kHashEmpty) return g_pin_count;
        if (g_pins[idx].tex == tex) return idx;
        slot = (slot + 1) & (kHashSize - 1);
    }
}

void insert_pin_hash(Addr tex, size_t idx) {
    size_t slot = hash_addr(tex);
    while (g_pin_hash[slot] != kHashEmpty) {
        slot = (slot + 1) & (kHashSize - 1);
    }
    g_pin_hash[slot] = static_cast<uint16_t>(idx);
}

bool read_libcxx_str(Addr std_str_addr, const char*& out_ptr, size_t& out_len) {
    const uint8_t tag = *reinterpret_cast<const uint8_t*>(std_str_addr);
    const bool is_long = (tag & 1u) != 0u;
    const size_t len = is_long ? *reinterpret_cast<const size_t*>(std_str_addr + 8)
                               : static_cast<size_t>(tag >> 1);
    const char* s = is_long ? *reinterpret_cast<const char* const*>(std_str_addr + 16)
                            : reinterpret_cast<const char*>(std_str_addr + 1);
    if (!s || len == 0 || len > 512) return false;
    out_ptr = s;
    out_len = len;
    return true;
}

inline bool ends_with(const char* s, size_t len, const char* suffix, size_t slen) {
    return len >= slen && std::memcmp(s + len - slen, suffix, slen) == 0;
}

bool classify_asset_path(const char* raw, size_t len,
                         char (&out)[kMaxPathLen], size_t& out_len,
                         uint8_t& out_prio, bool& out_persist_prewarm) {
    out_prio = 0u;
    out_persist_prewarm = false;
    if (!raw || len < 5 || len > 500) return false;

    const char* rel = raw;
    if (const char* cb = std::strstr(raw, "/cb/active/")) {
        rel = cb + 11;
    } else if (std::strncmp(raw, "assets/", 7) == 0) {
        rel = raw + 7;
    }

    const size_t rlen = std::strlen(rel);
    if (rlen < 5 || rlen >= kMaxPathLen) return false;

    const bool is_pack = (std::strncmp(rel, "songs/pack/", 11) == 0);
    if (!is_pack) {
        if (std::strncmp(rel, "songs/", 6) == 0 || std::strstr(rel, "/songs/") != nullptr) {
            return false;
        }
    }

    const bool is_img_ext = ends_with(rel, rlen, ".png", 4) || ends_with(rel, rlen, ".jpg", 4);
    if (!is_img_ext) return false;

    for (size_t i = 0; i < rlen; ++i) {
        const unsigned char c = static_cast<unsigned char>(rel[i]);
        if (c < 0x20u || c == '\n' || c == '\r') return false;
    }

    if (std::strncmp(rel, "img/bg/1080/", 12) == 0 ||
        (std::strncmp(rel, "img/bg/", 7) == 0 &&
         (ends_with(rel, rlen, ".jpg", 4) || ends_with(rel, rlen, "_clear.png", 10)))) {
        out_prio = 1u;
        out_persist_prewarm = false;
        std::memcpy(out, rel, rlen + 1);
        out_len = rlen;
        return true;
    }

    if (is_pack ||
        std::strncmp(rel, "img/", 4) == 0 ||
        std::strncmp(rel, "char/", 5) == 0 ||
        std::strncmp(rel, "models/char/", 12) == 0 ||
        std::strncmp(rel, "startup/", 8) == 0 ||
        std::strncmp(rel, "layouts/", 8) == 0) {
        out_prio = 2u;
        out_persist_prewarm = true;
        std::memcpy(out, rel, rlen + 1);
        out_len = rlen;
        return true;
    }

    return false;
}

inline bool is_partner_full_sprite(const char* rel, size_t rlen) {
    if (std::strncmp(rel, "models/char/", 12) == 0) {
        return ends_with(rel, rlen, ".png", 4);
    }
    return std::strncmp(rel, "char/", 5) == 0 &&
           ends_with(rel, rlen, ".png", 4) &&
           !ends_with(rel, rlen, "_icon.png", 9) &&
           !ends_with(rel, rlen, "_mp.png", 7);
}

bool register_prewarm_path(const char* rel, size_t rlen, bool from_seed, bool mark_dirty) {
    if (!rel || rlen < 5 || rlen >= kMaxPathLen || g_prewarm_count >= kMaxPrewarmPaths) return false;
    const uint64_t h = fnv1a_str(rel, rlen);
    for (size_t i = 0; i < g_prewarm_count; ++i) {
        if (g_prewarm_hashes[i] == h && std::strcmp(g_prewarm_paths[i], rel) == 0) {
            if (from_seed) g_prewarm_from_seed[i] = 1u;
            return false;
        }
    }
    std::memcpy(g_prewarm_paths[g_prewarm_count], rel, rlen + 1);
    g_prewarm_hashes[g_prewarm_count] = h;
    g_prewarm_from_seed[g_prewarm_count] = from_seed ? 1u : 0u;
    ++g_prewarm_count;
    if (mark_dirty && !from_seed) g_prewarm_dirty = true;
    return true;
}

void load_prewarm_profile() {
    if (g_prewarm_loaded || !g_static_prewarm_enabled) return;
    g_prewarm_loaded = true;
    g_prewarm_count = 0;
    g_prewarm_cursor = 0;
    g_prewarm_queued = 0;
    g_prewarm_done_logged = false;

    static char learned_buf[kMaxLearnedSave][kMaxPathLen]{};
    static size_t learned_lens[kMaxLearnedSave]{};
    size_t learned_n = 0;
    size_t raw_file_lines = 0;

    if (g_files_dir[0] != '\0') {
        char path[640]{};
        const int n = std::snprintf(path, sizeof(path), "%s/akaine_prewarm_v1.txt", g_files_dir);
        if (n > 0 && static_cast<size_t>(n) < sizeof(path)) {
            FILE* f = std::fopen(path, "r");
            if (f) {
                char line[256]{};
                while (std::fgets(line, sizeof(line), f)) {
                    size_t l = std::strlen(line);
                    while (l > 0 && (line[l - 1] == '\n' || line[l - 1] == '\r')) line[--l] = '\0';
                    if (l == 0) continue;
                    ++raw_file_lines;
                    char norm[kMaxPathLen]{};
                    size_t nlen = 0;
                    uint8_t prio = 0;
                    bool persist = false;
                    if (classify_asset_path(line, l, norm, nlen, prio, persist) && persist) {
                        if (learned_n < kMaxLearnedSave) {
                            std::memcpy(learned_buf[learned_n], norm, nlen + 1);
                            learned_lens[learned_n] = nlen;
                            ++learned_n;
                        }
                    }
                }
                std::fclose(f);
            }
        }
    }

    // 1) Active learned full partner sprites first (up to 6)
    size_t partner_first = 0;
    for (size_t i = 0; i < learned_n && partner_first < 6; ++i) {
        if (is_partner_full_sprite(learned_buf[i], learned_lens[i])) {
            if (register_prewarm_path(learned_buf[i], learned_lens[i], false, false)) {
                ++partner_first;
            }
        }
    }

    // 1b) On Tier S (960 MB budget), proactively prewarm heavy Spine/Ember sheets during StartScene
    if (g_mem_tier == 'S') {
        static constexpr const char* kTierSHeavySeeds[2] = {
            "models/char/102u/Amiya_Arcaea.png",
            "startup/1080/cg2s_select.jpg",
        };
        for (const char* hp : kTierSHeavySeeds) {
            register_prewarm_path(hp, std::strlen(hp), true, false);
        }
    }

    // 2) Built-in 100% universal priority-ordered seed (Tier 0 SongSelect/Pack/ALL-Themes -> Tier 1 Gameplay/Result)
    size_t from_seed = 0;
    for (const char* seed : kBuiltinSeedPaths) {
        const size_t slen = std::strlen(seed);
        if (register_prewarm_path(seed, slen, true, false)) {
            ++from_seed;
        }
    }

    // 3) Remaining learned partner icons and extra UI
    size_t learned_extra = 0;
    for (size_t i = 0; i < learned_n; ++i) {
        if (register_prewarm_path(learned_buf[i], learned_lens[i], false, false)) {
            ++learned_extra;
        }
    }

    if (raw_file_lines > partner_first + learned_extra) {
        g_prewarm_dirty = true;
    }

    __android_log_print(ANDROID_LOG_INFO, TAG,
        "Async prewarm profile ready: total=%zu (partners=%zu seed=%zu learned_extra=%zu)",
        g_prewarm_count, partner_first, from_seed, learned_extra);
}

void flush_prewarm_profile_if_dirty() {
    if (!g_prewarm_dirty || !g_static_prewarm_enabled || g_files_dir[0] == '\0') return;
    if (g_frame_count < g_prewarm_last_save_frame + 360ull) return;
    g_prewarm_last_save_frame = g_frame_count;
    g_prewarm_dirty = false;

    char tmp_path[640]{};
    char dst_path[640]{};
    const int n1 = std::snprintf(tmp_path, sizeof(tmp_path), "%s/akaine_prewarm_v1.txt.tmp", g_files_dir);
    const int n2 = std::snprintf(dst_path, sizeof(dst_path), "%s/akaine_prewarm_v1.txt", g_files_dir);
    if (n1 <= 0 || static_cast<size_t>(n1) >= sizeof(tmp_path) ||
        n2 <= 0 || static_cast<size_t>(n2) >= sizeof(dst_path)) {
        return;
    }
    FILE* f = std::fopen(tmp_path, "wb");
    if (!f) return;
    size_t written = 0;
    for (size_t i = 0; i < g_prewarm_count && written < kMaxLearnedSave; ++i) {
        if (g_prewarm_from_seed[i] != 0u) continue;
        std::fputs(g_prewarm_paths[i], f);
        std::fputc('\n', f);
        ++written;
    }
    std::fclose(f);
    std::rename(tmp_path, dst_path);
}

inline void call_get_jacket_path(Addr fn_addr, Addr diff_obj, uint32_t is256, LibcxxString* out_sret) {
    register Addr r_x0 asm("x0") = diff_obj;
    register uint32_t r_w1 asm("w1") = is256;
    register LibcxxString* r_x8 asm("x8") = out_sret;
    register Addr r_fn asm("x9") = fn_addr;
    asm volatile(
        "blr %[fn]\n"
        : "+r"(r_x0), "+r"(r_w1), "+r"(r_x8), [fn] "+r"(r_fn)
        :
        : "x2", "x3", "x4", "x5", "x6", "x7",
          "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "x30",
          "v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7",
          "v8", "v9", "v10", "v11", "v12", "v13", "v14", "v15",
          "v16", "v17", "v18", "v19", "v20", "v21", "v22", "v23",
          "v24", "v25", "v26", "v27", "v28", "v29", "v30", "v31",
          "cc", "memory");
}

void enqueue_predict_path(const char* p) {
    if (!p) return;
    if (g_predict_head > 0 && g_predict_head == g_predict_tail) {
        g_predict_head = 0;
        g_predict_tail = 0;
    }
    if (g_predict_tail >= kPredictRingCap) return;
    const size_t len = std::strlen(p);
    if (len < 5 || len >= kMaxPathLen) return;
    for (size_t i = g_predict_head; i < g_predict_tail; ++i) {
        if (std::strcmp(g_predict_ring[i], p) == 0) return;
    }
    std::memcpy(g_predict_ring[g_predict_tail], p, len + 1);
    ++g_predict_tail;
}

bool is_valid_bg_id(const char* s, size_t len) {
    if (!s || len == 0 || len > 64) return false;
    for (size_t i = 0; i < len; ++i) {
        const char c = s[i];
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                        (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}

void enqueue_bg_from_str(Addr str_addr, char (&seen_bgs)[4][65], size_t& seen_cnt) {
    if (!str_addr || seen_cnt >= 4) return;
    const char* ptr = nullptr;
    size_t len = 0;
    if (!read_libcxx_str(str_addr, ptr, len)) return;
    if (!is_valid_bg_id(ptr, len)) return;

    char id[65]{};
    std::memcpy(id, ptr, len);
    id[len] = '\0';
    for (size_t i = 0; i < seen_cnt; ++i) {
        if (std::strcmp(seen_bgs[i], id) == 0) return;
    }
    std::memcpy(seen_bgs[seen_cnt], id, len + 1);
    ++seen_cnt;

    char buf[kMaxPathLen]{};
    int n = std::snprintf(buf, sizeof(buf), "img/bg/1080/%s.jpg", id);
    if (n > 0 && static_cast<size_t>(n) < sizeof(buf)) enqueue_predict_path(buf);
    n = std::snprintf(buf, sizeof(buf), "img/bg/1080/%s_clear.png", id);
    if (n > 0 && static_cast<size_t>(n) < sizeof(buf)) enqueue_predict_path(buf);
    n = std::snprintf(buf, sizeof(buf), "img/bg/%s.jpg", id);
    if (n > 0 && static_cast<size_t>(n) < sizeof(buf)) enqueue_predict_path(buf);
}

void poll_equipped_partner() {
    if (!g_predictive_enabled || !g_char_mgr_ok || !is_owner()) return;
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (!base) return;
    const Addr mgr = *reinterpret_cast<const Addr*>(base + kGlobalCharMgrSlot);
    if (!mgr) return;
    const Addr settings = *reinterpret_cast<const Addr*>(mgr + 0x78);
    if (!settings) return;
    const Addr model = *reinterpret_cast<const Addr*>(settings + 0x18);
    if (!model) return;
    const Addr eq = *reinterpret_cast<const Addr*>(model + 0x58);
    if (!eq || *reinterpret_cast<const Addr*>(eq) != base + kVtCharacter) return;
    const int32_t cid = *reinterpret_cast<const int32_t*>(eq + 0x0c);
    if (cid < 0 || cid > 255 || cid == g_last_equipped_char_id) return;
    g_last_equipped_char_id = cid;

    if (cid == 102) {
        enqueue_predict_path("models/char/102u/Amiya_Arcaea.png");
        enqueue_predict_path("models/char/102/Amiya_Arcaea.png");
    }

    char buf[kMaxPathLen]{};
    const char* fmts[6] = {
        "char/1080/%du.png",
        "char/1080/%d.png",
        "char/%du_icon.png",
        "char/%d_icon.png",
        "char/%du.png",
        "char/%d.png",
    };
    for (const char* fmt : fmts) {
        const int n = std::snprintf(buf, sizeof(buf), fmt, cid);
        if (n > 0 && static_cast<size_t>(n) < sizeof(buf)) {
            enqueue_predict_path(buf);
        }
    }
    __android_log_print(ANDROID_LOG_INFO, TAG, "Equipped partner preload queued: char_id=%d", cid);
}

bool read_song_id(Addr song, char (&out)[65]);
bool is_playable_difficulty(Addr song, uint32_t diff);

void predict_song_assets(Addr song, uint32_t diff) {
    if (!g_predictive_enabled || !is_owner() || !song || diff >= 5u) return;
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (!base) return;
    if (song == g_last_pred_song && diff == g_last_pred_diff) return;
    g_last_pred_song = song;
    g_last_pred_diff = diff;

    // Prioritize latest highlighted song immediately over stale taps
    g_predict_head = 0;
    g_predict_tail = 0;

    Addr d = 0;
    if (*reinterpret_cast<const uint8_t*>(song + 0x250 + diff) != 0) {
        d = *reinterpret_cast<const Addr*>(song + 0x228 + static_cast<size_t>(diff) * 8);
    }

    if (d != 0 && g_jacket_helper_ok) {
        LibcxxString jstr{};
        call_get_jacket_path(base + kFnGetJacketPath, d, 0u, &jstr);
        const char* jptr = nullptr;
        size_t jlen = 0;
        if (read_libcxx_str(reinterpret_cast<Addr>(&jstr), jptr, jlen) && jlen < kMaxPathLen) {
            char jbuf[kMaxPathLen]{};
            std::memcpy(jbuf, jptr, jlen);
            jbuf[jlen] = '\0';
            enqueue_predict_path(jbuf);
        }
        if ((jstr.tag & 1u) != 0u && jstr.ptr != nullptr) {
            reinterpret_cast<FnOperatorDelete>(base + kPltOperatorDelete)(jstr.ptr);
        }
    }

    char sid[65]{};
    read_song_id(song, sid);
    if (std::strcmp(sid, "ember") == 0) {
        enqueue_predict_path("startup/1080/cg2s_select.jpg");
    }

    char seen_bgs[4][65]{};
    size_t seen_cnt = 0;
    if (d != 0) {
        enqueue_bg_from_str(d + 0x88, seen_bgs, seen_cnt);
        enqueue_bg_from_str(d + 0xa0, seen_bgs, seen_cnt);
    }
    enqueue_bg_from_str(song + 0x100, seen_bgs, seen_cnt);
    enqueue_bg_from_str(song + 0x118, seen_bgs, seen_cnt);

    __android_log_print(ANDROID_LOG_INFO, TAG,
        "Predictive preload queued: song=%s diff=%u items=%zu",
        sid[0] ? sid : "?", diff, g_predict_tail - g_predict_head);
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

void release_all_tex_pins(bool call_release) {
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (call_release && base) {
        const auto rel_fn = reinterpret_cast<FnRefRelease>(base + kFnRefRelease);
        for (size_t i = 0; i < g_pin_count; ++i) {
            if (g_pins[i].tex) {
                rel_fn(g_pins[i].tex);
            }
        }
    }
    g_pin_count = 0;
    g_pinned_bytes = 0;
    std::memset(g_pin_hash, 0xff, sizeof(g_pin_hash));
}

void maintain_texture_cache_lru(Addr director) {
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (!base || !director) return;
    const Addr tc = *reinterpret_cast<const Addr*>(director + 0xf8);
    if (!tc) return;

    const Addr vt_tex2d = base + kVtTexture2D;
    const auto rel_fn = reinterpret_cast<FnRefRelease>(base + kFnRefRelease);
    const uint32_t gen = ++g_tex_scan_gen;
    if (gen == 0) {
        for (size_t i = 0; i < g_pin_count; ++i) g_pins[i].seen_gen = 0;
        g_tex_scan_gen = 1;
    }
    const uint32_t cur_gen = g_tex_scan_gen;

    Addr node = *reinterpret_cast<const Addr*>(tc + 0x140);
    size_t walked = 0;
    while (node && walked < 6144) {
        ++walked;
        const Addr next = *reinterpret_cast<const Addr*>(node);
        const Addr tex = *reinterpret_cast<const Addr*>(node + 0x28);
        if (tex && *reinterpret_cast<const Addr*>(tex) == vt_tex2d) {
            const uint32_t gl_name = *reinterpret_cast<const uint32_t*>(tex + 0x20);
            const int32_t pw = *reinterpret_cast<const int32_t*>(tex + 0x18);
            const int32_t ph = *reinterpret_cast<const int32_t*>(tex + 0x1c);
            const uint32_t rc = *reinterpret_cast<const uint32_t*>(tex + 8);
            const bool high_tier = (g_mem_tier == 'S' || g_mem_tier == 'A');
            const int32_t max_pin_dim = high_tier ? 8192 : 4096;
            const uint64_t max_pin_bytes = high_tier
                ? (88ull * 1024ull * 1024ull)
                : (36ull * 1024ull * 1024ull);
            if (gl_name != 0 && pw > 0 && ph > 0 && pw <= max_pin_dim && ph <= max_pin_dim && rc >= 1u && rc < 100000u) {
                const uint64_t bytes = static_cast<uint64_t>(pw) * static_cast<uint64_t>(ph) * 4ull;
                if (bytes <= max_pin_bytes) {
                    const size_t idx = find_pin(tex);
                    if (idx < g_pin_count) {
                        g_pins[idx].seen_gen = cur_gen;
                        if (rc > 2u) {
                            g_pins[idx].last_active_frame = g_frame_count;
                        }
                    } else if (g_pin_count < kMaxPinnedTex) {
                        uint8_t prio = 0u;
                        const char* raw_key = nullptr;
                        size_t raw_len = 0;
                        if (read_libcxx_str(node + 0x10, raw_key, raw_len)) {
                            char norm[kMaxPathLen]{};
                            size_t nlen = 0;
                            bool persist = false;
                            if (classify_asset_path(raw_key, raw_len, norm, nlen, prio, persist)) {
                                if (g_static_prewarm_enabled && persist) {
                                    register_prewarm_path(norm, nlen, false, true);
                                }
                            }
                        }
                        *reinterpret_cast<uint32_t*>(tex + 8) = rc + 1u;
                        const size_t new_idx = g_pin_count++;
                        g_pins[new_idx] = {tex, bytes, g_frame_count, cur_gen, prio};
                        insert_pin_hash(tex, new_idx);
                        g_pinned_bytes += bytes;
                    }
                }
            }
        }
        node = next;
    }

    bool table_dirty = false;
    size_t write_i = 0;
    for (size_t i = 0; i < g_pin_count; ++i) {
        if (g_pins[i].seen_gen != cur_gen) {
            if (g_pinned_bytes >= g_pins[i].bytes) g_pinned_bytes -= g_pins[i].bytes;
            else g_pinned_bytes = 0;
            rel_fn(g_pins[i].tex);
            table_dirty = true;
        } else {
            if (write_i != i) g_pins[write_i] = g_pins[i];
            ++write_i;
        }
    }
    g_pin_count = write_i;

    while (g_pinned_bytes > g_tex_budget_bytes && g_pin_count > 0) {
        size_t victim = g_pin_count;
        for (uint8_t pass_prio = 0; pass_prio <= 2u && victim == g_pin_count; ++pass_prio) {
            uint64_t oldest = UINT64_MAX;
            for (size_t i = 0; i < g_pin_count; ++i) {
                if (g_pins[i].priority != pass_prio) continue;
                const uint32_t rc = *reinterpret_cast<const uint32_t*>(g_pins[i].tex + 8);
                if (rc <= 2u && g_pins[i].last_active_frame < oldest) {
                    oldest = g_pins[i].last_active_frame;
                    victim = i;
                }
            }
        }
        if (victim == g_pin_count) break;
        const PinnedTex evicted = g_pins[victim];
        g_pins[victim] = g_pins[--g_pin_count];
        if (g_pinned_bytes >= evicted.bytes) g_pinned_bytes -= evicted.bytes;
        else g_pinned_bytes = 0;
        ++g_tex_evictions;
        table_dirty = true;
        rel_fn(evicted.tex);
    }

    if (table_dirty) {
        rebuild_pin_hash();
    }

    const uint64_t mb = g_pinned_bytes / (1024ull * 1024ull);
    if (g_last_logged_mb == 0 || (mb >= g_last_logged_mb + 64ull) || (mb + 64ull <= g_last_logged_mb)) {
        g_last_logged_mb = mb ? mb : 1ull;
        __android_log_print(ANDROID_LOG_INFO, TAG,
            "TextureCache LRU v5: tier=%c pinned=%zu bytes=%lluMB/%lluMB evictions=%llu recorded=%zu predicted=%llu",
            g_mem_tier,
            g_pin_count,
            static_cast<unsigned long long>(mb),
            static_cast<unsigned long long>(g_tex_budget_bytes / (1024ull * 1024ull)),
            static_cast<unsigned long long>(g_tex_evictions),
            g_prewarm_count,
            static_cast<unsigned long long>(g_predict_queued));
    }
}

void ensure_predictive_headroom(Addr base, uint64_t reserve_bytes) {
    if (!base || g_pin_count == 0) return;
    const uint64_t ceiling = (g_tex_budget_bytes > reserve_bytes)
        ? (g_tex_budget_bytes - reserve_bytes)
        : ((g_tex_budget_bytes * 90ull) / 100ull);
    if (g_pinned_bytes <= ceiling) return;

    const auto rel_fn = reinterpret_cast<FnRefRelease>(base + kFnRefRelease);
    bool table_dirty = false;
    while (g_pinned_bytes > ceiling && g_pin_count > 0) {
        size_t victim = g_pin_count;
        for (uint8_t pass_prio = 0; pass_prio <= 1u && victim == g_pin_count; ++pass_prio) {
            uint64_t oldest = UINT64_MAX;
            for (size_t i = 0; i < g_pin_count; ++i) {
                if (g_pins[i].priority != pass_prio) continue;
                const uint32_t rc = *reinterpret_cast<const uint32_t*>(g_pins[i].tex + 8);
                if (rc <= 2u && g_pins[i].last_active_frame < oldest) {
                    oldest = g_pins[i].last_active_frame;
                    victim = i;
                }
            }
        }
        if (victim == g_pin_count) break;
        const PinnedTex evicted = g_pins[victim];
        g_pins[victim] = g_pins[--g_pin_count];
        if (g_pinned_bytes >= evicted.bytes) g_pinned_bytes -= evicted.bytes;
        else g_pinned_bytes = 0;
        ++g_tex_evictions;
        table_dirty = true;
        rel_fn(evicted.tex);
    }
    if (table_dirty) {
        rebuild_pin_hash();
    }
}

inline void submit_async_path(Addr base, Addr tc, const char* p) {
    const auto fn_assign = reinterpret_cast<FnStringAssignCstr>(base + kPltStringAssignCstr);
    const auto fn_del = reinterpret_cast<FnOperatorDelete>(base + kPltOperatorDelete);
    const auto fn_async = reinterpret_cast<FnAddImageAsync>(base + kFnAddImageAsync);
    LibcxxString empty_key{};
    EmptyStdFunction48 empty_cb{};
    LibcxxString path_str{};
    fn_assign(&path_str, p);
    fn_async(tc, &path_str, &empty_key, &empty_cb);
    if ((path_str.tag & 1u) != 0u && path_str.ptr != nullptr) {
        fn_del(path_str.ptr);
    }
}

void step_async_prewarm(Addr director) {
    if ((!g_static_prewarm_enabled && !g_predictive_enabled) || g_frame_count < 15ull) return;
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (!base || !director) return;

    if (g_static_prewarm_enabled && !g_prewarm_loaded) {
        load_prewarm_profile();
    }

    const Addr scene = *reinterpret_cast<const Addr*>(director + 0x140);
    if (!scene) return;
    const Addr svt = *reinterpret_cast<const Addr*>(scene);
    // Strict safety gate: ONLY pre-warm, poll memory/partner, or save profile on Start/MainMenu/SongSelect (NEVER GameScene!)
    const bool is_songselect = (svt == base + kVtSongSelectScene);
    const bool safe_scene = is_songselect ||
                            (svt == base + kVtStartScene) ||
                            (svt == base + kVtMainMenuScene);
    if (!safe_scene) return;

    if ((g_frame_count & 127ull) == 0ull) {
        check_memory_pressure();
    }

    flush_prewarm_profile_if_dirty();

    if (g_predictive_enabled && (g_frame_count & 15ull) == 0ull) {
        poll_equipped_partner();
    }

    if (g_predictive_enabled && is_songselect && (g_frame_count & 7ull) == 0ull) {
        if (*reinterpret_cast<const uint8_t*>(scene + 0x1c0) == 1u &&
            *reinterpret_cast<const uint8_t*>(scene + 0x1c1) == 1u &&
            *reinterpret_cast<const uint8_t*>(scene + 0x391) == 0u) {
            const Addr access = *reinterpret_cast<const Addr*>(scene + 0x368);
            const Addr state = access ? *reinterpret_cast<const Addr*>(access) : 0;
            const Addr cur_song = state ? *reinterpret_cast<const Addr*>(state + 0x30) : 0;
            const uint32_t cur_diff = state ? *reinterpret_cast<const uint32_t*>(state + 0x28) : 5u;
            if (cur_song && is_playable_difficulty(cur_song, cur_diff)) {
                predict_song_assets(cur_song, cur_diff);
            }
        }
    }

    const Addr tc = *reinterpret_cast<const Addr*>(director + 0xf8);
    if (!tc) return;

    uint32_t in_flight = *reinterpret_cast<const uint32_t*>(tc + 0x12c);

    // Priority 1: Equipped Partner & Predictive on-highlight song assets (strictly 1-in-flight -> zero upload burst)
    if (g_predictive_enabled && (g_predict_head < g_predict_tail || g_predict_pending_pin)) {
        if (in_flight != 0u) return;
        const bool finished_pin = g_predict_pending_pin;
        if (g_predict_pending_pin) {
            maintain_texture_cache_lru(director);
            g_predict_pending_pin = false;
        }
        if (g_predict_head < g_predict_tail) {
            const uint64_t reserve = (g_mem_tier == 'S')
                ? (88ull * 1024ull * 1024ull)
                : ((g_mem_tier == 'A') ? (72ull * 1024ull * 1024ull) : (24ull * 1024ull * 1024ull));
            ensure_predictive_headroom(base, reserve);
            if (g_pinned_bytes < g_tex_budget_bytes) {
                for (int tries = 0; tries < 6 && g_predict_head < g_predict_tail; ++tries) {
                    const char* p = g_predict_ring[g_predict_head++];
                    submit_async_path(base, tc, p);
                    if (*reinterpret_cast<const uint32_t*>(tc + 0x12c) != 0u) {
                        ++g_predict_queued;
                        g_predict_pending_pin = true;
                        return;
                    }
                }
            } else {
                g_predict_head = 0;
                g_predict_tail = 0;
            }
        }
        if (g_predict_head >= g_predict_tail) {
            g_predict_head = 0;
            g_predict_tail = 0;
            if (finished_pin) {
                __android_log_print(ANDROID_LOG_INFO, TAG,
                    "Predictive preload ready: predicted=%llu pinned=%zu bytes=%lluMB",
                    static_cast<unsigned long long>(g_predict_queued),
                    g_pin_count,
                    static_cast<unsigned long long>(g_pinned_bytes / (1024ull * 1024ull)));
            }
        }
        return;
    }

    // Priority 2: Static universal UI/Pack/ALL-Themes/Gameplay/Result prewarm (Tier S & Tier A only)
    if (!g_static_prewarm_enabled) return;

    // Scroll-Idle Gate: pause static prewarm uploads while SongSelect/PackSelect is actively scrolling (protects weak GPUs)
    if (is_songselect && g_frame_count < g_last_scroll_active_frame + 12ull) {
        return;
    }

    if (g_prewarm_cursor >= g_prewarm_count) {
        if (!g_prewarm_done_logged && g_prewarm_queued > 0) {
            g_prewarm_done_logged = true;
            __android_log_print(ANDROID_LOG_INFO, TAG,
                "Async prewarm complete: processed=%zu/%zu newly_queued=%zu pinned=%zu bytes=%lluMB",
                g_prewarm_cursor, g_prewarm_count, g_prewarm_queued, g_pin_count,
                static_cast<unsigned long long>(g_pinned_bytes / (1024ull * 1024ull)));
        }
        return;
    }

    if (g_pinned_bytes >= (g_tex_budget_bytes * static_cast<uint64_t>(g_static_stop_pct)) / 100ull) {
        g_prewarm_cursor = g_prewarm_count;
        if (!g_prewarm_done_logged) {
            g_prewarm_done_logged = true;
            __android_log_print(ANDROID_LOG_INFO, TAG,
                "Async prewarm stopped at %u%% budget: queued=%zu pinned=%zu bytes=%lluMB",
                g_static_stop_pct, g_prewarm_queued, g_pin_count,
                static_cast<unsigned long long>(g_pinned_bytes / (1024ull * 1024ull)));
        }
        return;
    }

    const uint32_t max_in_flight = (is_songselect || g_prewarm_cursor < 12u) ? 1u : 2u;
    const int max_new_loads = 1;
    const int max_checks = is_songselect ? 16 : 24;

    if (in_flight >= max_in_flight) return;

    if (g_prewarm_queued > 0 && in_flight == 0u && (g_frame_count & 31ull) != 0ull) {
        maintain_texture_cache_lru(director);
    }

    int new_loads = 0;
    for (int tries = 0; tries < max_checks && g_prewarm_cursor < g_prewarm_count; ++tries) {
        if (new_loads >= max_new_loads || in_flight >= max_in_flight) break;
        const char* p = g_prewarm_paths[g_prewarm_cursor++];
        const uint32_t before = *reinterpret_cast<const uint32_t*>(tc + 0x12c);
        submit_async_path(base, tc, p);
        const uint32_t after = *reinterpret_cast<const uint32_t*>(tc + 0x12c);
        if (after > before) {
            ++g_prewarm_queued;
            ++new_loads;
            in_flight = after;
        }
    }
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
            return true;
        }
    }
    return false;
}

void hook_mainLoop(Addr director) {
    if (fn_eglGetCurrentContext) {
        void* ctx = fn_eglGetCurrentContext();
        if (ctx != g_last_egl_ctx) {
            g_last_egl_ctx = ctx;
            g_vbo_ring.reset_handles();
            g_ibo_ring.reset_handles();
            g_gl_max_tex_size = 0;
        }
    }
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
    if ((g_frame_count & 31) == 0) {
        maintain_texture_cache_lru(director);
    }
    step_async_prewarm(director);
    ++g_frame_count;
    orig_mainLoop(director);
}

void hook_packCellVisit(Addr self, Addr renderer, const float* parent_mat, uint32_t flags, uint32_t arg4) {
    if (parent_mat && g_pack_scroll_frame != g_frame_count) {
        if (g_pack_scroll_frame + 1ull == g_frame_count &&
            (std::fabs(parent_mat[12] - g_last_pack_scroll_x) > 0.5f ||
             std::fabs(parent_mat[13] - g_last_pack_scroll_y) > 0.5f)) {
            g_last_scroll_active_frame = g_frame_count;
        }
        g_last_pack_scroll_x = parent_mat[12];
        g_last_pack_scroll_y = parent_mat[13];
        g_pack_scroll_frame = g_frame_count;
    }
    if (cell_offscreen(self, parent_mat, 160.0f)) return;
    orig_packCellVisit(self, renderer, parent_mat, flags, arg4);
}

void hook_songCellVisit(Addr self, Addr renderer, const float* parent_mat, uint32_t flags, uint32_t arg4) {
    if (parent_mat && g_song_scroll_frame != g_frame_count) {
        if (g_song_scroll_frame + 1ull == g_frame_count &&
            (std::fabs(parent_mat[12] - g_last_song_scroll_x) > 0.5f ||
             std::fabs(parent_mat[13] - g_last_song_scroll_y) > 0.5f)) {
            g_last_scroll_active_frame = g_frame_count;
        }
        g_last_song_scroll_x = parent_mat[12];
        g_last_song_scroll_y = parent_mat[13];
        g_song_scroll_frame = g_frame_count;
    }
    if (cell_offscreen(self, parent_mat, 180.0f)) return;
    orig_songCellVisit(self, renderer, parent_mat, flags, arg4);
}

void hook_diffClosureInvoke(Addr closure, Addr* ref_ptr, uint32_t* event_ptr) {
    const Addr base = g_base.load(std::memory_order_relaxed);
    Addr layer_ok = 0;
    if (base && closure && event_ptr && *event_ptr == 2u) {
        const Addr layer = *reinterpret_cast<const Addr*>(closure + 8);
        const uint32_t diff = *reinterpret_cast<const uint32_t*>(closure + 0x10);
        if (layer && *reinterpret_cast<const Addr*>(layer) == base + kVtSelectedSongLayer) {
            layer_ok = layer;
            if (diff < 3u) {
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
                            predict_song_assets(song, static_cast<uint32_t>(best));
                        }
                    }
                    return;
                }
            }
        }
    }
    orig_diffClosureInvoke(closure, ref_ptr, event_ptr);
    if (layer_ok) {
        const Addr access = *reinterpret_cast<const Addr*>(layer_ok + 0x330);
        const Addr state = access ? *reinterpret_cast<const Addr*>(access) : 0;
        const Addr cur_song = state ? *reinterpret_cast<const Addr*>(state + 0x30) : 0;
        const uint32_t cur_diff = state ? *reinterpret_cast<const uint32_t*>(state + 0x28) : 5u;
        if (cur_song && is_playable_difficulty(cur_song, cur_diff)) {
            predict_song_assets(cur_song, cur_diff);
        }
    }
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
                        predict_song_assets(song, static_cast<uint32_t>(best));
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
            if ((w5 & 1u) == 0u && is_playable_difficulty(song, diff)) {
                predict_song_assets(song, diff);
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
            if (hp_s0 > -0.99f) {
                __android_log_print(ANDROID_LOG_WARN, TAG,
                    "Fixed Hard/Nullified song-end 0-HP clear race: mode=%u hp=%.4f -> -1.0f (TRACK LOST)",
                    gauge_mode, static_cast<double>(hp_s0));
            }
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

bool upload_via_ring(TargetRing& ring, uint32_t target, intptr_t size, const void* data) {
    if (!orig_glGenBuffers || !orig_glBindBuffer || !orig_glBufferSubData || !orig_glBufferData) {
        return false;
    }
    RingBucket* chosen = nullptr;
    for (auto& b : ring.buckets) {
        if (size <= b.cap) {
            chosen = &b;
            break;
        }
    }
    if (!chosen) return false;

    const uint32_t idx = chosen->cursor % chosen->count;
    chosen->cursor = idx + 1u;
    uint32_t buf = chosen->bufs[idx];
    if (buf == 0) {
        orig_glGenBuffers(1, &buf);
        if (buf == 0) return false;
        chosen->bufs[idx] = buf;
        chosen->allocd[idx] = 0;
    }
    orig_glBindBuffer(target, buf);
    if (!chosen->allocd[idx]) {
        orig_glBufferData(target, chosen->cap, nullptr, kGlDynamicDraw);
        chosen->allocd[idx] = 1;
    }
    orig_glBufferSubData(target, 0, size, data);
    return true;
}

void hook_glBufferData(uint32_t target, intptr_t size, const void* data, uint32_t usage) {
    if (is_owner() && data != nullptr && size > 0) {
        constexpr Addr kVaMask = 0x0000ffffffffffffull;
        const Addr base = g_base.load(std::memory_order_relaxed) & kVaMask;
        const Addr ret = reinterpret_cast<Addr>(__builtin_return_address(0)) & kVaMask;
        if (base && target == kGlArrayBuffer && ret == base + kRetBatchVboUpload) {
            if (upload_via_ring(g_vbo_ring, target, size, data)) {
                if (!g_logged_vbo_ring) {
                    g_logged_vbo_ring = true;
                    __android_log_print(ANDROID_LOG_INFO, TAG,
                        "Adreno VBO ring active @ drawBatchedTriangles (first_sz=%ld)",
                        static_cast<long>(size));
                }
                return;
            }
        } else if (base && target == kGlElementArrayBuffer && ret == base + kRetBatchIboUpload) {
            if (upload_via_ring(g_ibo_ring, target, size, data)) {
                if (!g_logged_ibo_ring) {
                    g_logged_ibo_ring = true;
                    __android_log_print(ANDROID_LOG_INFO, TAG,
                        "Adreno IBO ring active @ drawBatchedTriangles (first_sz=%ld)",
                        static_cast<long>(size));
                }
                return;
            }
        }
    }
    orig_glBufferData(target, size, data, usage);
}

void refresh_forced_max_tex() {
    g_forced_max_tex_size = 0;
    char prop[PROP_VALUE_MAX]{};
    const int plen = __system_property_get("debug.akaine.max_tex", prop);
    if (plen > 0) {
        const int32_t val = std::atoi(prop);
        if (val >= 1024 && val <= 16384) {
            g_forced_max_tex_size = val;
            __android_log_print(ANDROID_LOG_INFO, TAG,
                "Forced GL_MAX_TEXTURE_SIZE=%d via debug.akaine.max_tex", val);
            return;
        }
    }
    if (g_files_dir[0] != '\0') {
        char path[560]{};
        std::snprintf(path, sizeof(path), "%s/akaine_force_max_tex", g_files_dir);
        const int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            char buf[32]{};
            const ssize_t n = read(fd, buf, sizeof(buf) - 1);
            close(fd);
            if (n > 0) {
                const int32_t val = std::atoi(buf);
                if (val >= 1024 && val <= 16384) {
                    g_forced_max_tex_size = val;
                    __android_log_print(ANDROID_LOG_INFO, TAG,
                        "Forced GL_MAX_TEXTURE_SIZE=%d via debug file", val);
                }
            }
        }
    }
}

void hook_glTexImage2D(
    uint32_t target, int32_t level, int32_t internalformat,
    int32_t width, int32_t height, int32_t border,
    uint32_t format, uint32_t type, const void* pixels) {
    if (!orig_glTexImage2D) return;

    int32_t max_tex = g_forced_max_tex_size;
    if (max_tex <= 0) {
        max_tex = g_gl_max_tex_size;
        if (max_tex <= 0) {
            int32_t queried = 0;
            if (orig_glGetIntegerv) {
                orig_glGetIntegerv(0x0D33u /* GL_MAX_TEXTURE_SIZE */, &queried);
            }
            max_tex = (queried >= 1024 && queried <= 65536) ? queried : 4096;
            g_gl_max_tex_size = max_tex;
            __android_log_print(ANDROID_LOG_INFO, TAG, "Detected GL_MAX_TEXTURE_SIZE=%d", max_tex);
        }
    }

    const bool is_2d_target =
        (target == 0x0DE1u /* GL_TEXTURE_2D */) ||
        (target >= 0x8515u && target <= 0x851Au /* GL_TEXTURE_CUBE_MAP_* */);
    if (!is_2d_target || width <= 0 || height <= 0 || (width <= max_tex && height <= max_tex)) {
        orig_glTexImage2D(target, level, internalformat, width, height, border, format, type, pixels);
        return;
    }

    int32_t dst_w = width;
    int32_t dst_h = height;
    while (dst_w > max_tex) dst_w = (dst_w > 1) ? (dst_w >> 1) : 1;
    while (dst_h > max_tex) dst_h = (dst_h > 1) ? (dst_h >> 1) : 1;

    if (!pixels) {
        orig_glTexImage2D(target, level, internalformat, dst_w, dst_h, border, format, type, nullptr);
        return;
    }

    size_t channels = 0;
    size_t bpp = 0;
    if (type == 0x1401u /* GL_UNSIGNED_BYTE */) {
        switch (format) {
            case 0x1908u /* GL_RGBA */: channels = 4; bpp = 4; break;
            case 0x1907u /* GL_RGB */: channels = 3; bpp = 3; break;
            case 0x8227u /* GL_RG */:
            case 0x190Au /* GL_LUMINANCE_ALPHA */: channels = 2; bpp = 2; break;
            case 0x1903u /* GL_RED */:
            case 0x1906u /* GL_ALPHA */:
            case 0x1909u /* GL_LUMINANCE */: channels = 1; bpp = 1; break;
            default: break;
        }
    } else if (type == 0x8033u /* GL_UNSIGNED_SHORT_4_4_4_4 */ ||
               type == 0x8034u /* GL_UNSIGNED_SHORT_5_5_5_1 */ ||
               type == 0x8363u /* GL_UNSIGNED_SHORT_5_6_5 */) {
        channels = 0;
        bpp = 2;
    }

    if (bpp == 0) {
        orig_glTexImage2D(target, level, internalformat, width, height, border, format, type, pixels);
        return;
    }

    int32_t prev_align = 4;
    if (orig_glGetIntegerv) {
        orig_glGetIntegerv(0x0CF5u /* GL_UNPACK_ALIGNMENT */, &prev_align);
    }
    if (prev_align != 1 && prev_align != 2 && prev_align != 4 && prev_align != 8) {
        prev_align = 4;
    }
    const size_t align_u = static_cast<size_t>(prev_align);
    const size_t src_stride = ((static_cast<size_t>(width) * bpp) + (align_u - 1u)) & ~(align_u - 1u);
    const size_t dst_stride = static_cast<size_t>(dst_w) * bpp;
    const size_t dst_bytes = dst_stride * static_cast<size_t>(dst_h);
    uint8_t* dst = static_cast<uint8_t*>(std::malloc(dst_bytes));
    if (!dst) {
        orig_glTexImage2D(target, level, internalformat, width, height, border, format, type, pixels);
        return;
    }

    const uint8_t* src = static_cast<const uint8_t*>(pixels);
    if (channels > 0) {
        for (int32_t dy = 0; dy < dst_h; ++dy) {
            int32_t sy0 = static_cast<int32_t>((static_cast<int64_t>(dy) * height) / dst_h);
            int32_t sy1 = static_cast<int32_t>((static_cast<int64_t>(dy + 1) * height) / dst_h);
            if (sy1 <= sy0) sy1 = sy0 + 1;
            if (sy1 > height) sy1 = height;
            uint8_t* out_row = dst + static_cast<size_t>(dy) * dst_stride;
            for (int32_t dx = 0; dx < dst_w; ++dx) {
                int32_t sx0 = static_cast<int32_t>((static_cast<int64_t>(dx) * width) / dst_w);
                int32_t sx1 = static_cast<int32_t>((static_cast<int64_t>(dx + 1) * width) / dst_w);
                if (sx1 <= sx0) sx1 = sx0 + 1;
                if (sx1 > width) sx1 = width;
                uint32_t sum[4] = {0, 0, 0, 0};
                uint32_t cnt = 0;
                for (int32_t sy = sy0; sy < sy1; ++sy) {
                    const uint8_t* srow = src + static_cast<size_t>(sy) * src_stride;
                    for (int32_t sx = sx0; sx < sx1; ++sx) {
                        const uint8_t* sp = srow + static_cast<size_t>(sx) * channels;
                        for (size_t c = 0; c < channels; ++c) {
                            sum[c] += sp[c];
                        }
                        ++cnt;
                    }
                }
                const uint32_t half = cnt >> 1;
                uint8_t* dp = out_row + static_cast<size_t>(dx) * channels;
                for (size_t c = 0; c < channels; ++c) {
                    dp[c] = static_cast<uint8_t>((sum[c] + half) / cnt);
                }
            }
        }
    } else {
        for (int32_t dy = 0; dy < dst_h; ++dy) {
            int32_t sy = static_cast<int32_t>((static_cast<int64_t>(dy) * height + (height >> 1)) / dst_h);
            if (sy >= height) sy = height - 1;
            const uint8_t* srow = src + static_cast<size_t>(sy) * src_stride;
            uint8_t* out_row = dst + static_cast<size_t>(dy) * dst_stride;
            for (int32_t dx = 0; dx < dst_w; ++dx) {
                int32_t sx = static_cast<int32_t>((static_cast<int64_t>(dx) * width + (width >> 1)) / dst_w);
                if (sx >= width) sx = width - 1;
                const uint8_t* sp = srow + static_cast<size_t>(sx) * 2u;
                uint8_t* dp = out_row + static_cast<size_t>(dx) * 2u;
                dp[0] = sp[0];
                dp[1] = sp[1];
            }
        }
    }

    if (prev_align != 1 && orig_glPixelStorei) {
        orig_glPixelStorei(0x0CF5u /* GL_UNPACK_ALIGNMENT */, 1);
    }
    orig_glTexImage2D(target, level, internalformat, dst_w, dst_h, border, format, type, dst);
    if (prev_align != 1 && orig_glPixelStorei) {
        orig_glPixelStorei(0x0CF5u /* GL_UNPACK_ALIGNMENT */, prev_align);
    }
    std::free(dst);

    if (g_tex_downscale_logs < 16u) {
        ++g_tex_downscale_logs;
        __android_log_print(ANDROID_LOG_INFO, TAG,
            "Auto-downscaled oversized GL texture: %dx%d -> %dx%d (max=%d fmt=0x%x)",
            width, height, dst_w, dst_h, max_tex, format);
    }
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
    if (page >= base + kRwVa && page + static_cast<Addr>(pg) <= base + kRelroEnd) {
        mprotect(reinterpret_cast<void*>(page), static_cast<size_t>(pg), PROT_READ);
    }
    return true;
}

void resolve_gl_fn(Addr base, Addr got_off, const char* sym_name, void** out_fn) {
    void* fn = dlsym(RTLD_DEFAULT, sym_name);
    if (!fn && base) {
        const Addr cur = *reinterpret_cast<const Addr*>(base + got_off);
        if (cur && !(cur >= base && cur < base + 0x1c00000)) {
            fn = reinterpret_cast<void*>(cur);
        }
    }
    *out_fn = fn;
}

} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_org_cocos2dx_lib_AkainePerf73_prepareNative(JNIEnv* env, jclass) {
    g_owner_thread.store(pthread_self(), std::memory_order_release);
    g_vbo_ring.reset_handles();
    g_ibo_ring.reset_handles();
    g_last_egl_ctx = fn_eglGetCurrentContext ? fn_eglGetCurrentContext() : nullptr;
    g_gl_max_tex_size = 0;
    cache_files_dir(env);
    refresh_forced_max_tex();

    g_predict_head = 0;
    g_predict_tail = 0;
    g_last_pred_song = 0;
    g_last_pred_diff = 0xffffffffu;
    g_last_equipped_char_id = -1;
    g_predict_pending_pin = false;
    g_pack_scroll_frame = 0;
    g_song_scroll_frame = 0;
    g_last_scroll_active_frame = 0;

    if (g_installed.load(std::memory_order_acquire)) {
        release_all_tex_pins(true);
        g_prewarm_cursor = 0;
        g_prewarm_queued = 0;
        g_prewarm_done_logged = false;
        return JNI_TRUE;
    }

    Addr base = 0;
    dl_iterate_phdr(locate_core, &base);
    if (!base) {
        __android_log_print(ANDROID_LOG_ERROR, TAG, "libcocos2dcpp.so validation failed");
        return JNI_FALSE;
    }
    g_base.store(base, std::memory_order_release);
    init_memory_tier();
    g_jacket_helper_ok =
        (*reinterpret_cast<const uint32_t*>(base + kFnGetJacketPath) == kPinJacket0) &&
        (*reinterpret_cast<const uint32_t*>(base + kFnGetJacketPath + 0x28) == kPinJacket28);
    g_char_mgr_ok =
        (*reinterpret_cast<const uint32_t*>(base + kPinCharMgrAddr0) == kPinCharMgrWord0) &&
        (*reinterpret_cast<const uint32_t*>(base + kPinCharMgrAddr8) == kPinCharMgrWord8);
    std::memset(g_pin_hash, 0xff, sizeof(g_pin_hash));

    fn_eglGetCurrentContext = reinterpret_cast<void* (*)()>(dlsym(RTLD_DEFAULT, "eglGetCurrentContext"));
    if (fn_eglGetCurrentContext) {
        g_last_egl_ctx = fn_eglGetCurrentContext();
    }

    resolve_gl_fn(base, kGotGenBuffers, "glGenBuffers", reinterpret_cast<void**>(&orig_glGenBuffers));
    resolve_gl_fn(base, kGotBindBuffer, "glBindBuffer", reinterpret_cast<void**>(&orig_glBindBuffer));
    resolve_gl_fn(base, kGotDeleteBuffers, "glDeleteBuffers", reinterpret_cast<void**>(&orig_glDeleteBuffers));
    resolve_gl_fn(base, kGotBufferSubData, "glBufferSubData", reinterpret_cast<void**>(&orig_glBufferSubData));
    resolve_gl_fn(base, kGotGetIntegerv, "glGetIntegerv", reinterpret_cast<void**>(&orig_glGetIntegerv));
    resolve_gl_fn(base, kGotPixelStorei, "glPixelStorei", reinterpret_cast<void**>(&orig_glPixelStorei));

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

    ok &= patch_slot(base + kGotBufferData, reinterpret_cast<void*>(&hook_glBufferData),
                     reinterpret_cast<void**>(&orig_glBufferData), 0, "glBufferData");
    ok &= patch_slot(base + kGotTexImage2D, reinterpret_cast<void*>(&hook_glTexImage2D),
                     reinterpret_cast<void**>(&orig_glTexImage2D), 0, "glTexImage2D");

    g_installed.store(ok, std::memory_order_release);
    __android_log_print(ANDROID_LOG_INFO, TAG,
        "Hooks active (base=%p files_dir=%s ok=%d mode=" AKAINE_PERF_MODE "-r17-amiya-perf tier=%c tex_budget=%lluMB avail=%lluMB static_prewarm=%d predictive=%d jacket_pin=%d char_pin=%d)",
        reinterpret_cast<void*>(base),
        g_files_dir[0] ? g_files_dir : "<unset>",
        ok ? 1 : 0,
        g_mem_tier,
        static_cast<unsigned long long>(g_tex_budget_bytes / (1024ull * 1024ull)),
        static_cast<unsigned long long>(g_init_avail_mb),
        g_static_prewarm_enabled ? 1 : 0,
        g_predictive_enabled ? 1 : 0,
        g_jacket_helper_ok ? 1 : 0,
        g_char_mgr_ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}


#else

namespace {

using Addr = uintptr_t;

constexpr const char* TAG = "AkainePerf73";

struct VboSizeSlot {
    uint32_t buf = 0xffffffffu;
    intptr_t size = -1;
};

std::atomic<Addr> g_base{0};
std::atomic<bool> g_installed{false};
std::atomic<pthread_t> g_owner_thread{0};

float g_win_w = 1280.0f;
float g_win_h = 720.0f;
uint64_t g_frame_count = 0;

uint32_t g_array_buf = 0xffffffffu;
VboSizeSlot g_vbo_sizes[256]{};

using FnMainLoop = void (*)(Addr);
using FnVisit5 = void (*)(Addr, Addr, const float*, uint32_t, uint32_t);
using FnGetLocalMat = const float* (*)(Addr);

FnMainLoop orig_mainLoop = nullptr;
FnVisit5 orig_packCellVisit = nullptr;
FnVisit5 orig_songCellVisit = nullptr;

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

bool patch_slot(Addr slot_addr, void* replacement, void** saved_orig, const char* sym_fallback = nullptr) {
    const long pg = sysconf(_SC_PAGESIZE);
    if (pg != 4096 && pg != 16384) return false;
    const Addr page = slot_addr & ~static_cast<Addr>(pg - 1);
    if (mprotect(reinterpret_cast<void*>(page), static_cast<size_t>(pg), PROT_READ | PROT_WRITE) != 0) {
        __android_log_print(ANDROID_LOG_ERROR, TAG, "mprotect failed @ %p", reinterpret_cast<void*>(slot_addr));
        return false;
    }
    Addr cur = *reinterpret_cast<const Addr*>(slot_addr);
    const Addr base = g_base.load(std::memory_order_relaxed);
    if (sym_fallback && cur >= base && cur < base + kRwVa + 0x100000) {
        void* sym = dlsym(RTLD_DEFAULT, sym_fallback);
        if (sym) cur = reinterpret_cast<Addr>(sym);
    }
    if (saved_orig) *saved_orig = reinterpret_cast<void*>(cur);
    __atomic_store_n(reinterpret_cast<Addr*>(slot_addr), reinterpret_cast<Addr>(replacement), __ATOMIC_RELEASE);
    if (kRelroEnd > kRwVa && page >= base + kRwVa && page + static_cast<Addr>(pg) <= base + kRelroEnd) {
        mprotect(reinterpret_cast<void*>(page), static_cast<size_t>(pg), PROT_READ);
    }
    return true;
}

} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_org_cocos2dx_lib_AkainePerf73_prepareNative(JNIEnv*, jclass) {
    g_owner_thread.store(pthread_self(), std::memory_order_release);
    g_array_buf = 0xffffffffu;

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
                     reinterpret_cast<void**>(&orig_packCellVisit));
    ok &= patch_slot(base + kVtSongSelectionCell + 0x338,
                     reinterpret_cast<void*>(&hook_songCellVisit),
                     reinterpret_cast<void**>(&orig_songCellVisit));
    ok &= patch_slot(base + kGotBindBuffer, reinterpret_cast<void*>(&hook_glBindBuffer),
                     reinterpret_cast<void**>(&orig_glBindBuffer), "glBindBuffer");
    ok &= patch_slot(base + kGotDeleteBuffers, reinterpret_cast<void*>(&hook_glDeleteBuffers),
                     reinterpret_cast<void**>(&orig_glDeleteBuffers), "glDeleteBuffers");
    ok &= patch_slot(base + kGotBufferData, reinterpret_cast<void*>(&hook_glBufferData),
                     reinterpret_cast<void**>(&orig_glBufferData), "glBufferData");
    ok &= patch_slot(base + kGotBufferSubData, reinterpret_cast<void*>(&hook_glBufferSubData),
                     reinterpret_cast<void**>(&orig_glBufferSubData), "glBufferSubData");

    g_installed.store(ok, std::memory_order_release);
    __android_log_print(ANDROID_LOG_INFO, TAG,
        "Hooks active (base=%p ok=%d mode=" AKAINE_PERF_MODE "-reloc)",
        reinterpret_cast<void*>(base), ok ? 1 : 0);
    return ok ? JNI_TRUE : JNI_FALSE;
}

#endif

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
