#pragma once

// MainMenuScene extras: Cloud Sync upload & SyncConflict resolution, ProfileCardLayer, FriendListNode, OnlinePresent dialog.
namespace mainmenu_extras_cli73 {

constexpr Address kVtMainMenuScene = 0x1b8f858;
constexpr Address kVtSyncConflict = 0x1b977c8;
constexpr Address kVtProfileCard = 0x1ba0090;
constexpr Address kVtFriendList = 0x1bce220;
constexpr Address kVtFriendCell = 0x1c235e0;
constexpr Address kVtSideDialog = 0x1b3f850;

struct SyncExtraView {
    bool can_upload = false;
    bool conflict_open = false;
    bool can_resolve_local = false;
    bool can_resolve_server = false;
    Address sync_button = 0;
    Address upload_button = 0;
    Address download_button = 0;
};

struct ProfileView {
    bool available = false;
    bool open = false;
    bool can_open = false;
    bool can_close = false;
    char username[64] = {};
    Address open_button = 0;
    Address close_button = 0;
};

struct FriendsView {
    bool available = false;
    bool open = false;
    bool add_dialog_open = false;
    int count = 0;
    char friend_code[24] = {};
    Address network_button = 0;
    Address close_button = 0;
    Address add_button = 0;
    Address add_field = 0;
    Address add_confirm_button = 0;
    Address remove_buttons[16] = {};
    int remove_count = 0;
};

struct PresentView {
    bool available = false;
    bool open = false;
    bool can_claim = false;
    bool can_close = false;
    char title[128] = {};
    char body[256] = {};
    Address claim_button = 0;
    Address close_button = 0;
};

struct BundleView {
    SyncExtraView sync_extra;
    ProfileView profile;
    FriendsView friends;
    PresentView present;
};

inline BundleView inspect(Reader& h, Address scene, const UiTree& tree, const dialog_cli73::View& dlg) {
    BundleView out;
    if (!tree.valid || !scene || !h.readable(scene, sizeof(Address))) return out;
    const bool is_main = (h.get<Address>(scene) == module.base + kVtMainMenuScene);
    if (!is_main) return out;

    out.profile.available = true;
    out.friends.available = true;
    out.present.available = true;

    Address side_dialog = 0;
    Address conflict_layer = 0;
    Address profile_layer = 0;
    Address friend_list = 0;

    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled || !cli_ui73::is_visible_node(h, item.node)) continue;
        const Address vt = h.get<Address>(item.node);
        if (vt == module.base + kVtSideDialog) side_dialog = item.node;
        else if (vt == module.base + kVtSyncConflict) conflict_layer = item.node;
        else if (vt == module.base + kVtProfileCard) profile_layer = item.node;
        else if (vt == module.base + kVtFriendList) friend_list = item.node;
    }

    // 1. Network button on MainMenuScene
    out.friends.network_button = cli_ui73::find_button_in_subtree(h, tree, scene, "networkButton");

    // 2. LoggedInNetwork side dialog buttons
    if (side_dialog) {
        out.sync_extra.sync_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "sync_button");
        out.sync_extra.can_upload = (out.sync_extra.sync_button != 0);

        out.profile.open_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "profilecard_button");
        out.profile.can_open = (!profile_layer && out.profile.open_button != 0);

        out.friends.open = (friend_list != 0) || (cli_ui73::find_button_in_subtree(h, tree, side_dialog, "addfriend_button") != 0);
        out.friends.add_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "addfriend_button");
        out.friends.close_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "close");
        if (!out.friends.close_button) {
            out.friends.close_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "button_close");
        }
        if (!out.friends.close_button) {
            out.friends.close_button = cli_ui73::find_button_in_subtree(h, tree, side_dialog, "back_button");
        }
        if (!out.friends.close_button) {
            out.friends.close_button = cli_ui73::find_button_in_subtree(h, tree, scene, "leftButton");
        }
        const Address fc = cli_ui73::find_node_in_subtree(h, tree, side_dialog, "friendCode");
        if (fc) cli_ui73::read_label_text(h, fc, out.friends.friend_code, sizeof(out.friends.friend_code));
    }

    // 3. SyncConflictUILayer (uploadButton = local, downloadButton = server)
    if (conflict_layer) {
        out.sync_extra.conflict_open = true;
        out.sync_extra.upload_button = cli_ui73::find_button_in_subtree(h, tree, conflict_layer, "uploadButton");
        out.sync_extra.download_button = cli_ui73::find_button_in_subtree(h, tree, conflict_layer, "downloadButton");
        out.sync_extra.can_resolve_local = (out.sync_extra.upload_button != 0);
        out.sync_extra.can_resolve_server = (out.sync_extra.download_button != 0);
    }

    // 4. ProfileCardLayer
    if (profile_layer) {
        out.profile.open = true;
        const Address u = cli_ui73::find_node_in_subtree(h, tree, profile_layer, "username");
        if (u) cli_ui73::read_label_text(h, u, out.profile.username, sizeof(out.profile.username));
        const Address direct_close = h.readable(profile_layer, 0x328) ? h.get<Address>(profile_layer + 0x320) : 0;
        if (cli_ui73::is_clickable_button(h, direct_close)) {
            out.profile.close_button = direct_close;
        }
        if (!out.profile.close_button) {
            out.profile.close_button = cli_ui73::find_button_in_subtree(h, tree, profile_layer, "button_close");
        }
        if (!out.profile.close_button) {
            out.profile.close_button = cli_ui73::find_button_in_subtree(h, tree, profile_layer, "close");
        }
        if (!out.profile.close_button) {
            out.profile.close_button = cli_ui73::find_button_in_subtree(h, tree, profile_layer, "back_button");
        }
        if (!out.profile.close_button) {
            out.profile.close_button = cli_ui73::find_button_in_subtree(h, tree, profile_layer, "blockTouchButton");
        }
        if (!out.profile.close_button) {
            out.profile.close_button = cli_ui73::find_button_in_subtree(h, tree, scene, "leftButton");
        }
        out.profile.can_close = (out.profile.close_button != 0);
    }

    // 5. FriendUserCells & InputTextDialog
    for (Size i = 0; i < tree.count; ++i) {
        const auto& item = tree.queue[i];
        if (!item.ancestors_enabled || !cli_ui73::is_visible_node(h, item.node)) continue;
        if (h.get<Address>(item.node) == module.base + kVtFriendCell) {
            ++out.friends.count;
            if (out.friends.remove_count < 16) {
                const Address rm = cli_ui73::find_button_in_subtree(h, tree, item.node, "remove_button");
                if (rm) out.friends.remove_buttons[out.friends.remove_count++] = rm;
            }
        }
    }
    if (dlg.open && dlg.node) {
        const Address fld = cli_ui73::find_textfield_in_subtree(h, tree, dlg.node, "field");
        if (fld) {
            out.friends.add_dialog_open = true;
            out.friends.add_field = fld;
            out.friends.add_confirm_button = dlg.confirm_button;
        }
        // Check if active native DialogLayer is a Present reward dialog (title contains "Present")
        if (dlg.title[0] && (strstr(dlg.title, "Present") || strstr(dlg.title, "PRESENT") || strstr(dlg.title, "Gift"))) {
            out.present.open = true;
            snprintf(out.present.title, sizeof(out.present.title), "%s", dlg.title);
            snprintf(out.present.body, sizeof(out.present.body), "%s", dlg.body);
            out.present.claim_button = dlg.confirm_button;
            out.present.close_button = dlg.cancel_button ? dlg.cancel_button : dlg.dismiss_button;
            out.present.can_claim = (out.present.claim_button != 0);
            out.present.can_close = (out.present.close_button != 0);
        }
    }

    if (h.fault) out = BundleView{};
    return out;
}

