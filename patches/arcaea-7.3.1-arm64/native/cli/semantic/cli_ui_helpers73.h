#pragma once
#include <dlfcn.h>

// Shared read-only UI inspection and verified native widget helpers for 7.3.1 CLI modules.
namespace cli_ui73 {

constexpr Address kVtButton = 0x1c05b30;
constexpr Address kVtText = 0x1be78d8;
constexpr Address kVtLabel = 0x1b29428;
constexpr Address kVtTextField = 0x1bb4ca0;
constexpr Address kVtTextFieldRenderer = 0x1b20988;
constexpr Address kFnButtonReleaseUp = 0x180d76c;
constexpr Address kFnTextFieldSetString = 0x151d27c;
constexpr Address kPltStringAssignCstr = 0x1b05d40;
constexpr Address kPltOperatorDelete = 0x1b05b80;

struct LibcxxStr {
    uint8_t tag = 0;
    uint8_t pad[7]{};
    size_t size = 0;
    char* ptr = nullptr;
};
static_assert(sizeof(LibcxxStr) == 24, "LibcxxStr must be 24 bytes");

inline bool read_libcxx(Reader& h, Address addr, char* out, Size cap) {
    if (!out || cap < 2) return false;
    out[0] = '\0';
    if (!addr || !h.readable(addr, 24)) return false;
    const uint8_t tag = h.get<uint8_t>(addr);
    const bool is_long = (tag & 1u) != 0u;
    const Size len = is_long ? h.get<Size>(addr + 8) : Size(tag >> 1);
    const Address data = is_long ? h.get<Address>(addr + 16) : (addr + 1);
    if (h.fault || len == 0 || len > 1024 || !data || !h.readable(data, len)) return false;
    const Size cp = (len < cap - 1) ? len : (cap - 1);
    for (Size i = 0; i < cp; ++i) {
        out[i] = static_cast<char>(h.get<uint8_t>(data + i));
    }
    out[cp] = '\0';
    return !h.fault;
}

inline bool read_node_name(Reader& h, Address node, char* out, Size cap) {
    return read_libcxx(h, node + 0x160, out, cap);
}

inline bool name_eq(Reader& h, Address node, const char* expected) {
    char buf[96]{};
    return expected && read_node_name(h, node, buf, sizeof(buf)) && !strcmp(buf, expected);
}

inline bool read_label_text(Reader& h, Address node, char* out, Size cap) {
    if (!node || !h.readable(node, 0x2e8)) return false;
    const Address vt = h.get<Address>(node);
    if (vt == module.base + kVtText) {
        if (!h.readable(node, 0x4c0)) return false;
        const Address renderer = h.get<Address>(node + 0x4b8);
        if (!renderer || !h.readable(renderer, 0x2e8) || h.get<Address>(renderer) != module.base + kVtLabel) return false;
        return read_libcxx(h, renderer + 0x2d0, out, cap);
    }
    if (vt != module.base + kVtLabel) return false;
    return read_libcxx(h, node + 0x2d0, out, cap);
}

inline bool reaches(Reader& h, Address child, Address ancestor) {
    if (!child || !ancestor) return false;
    Address seen[24]{};
    for (Size i = 0; i < 24 && child; ++i) {
        if (child == ancestor) return true;
        if (!h.readable(child, 0x150)) return false;
        for (Size j = 0; j < i; ++j) if (seen[j] == child) return false;
        seen[i] = child;
        child = h.get<Address>(child + 0x148);
    }
    return false;
}

inline bool is_visible_node(Reader& h, Address node) {
    return node && h.readable(node, 0x1c2)
        && h.get<uint8_t>(node + 0x1c0) == 1
        && h.get<uint8_t>(node + 0x1c1) == 1 && !h.fault;
}

inline bool is_clickable_button(Reader& h, Address node) {
    return node && h.readable(node, 0x449)
        && h.get<Address>(node) == module.base + kVtButton
        && h.get<uint8_t>(node + 0x1c0) == 1
        && h.get<uint8_t>(node + 0x1c1) == 1
        && h.get<uint8_t>(node + 0x312) == 1
        && h.get<uint8_t>(node + 0x314) == 1
        && !h.fault;
}

inline bool is_visible_textfield(Reader& h, Address node) {
    if (!node || !h.readable(node, 0x4f1) || h.get<Address>(node) != module.base + kVtTextField) return false;
    if (h.get<uint8_t>(node + 0x1c0) != 1 || h.get<uint8_t>(node + 0x1c1) != 1) return false;
    const Address renderer = h.get<Address>(node + 0x488);
    return renderer && h.readable(renderer, 0x7b0)
        && h.get<Address>(renderer) == module.base + kVtTextFieldRenderer && !h.fault;
}

inline Address find_button_in_subtree(Reader& h, const UiTree& tree, Address root, const char* name) {
    if (!root || !name) return 0;
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled) continue;
        if (!is_clickable_button(h, item.node)) continue;
        if (!name_eq(h, item.node, name)) continue;
        if (reaches(h, item.node, root)) return item.node;
    }
    return 0;
}

