#pragma once

// Generic native dialog inspection & control (11DialogLayer 0x1b7e2d0, 13DialogLayerV2 0x1bcd838).
namespace dialog_cli73 {

constexpr Address kVtDialogLayer = 0x1b7e2d0;
constexpr Address kVtDialogLayerV2 = 0x1bcd838;

struct View {
    bool open = false;
    const char* kind = nullptr;
    Address node = 0;
    Address confirm_button = 0;
    Address cancel_button = 0;
    Address dismiss_button = 0;
    char title[128] = {};
    char body[640] = {};
    char confirm_label[64] = {};
    char cancel_label[64] = {};
};

inline View inspect(Reader& h, const UiTree& tree) {
    View out;
    if (!tree.valid) return out;
    // Prefer the topmost visible 11DialogLayer or 13DialogLayerV2 (highest index in BFS / last mounted).
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled || !cli_ui73::is_visible_node(h, item.node)) continue;
        const Address vt = h.get<Address>(item.node);
        if (vt == module.base + kVtDialogLayer) {
            if (h.readable(item.node, 0x341) && h.get<uint8_t>(item.node + 0x302) == 0 && h.get<uint8_t>(item.node + 0x340) == 0) {
                out.open = true;
                out.kind = "DialogLayer";
                out.node = item.node;
            }
        } else if (vt == module.base + kVtDialogLayerV2) {
            out.open = true;
            out.kind = "DialogLayerV2";
            out.node = item.node;
        }
    }
    if (!out.open || !out.node || h.fault) {
        out = View{};
        return out;
    }

    // Extract title & first body text inside dialog subtree.
    const Address title_node = cli_ui73::find_node_in_subtree(h, tree, out.node, "title");
    if (title_node) {
        cli_ui73::read_label_text(h, title_node, out.title, sizeof(out.title));
    }

    // Buttons: Dialog.csb uses button1 (primary), button2 (cancel), button3 (single OK), button4 (secondary).
    // DialogLayerV2 or custom content dialogs may also use confirm_button / cancel_button / close.
    const Address b1 = cli_ui73::find_button_in_subtree(h, tree, out.node, "button1");
    const Address b2 = cli_ui73::find_button_in_subtree(h, tree, out.node, "button2");
    const Address b3 = cli_ui73::find_button_in_subtree(h, tree, out.node, "button3");
    const Address b4 = cli_ui73::find_button_in_subtree(h, tree, out.node, "button4");
    const Address b_confirm = cli_ui73::find_button_in_subtree(h, tree, out.node, "confirm_button");
    const Address b_cancel = cli_ui73::find_button_in_subtree(h, tree, out.node, "cancel_button");
    const Address b_close = cli_ui73::find_button_in_subtree(h, tree, out.node, "close");

    out.confirm_button = b1 ? b1 : (b3 ? b3 : (b4 ? b4 : b_confirm));
    out.cancel_button = b2 ? b2 : (b_cancel ? b_cancel : b_close);
    out.dismiss_button = b3 ? b3 : (out.cancel_button ? out.cancel_button : out.confirm_button);

    if (out.confirm_button) {
        cli_ui73::read_button_label(h, tree, out.confirm_button, out.confirm_label, sizeof(out.confirm_label));
    }
    if (out.cancel_button) {
        cli_ui73::read_button_label(h, tree, out.cancel_button, out.cancel_label, sizeof(out.cancel_label));
    }

    // Body text: find first non-empty visible Label/Text inside dialog that is not title or a button label.
    for (Size i = 0; i < tree.count; ++i) {
        const Address n = tree.queue[i].node;
        if (!tree.queue[i].ancestors_enabled || !cli_ui73::is_visible_node(h, n)) continue;
        if (n == title_node || !cli_ui73::reaches(h, n, out.node)) continue;
        if ((out.confirm_button && cli_ui73::reaches(h, n, out.confirm_button))
            || (out.cancel_button && cli_ui73::reaches(h, n, out.cancel_button))
            || (out.dismiss_button && cli_ui73::reaches(h, n, out.dismiss_button))) continue;
        char txt[640]{};
        if (cli_ui73::read_label_text(h, n, txt, sizeof(txt)) && txt[0]) {
            if (!out.title[0] || strcmp(txt, out.title)) {
                snprintf(out.body, sizeof(out.body), "%s", txt);
                break;
            }
        }
    }

    if (h.fault) out = View{};
    return out;
}

inline const char* act(const View& view, const char* action) {
    if (!view.open || !view.node) return "DIALOG_UNAVAILABLE";
    if (!strcmp(action, "confirm")) return view.confirm_button ? cli_ui73::click_button(view.confirm_button) : "ACTION_UNAVAILABLE";
    if (!strcmp(action, "cancel")) return view.cancel_button ? cli_ui73::click_button(view.cancel_button) : "ACTION_UNAVAILABLE";
    if (!strcmp(action, "dismiss")) return view.dismiss_button ? cli_ui73::click_button(view.dismiss_button) : "ACTION_UNAVAILABLE";
    return "INVALID_ACTION";
}

inline void write_state(Json& json, const View& view) {
    json.add("{\"open\":"); json.add(view.open ? "true" : "false");
    json.add(",\"kind\":"); if (view.kind) json.string(view.kind); else json.add("null");
    json.add(",\"title\":"); if (view.title[0]) json.string(view.title); else json.add("null");
    json.add(",\"body\":"); if (view.body[0]) json.string(view.body); else json.add("null");
    json.add(",\"confirm_label\":"); if (view.confirm_label[0]) json.string(view.confirm_label); else json.add("null");
    json.add(",\"cancel_label\":"); if (view.cancel_label[0]) json.string(view.cancel_label); else json.add("null");
    json.add(",\"can_confirm\":"); json.add(view.confirm_button ? "true" : "false");
    json.add(",\"can_cancel\":"); json.add(view.cancel_button ? "true" : "false");
    json.add(",\"can_dismiss\":"); json.add(view.dismiss_button ? "true" : "false");
    json.add("}");
}

} // namespace dialog_cli73
