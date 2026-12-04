#include "note_speed_pins.h"
namespace preplay73 {
struct Item {
    const char* kind = "tutorial";
    const char* id = "unknown_progression_guide";
    Address node = 0, listener = 0, callback = 0, gate = 0, banner = 0;
    bool active = false, visible = false, blocks_input = false, can_advance = false, advance_ready = false;
    unsigned opacity = 0;
    Size step_index = 0, pending_steps = 0;
    Address set_button = 0, continuation = 0;
    bool can_set_speed = false;
    bool listener_registered = false, listener_paused = false, listener_enabled = false, listener_swallow = false;
    bool owner_validated = false, callback_owned = false;
};
inline bool flag(Reader& h, Address at, bool* out) {
    if (!h.readable(at, 1)) return false;
    const unsigned char value = h.get<unsigned char>(at);
    if (value > 1 || h.fault) return false;
    *out = value == 1;
    return true;
}
inline bool exact(Reader& h, Address object, Size size, Address type) {
    return h.readable(object, size) && h.get<Address>(object) == module.base + type && !h.fault;
}
inline bool speed_pins() {
    for (const auto& pin : CLI_NOTE_SPEED_PINS)
        if (!in_ranges(module.executable, module.executable_count, module.base + pin.address, pin.size)
            || !same_bytes(reinterpret_cast<const unsigned char*>(module.base + pin.address), pin.bytes, pin.size)) return false;
    return true;
}
inline bool speed_pointer(Address at, Address expected) {
    Address actual = 0;
    return static_pointer(module.base + at, &actual) && actual == module.base + expected;
}
inline bool speed_name(Reader& h, Address node, const char* name) {
    const Size n = strlen(name);
    if (!h.readable(node + 0x160, 24) || n > 22 || h.get<unsigned char>(node + 0x160) != n * 2) return false;
    return !memcmp(reinterpret_cast<const void*>(node + 0x161), name, n + 1);
}
inline bool speed_child(Reader& h, Address node, Address parent) {
    return h.readable(node, 0x1da) && h.get<Address>(node + 0x148) == parent && !h.fault;
}
inline bool speed_listener(Reader& h, Address overlay, Address layer, Item& item) {
    if (!exact(h, overlay, 0x323, 0x1ba1c10) || !speed_child(h, overlay, layer)) return false;
    item.listener = h.get<Address>(overlay + 0x318);
    if (!exact(h, item.listener, 0x159, 0x1babcd8) || h.get<Address>(item.listener + 0x68) != overlay) return false;
    bool registered = false, paused = false, enabled = false, swallow = false;
    if (!flag(h, item.listener + 0x60, &registered) || !flag(h, item.listener + 0x70, &paused)
        || !flag(h, item.listener + 0x71, &enabled) || !flag(h, item.listener + 0x158, &swallow)) return false;
    const Address began = h.get<Address>(item.listener + 0xa0);
    if (!exact(h, began, 0x20, 0x1b927b0) || h.get<Address>(began + 8) != 0x548
        || h.get<Address>(began + 0x10) != 1 || h.get<Address>(began + 0x18) != overlay) return false;
    item.listener_registered = registered; item.listener_paused = paused;
    item.listener_enabled = enabled; item.listener_swallow = swallow;
    item.blocks_input = registered && !paused && enabled && swallow;
    return !h.fault;
}
inline bool note_speed(Reader& h, Address scene, Address layer, bool ancestors_visible, bool ancestors_running, Item& item) {
    if (!speed_pins() || !exact(h, scene, 0x3b0, 0x1b73dd0) || !exact(h, layer, 0x320, 0x1b65388)
        || !speed_child(h, layer, scene)) return false;
    item.id = "note_speed_setup"; item.node = layer;
    bool running = false, visible = false, closing = false;
    if (!flag(h, layer + 0x1c0, &running) || !flag(h, layer + 0x1c1, &visible)
        || !flag(h, layer + 0x31c, &closing)) return false;
    item.active = ancestors_running && running;
    item.visible = ancestors_visible && visible;
    item.opacity = h.get<unsigned char>(layer + 0x1d0);
    item.step_index = h.get<unsigned>(layer + 0x314);
    if (item.step_index < 10 || item.step_index > 65 || !speed_listener(h, h.get<Address>(layer + 0x2d0), layer, item)) return false;
    const Address root = h.get<Address>(layer + 0x2d8);
    if (!exact(h, root, 0x1da, 0x1bf8c28) || !speed_child(h, root, layer)) return false;
    bool root_visible = false, root_running = false;
    if (!flag(h, root + 0x1c0, &root_running) || !flag(h, root + 0x1c1, &root_visible)) return false;
    item.visible = item.visible && root_visible;
    item.banner = root;
    const Address vector = h.get<Address>(root + 0x140);
    if (!h.readable(vector, 24)) return false;
    const Address begin = h.get<Address>(vector), end = h.get<Address>(vector + 8), cap = h.get<Address>(vector + 16);
    if (end < begin || cap < end || (end - begin) % 8 || (cap - begin) % 8 || cap - begin > 128 * 8
        || !h.readable(begin, end - begin)) return false;
    for (Address at = begin; at < end; at += 8) {
        const Address child = h.get<Address>(at);
        if (!speed_child(h, child, root)) return false;
        if (!speed_name(h, child, "set_button")) continue;
        if (item.set_button || !exact(h, child, 0x449, 0x1c05b30)) return false;
        item.set_button = child;
    }
    if (!item.set_button) return false;
    const Address button = item.set_button;
    item.callback = h.get<Address>(button + 0x3d0);
    if (!exact(h, item.callback, 0x40, 0x1ba9680) || h.get<Address>(item.callback + 8) != layer
        || h.get<Address>(item.callback + 0x10) != layer || !speed_pointer(0x1ba9680 + 0x30, 0xd553c0)
        || !speed_pointer(0x1c05b30 + 0x630, 0x180d76c)) return false;
    for (Address offset = 0x18; offset <= 0x38; offset += 8)
        if (!speed_child(h, h.get<Address>(item.callback + offset), root)) return false;
    item.continuation = h.get<Address>(layer + 0x300);
    if (!exact(h, item.continuation, 0x34, 0x1b8a4f8) || h.get<Address>(item.continuation + 8) != scene
        || h.get<Address>(item.continuation + 0x10) != scene || !speed_pointer(0x1b8a4f8 + 0x30, 0x1067a38)) return false;
    bool button_visible = false, button_running = false, enabled = false, touch = false;
    if (!flag(h, button + 0x1c0, &button_running) || !flag(h, button + 0x1c1, &button_visible)
        || !flag(h, button + 0x312, &enabled) || !flag(h, button + 0x314, &touch)) return false;
    const bool no_competing = !h.get<Address>(button + 0x398) && !h.get<Address>(button + 0x3a0)
        && !h.get<Address>(button + 0x3a8) && !h.get<Address>(button + 0x400) && h.get<unsigned char>(button + 0x448) == 0;
    item.owner_validated = true; item.callback_owned = true;
    item.can_set_speed = item.active && item.visible && root_running && !closing && item.blocks_input && button_running && button_visible
        && enabled && touch && no_competing && h.get<unsigned>(layer + 0x310) == 0
        && h.get<Address>(item.continuation + 0x28) == 0 && h.get<unsigned>(item.continuation + 0x30) == 0;
    return !h.fault;
}
}