inline Address find_node_in_subtree(Reader& h, const UiTree& tree, Address root, const char* name) {
    if (!root || !name) return 0;
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled || !is_visible_node(h, item.node)) continue;
        if (!name_eq(h, item.node, name)) continue;
        if (reaches(h, item.node, root)) return item.node;
    }
    return 0;
}

inline Address find_textfield_in_subtree(Reader& h, const UiTree& tree, Address root, const char* name) {
    if (!root || !name) return 0;
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled || !is_visible_textfield(h, item.node)) continue;
        if (!name_eq(h, item.node, name)) continue;
        if (reaches(h, item.node, root)) return item.node;
    }
    return 0;
}

inline bool read_button_label(Reader& h, const UiTree& tree, Address button, char* out, Size cap) {
    if (!button || !out || cap < 2) return false;
    out[0] = '\0';
    for (Size i = 0; i < tree.count; ++i) {
        const Address node = tree.queue[i].node;
        if (!is_visible_node(h, node)) continue;
        if (!reaches(h, node, button)) continue;
        if (read_label_text(h, node, out, cap) && out[0]) return true;
    }
    return false;
}

inline const char* click_button(Address button) {
    if (!button) return "ACTION_UNAVAILABLE";
    if (!cli_dispatch_allowed()) return "EXPIRED";
    OfficialHost host;
    host.call<void>(kFnButtonReleaseUp, button);
    return host.fault ? "NATIVE_GUARD" : nullptr;
}

inline const char* set_textfield_string(Reader& h, Address field, const char* text) {
    if (!is_visible_textfield(h, field) || !text) return "ACTION_UNAVAILABLE";
    if (!cli_dispatch_allowed()) return "EXPIRED";
    const Address renderer = h.get<Address>(field + 0x488);
    if (!renderer || h.fault) return "NATIVE_GUARD";
    LibcxxStr str{};
    OfficialHost host;
    host.call<Address>(kPltStringAssignCstr, Address(&str), Address(text));
    if (!host.fault) {
        host.call<void>(kFnTextFieldSetString, renderer, Address(&str));
    }
    if ((str.tag & 1u) != 0u && str.ptr != nullptr) {
        host.call<void>(kPltOperatorDelete, Address(str.ptr));
    }
    return host.fault ? "NATIVE_GUARD" : nullptr;
}

// Optional cross-library hooks exposed by libakaine_perf73.so (r18-x10).
// Android Bionic loads System.loadLibrary targets with RTLD_LOCAL, so resolve via RTLD_NOLOAD handle first.
inline void* perf_sym(const char* name) {
    static void* handle = nullptr;
    if (!handle) handle = dlopen("libakaine_perf73.so", RTLD_NOW | RTLD_NOLOAD);
    void* sym = handle ? dlsym(handle, name) : nullptr;
    return sym ? sym : dlsym(RTLD_DEFAULT, name);
}

inline int perf_april_fools_get() {
    using Fn = int (*)();
    void* sym = perf_sym("akaine_perf73_april_fools_get");
    return sym ? reinterpret_cast<Fn>(sym)() : -1;
}

inline int perf_april_fools_set(bool enabled, bool show_dialog) {
    using Fn = int (*)(int, int);
    void* sym = perf_sym("akaine_perf73_april_fools_set");
    return sym ? reinterpret_cast<Fn>(sym)(enabled ? 1 : 0, show_dialog ? 1 : 0) : 0;
}

inline int perf_chat_send(const char* text) {
    using Fn = int (*)(const char*);
    void* sym = perf_sym("akaine_perf73_chat_send");
    return (sym && text) ? reinterpret_cast<Fn>(sym)(text) : 0;
}

inline int perf_chat_set_panel(bool open) {
    using Fn = int (*)(int);
    void* sym = perf_sym("akaine_perf73_chat_set_panel");
    return sym ? reinterpret_cast<Fn>(sym)(open ? 1 : 0) : 0;
}

inline bool perf_chat_snapshot(char* out, int cap) {
    using Fn = int (*)(char*, int);
    void* sym = perf_sym("akaine_perf73_chat_snapshot");
    return sym && out && cap > 2 && reinterpret_cast<Fn>(sym)(out, cap) > 0;
}

inline const char* april_fools_target_for(const char* parent_id) {
    if (!parent_id) return nullptr;
    struct Pair { const char* p; const char* af; };
    constexpr Pair kPairs[9] = {
        {"ignotus", "ignotusafterburn"},
        {"redandblue", "redandblueandgreen"},
        {"singularity", "singularityvvvip"},
        {"dropdead", "overdead"},
        {"maliciousmischance", "mismal"},
        {"ifi", "ifirmx"},
        {"hivemind", "hivemindrmx"},
        {"livefastdieyoung", "lfdyrmx"},
        {"unknownlevels", "unknownrmx"},
    };
    for (const auto& pair : kPairs) {
        if (!strcmp(pair.p, parent_id)) return pair.af;
    }
    return nullptr;
}

} // namespace cli_ui73
