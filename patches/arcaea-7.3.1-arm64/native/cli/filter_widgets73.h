namespace filter_widgets {
inline bool pointer_pin(Address slot, Address expected) {
    Address actual = 0;
    return static_pointer(module.base + slot, &actual) && actual == module.base + expected;
}
inline bool member(const UiTree& tree, Address node, Address parent = 0, bool enabled = false) {
    if (!node || !tree.valid) return false;
    for (Size i = 0; i < tree.count; ++i)
        if (tree.queue[i].node == node)
            return (!parent || tree.queue[i].parent == parent)
                && (!enabled || tree.queue[i].ancestors_enabled);
    return false;
}
inline Address child(Reader& h, const UiTree& tree, Address parent, const char* name, Address vtable) {
    Address result = 0;
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (item.parent != parent || !item.ancestors_enabled || !h.readable(item.node, 0x315)
            || h.get<Address>(item.node) != module.base + vtable
            || h.get<unsigned char>(item.node + 0x1c1) != 1 || !ui_name(h, item.node, name)) continue;
        if (result) return 0;
        result = item.node;
    }
    return h.fault ? 0 : result;
}
inline bool widget(Reader& h, Address node, Address vtable) {
    return h.readable(node, 0x449) && h.get<Address>(node) == module.base + vtable
        && h.get<unsigned char>(node + 0x1c0) == 1 && h.get<unsigned char>(node + 0x1c1) == 1
        && h.get<unsigned char>(node + 0x312) == 1 && h.get<unsigned char>(node + 0x314) == 1 && !h.fault;
}
inline Address callback(Reader& h, Address node, Address vtable, Address invoke, Size size) {
    if (!widget(h, node, 0x1c05b30)
        || h.get<unsigned char>(node + 0x448) != 0
        || h.get<Address>(node + 0x398) || h.get<Address>(node + 0x3a0)
        || h.get<Address>(node + 0x3a8) || h.get<Address>(node + 0x400)) return 0;
    const Address closure = h.get<Address>(node + 0x3d0);
    return h.readable(closure, size) && h.get<Address>(closure) == module.base + vtable
        && pointer_pin(vtable + 0x30, invoke) && pointer_pin(0x1c05b30 + 0x630, 0x180d76c)
        && !h.fault ? closure : 0;
}
inline bool field(Reader& h, Address node) {
    if (!widget(h, node, 0x1bb4ca0) || !h.readable(node, 0x4f1)) return false;
    const Address renderer = h.get<Address>(node + 0x488);
    return h.readable(renderer, 0x7b0) && h.get<Address>(renderer) == module.base + 0x1b20988
        && pointer_pin(0x1b20988 + 0x568, 0xb184bc)
        && pointer_pin(0x1b20988 + 0x560, 0x151d27c)
        && pointer_pin(0x1b20988 + 0x640, 0xc0650c)
        && pointer_pin(0x1b20988 + 0x668, 0x1924228) && !h.fault;
}
}