inline const char* act_sync_extra(const SyncExtraView& view, const char* arg) {
    if (!strcmp(arg, "upload")) {
        return view.sync_button ? cli_ui73::click_button(view.sync_button) : "SYNC_UNAVAILABLE";
    }
    if (!strcmp(arg, "resolve:local")) {
        return view.upload_button ? cli_ui73::click_button(view.upload_button) : "SYNC_CONFLICT_UNAVAILABLE";
    }
    if (!strcmp(arg, "resolve:server")) {
        return view.download_button ? cli_ui73::click_button(view.download_button) : "SYNC_CONFLICT_UNAVAILABLE";
    }
    return "INVALID_ARGUMENT";
}

inline const char* act_profile(const ProfileView& view, const char* arg, bool* immediate_done) {
    if (immediate_done) *immediate_done = false;
    if (!strcmp(arg, "open")) {
        if (view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return view.open_button ? cli_ui73::click_button(view.open_button) : "PROFILE_UNAVAILABLE";
    }
    if (!strcmp(arg, "close")) {
        if (!view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return view.close_button ? cli_ui73::click_button(view.close_button) : "PROFILE_UNAVAILABLE";
    }
    return "INVALID_ARGUMENT";
}

inline const char* act_friends(Reader& h, const FriendsView& view, const char* arg, bool* immediate_done) {
    if (immediate_done) *immediate_done = false;
    if (!strcmp(arg, "open")) {
        if (view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return view.network_button ? cli_ui73::click_button(view.network_button) : "FRIENDS_UNAVAILABLE";
    }
    if (!strcmp(arg, "close")) {
        if (!view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return view.close_button ? cli_ui73::click_button(view.close_button) : "FRIENDS_UNAVAILABLE";
    }
    if (!strncmp(arg, "add:", 4)) {
        const char* code = arg + 4;
        if (view.add_dialog_open && view.add_field && view.add_confirm_button) {
            const char* err = cli_ui73::set_textfield_string(h, view.add_field, code);
            if (err) return err;
            return cli_ui73::click_button(view.add_confirm_button);
        }
        if (view.add_button) {
            return cli_ui73::click_button(view.add_button);
        }
        return "FRIENDS_UNAVAILABLE";
    }
    if (!strncmp(arg, "delete:", 7)) {
        const int idx = int(std::strtol(arg + 7, nullptr, 10));
        if (idx < 0 || idx >= view.remove_count || !view.remove_buttons[idx]) return "FRIENDS_UNAVAILABLE";
        return cli_ui73::click_button(view.remove_buttons[idx]);
    }
    return "INVALID_ARGUMENT";
}

inline const char* act_present(const PresentView& view, const char* arg, bool* immediate_done) {
    if (immediate_done) *immediate_done = false;
    if (!strcmp(arg, "open")) {
        // Presents pop automatically in MainMenuScene when unclaimed presents exist on the account.
        if (view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return "NO_PENDING_PRESENTS";
    }
    if (!strcmp(arg, "claim")) {
        return view.claim_button ? cli_ui73::click_button(view.claim_button) : "PRESENT_UNAVAILABLE";
    }
    if (!strcmp(arg, "close")) {
        if (!view.open) { if (immediate_done) *immediate_done = true; return nullptr; }
        return view.close_button ? cli_ui73::click_button(view.close_button) : "PRESENT_UNAVAILABLE";
    }
    return "INVALID_ARGUMENT";
}

inline void write_profile(Json& json, const ProfileView& v) {
    json.add("{\"available\":"); json.add(v.available ? "true" : "false");
    json.add(",\"open\":"); json.add(v.open ? "true" : "false");
    json.add(",\"can_open\":"); json.add(v.can_open ? "true" : "false");
    json.add(",\"can_close\":"); json.add(v.can_close ? "true" : "false");
    json.add(",\"username\":"); if (v.username[0]) json.string(v.username); else json.add("null");
    json.add("}");
}

inline void write_friends(Json& json, const FriendsView& v) {
    char num[24];
    json.add("{\"available\":"); json.add(v.available ? "true" : "false");
    json.add(",\"open\":"); json.add(v.open ? "true" : "false");
    json.add(",\"add_dialog_open\":"); json.add(v.add_dialog_open ? "true" : "false");
    json.add(",\"count\":"); snprintf(num, sizeof(num), "%d", v.count); json.add(num);
    json.add(",\"friend_code\":"); if (v.friend_code[0]) json.string(v.friend_code); else json.add("null");
    json.add(",\"can_open\":"); json.add(v.network_button ? "true" : "false");
    json.add(",\"can_close\":"); json.add(v.close_button ? "true" : "false");
    json.add(",\"can_add\":"); json.add((v.add_button || v.add_dialog_open) ? "true" : "false");
    json.add(",\"removable_count\":"); snprintf(num, sizeof(num), "%d", v.remove_count); json.add(num);
    json.add("}");
}

inline void write_present(Json& json, const PresentView& v) {
    json.add("{\"available\":"); json.add(v.available ? "true" : "false");
    json.add(",\"open\":"); json.add(v.open ? "true" : "false");
    json.add(",\"can_claim\":"); json.add(v.can_claim ? "true" : "false");
    json.add(",\"can_close\":"); json.add(v.can_close ? "true" : "false");
    json.add(",\"title\":"); if (v.title[0]) json.string(v.title); else json.add("null");
    json.add(",\"body\":"); if (v.body[0]) json.string(v.body); else json.add("null");
    json.add("}");
}

} // namespace mainmenu_extras_cli73
