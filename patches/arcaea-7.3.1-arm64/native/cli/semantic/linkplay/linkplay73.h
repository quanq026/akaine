#pragma once

// Link Play room lifecycle, voting, ready-up, stickers, result continue, and RAM chat bridge.
namespace linkplay_cli73 {

constexpr Address kGlobalContextSlot = 0x1c33348;
constexpr Address kVtLobbyLayer = 0x1c05220;
constexpr Address kVtVotingLayer = 0x1b8cc80;
constexpr Address kVtReadyUpLayer = 0x1b70698;
constexpr Address kVtStickerTray = 0x1bdfc20;
constexpr Address kVtLinkPlayResult = 0x1ba86c8;
constexpr Address kVtParallelLinkPlayResult = 0x1bfa7c8;
constexpr Address kVtSongSelectScene = 0x1b73dd0;
constexpr Address kVtMainMenuScene = 0x1b8f858;

struct View {
    bool active = false;
    uint32_t active_state = 0;
    uint32_t conn_phase = 0;
    bool token_present = false;
    char room_code[16] = {};
    const char* stage = "idle"; // idle | connect | lobby | voting | ready_up | gameplay | result

    Address scene = 0;
    Address lobby_layer = 0;
    Address voting_layer = 0;
    Address ready_layer = 0;
    Address sticker_tray = 0;

    Address open_button = 0;
    Address create_button = 0;
    Address join_button = 0;
    Address room_code_field = 0;
    Address ready_button = 0;
    Address skip_vote_button = 0;
    Address sticker_open_button = 0;
    Address sticker_buttons[5] = {};
    Address vote_buttons[4] = {};
    Address leave_button = 0;
    Address quit_button = 0;
    Address toggle_button = 0;
    Address result_continue_button = 0;
};

inline View inspect(Reader& h, Address scene, const char* klass, const UiTree& tree) {
    View out;
    out.scene = scene;

    // 1. Read MultiplayerManager state from global context slot (*(*(base+0x1c33348)) + 0xb0).
    if (h.readable(module.base + kGlobalContextSlot, sizeof(Address))) {
        const Address ctx_ptr = h.get<Address>(module.base + kGlobalContextSlot);
        const Address ctx = (ctx_ptr && h.readable(ctx_ptr, sizeof(Address))) ? h.get<Address>(ctx_ptr) : 0;
        const Address mp = (ctx && h.readable(ctx + 0xb0, sizeof(Address))) ? h.get<Address>(ctx + 0xb0) : 0;
        if (mp && h.readable(mp, 0xa8)) {
            out.active_state = h.get<uint8_t>(mp + 0x08);
            out.conn_phase = h.get<uint32_t>(mp + 0x0c);
            out.active = (out.active_state != 0u);
            const uint64_t tok = h.get<uint64_t>(mp + 0x88);
            out.token_present = (tok != 0ull);
            cli_ui73::read_libcxx(h, mp + 0x58, out.room_code, sizeof(out.room_code));
        }
    }

    if (!scene) return out;

    const Address svt = h.readable(scene, sizeof(Address)) ? h.get<Address>(scene) : 0;
    const bool is_lp_result = (svt == module.base + kVtLinkPlayResult) || (svt == module.base + kVtParallelLinkPlayResult);
    const bool is_song_select = (svt == module.base + kVtSongSelectScene);
    const bool is_game = klass && !strcmp(klass, "9GameScene");

    Address voting_candidate = 0;
    Address ready_candidate = 0;
    Address sticker_candidate = 0;
    if (tree.valid) {
        for (Size i = 0; i < tree.count; ++i) {
            const auto& item = tree.queue[i];
            if (!item.ancestors_enabled || !cli_ui73::is_visible_node(h, item.node)) continue;
            const Address vt = h.get<Address>(item.node);
            if (vt == module.base + kVtLobbyLayer && !is_song_select) out.lobby_layer = item.node;
            else if (vt == module.base + kVtVotingLayer) voting_candidate = item.node;
            else if (vt == module.base + kVtReadyUpLayer) ready_candidate = item.node;
            else if (vt == module.base + kVtStickerTray) sticker_candidate = item.node;
        }
    }

    if (is_song_select && h.readable(scene, 0x520)) {
        const Address online_btn = h.get<Address>(scene + 0x498);
        if (cli_ui73::is_clickable_button(h, online_btn)) {
            out.open_button = online_btn;
        }
        const Address quit_btn = h.get<Address>(scene + 0x508);
        if (out.active && cli_ui73::is_clickable_button(h, quit_btn)) {
            out.quit_button = quit_btn;
            out.leave_button = quit_btn;
        }
        const uint32_t lp_drawer_mode = h.get<uint32_t>(scene + 0x4b0);
        const Address lobby = h.get<Address>(scene + 0x4b8);
        if (lobby && h.readable(lobby, 0xcb0) && h.get<Address>(lobby) == module.base + kVtLobbyLayer) {
            const bool drawer_open = cli_ui73::is_visible_node(h, lobby) || (lp_drawer_mode != 0u);
            const Address toggle_btn = h.get<Address>(lobby + 0x7c8);
            if (cli_ui73::is_clickable_button(h, toggle_btn)) {
                out.toggle_button = toggle_btn;
            }
            if (!out.open_button && !drawer_open && out.toggle_button) {
                out.open_button = out.toggle_button;
            }
            if (drawer_open) {
                out.lobby_layer = lobby;
                const Address create_btn = h.get<Address>(lobby + 0x820);
                const Address join_btn = h.get<Address>(lobby + 0x818);
                const Address options_btn = h.get<Address>(lobby + 0x830);
                const Address code_tf = h.get<Address>(lobby + 0x840);
                const Address skip_btn = h.get<Address>(lobby + 0x880);
                const Address sticker_btn = h.get<Address>(lobby + 0x838);
                if (cli_ui73::is_clickable_button(h, create_btn)) out.create_button = create_btn;
                if (cli_ui73::is_clickable_button(h, join_btn)) out.join_button = join_btn;
                if (cli_ui73::is_visible_textfield(h, code_tf)) out.room_code_field = code_tf;
                if (cli_ui73::is_clickable_button(h, skip_btn)) out.skip_vote_button = skip_btn;
                if (cli_ui73::is_clickable_button(h, sticker_btn)) out.sticker_open_button = sticker_btn;
                if (!out.leave_button) {
                    if (out.toggle_button) {
                        out.leave_button = out.toggle_button;
                    } else if (out.active && cli_ui73::is_clickable_button(h, options_btn)) {
                        out.leave_button = options_btn;
                    }
                }
            }
        }
        if (!voting_candidate) {
            const Address v = h.get<Address>(scene + 0x4c0);
            if (v && cli_ui73::is_visible_node(h, v) && h.get<Address>(v) == module.base + kVtVotingLayer) {
                voting_candidate = v;
            }
        }
        if (!sticker_candidate) {
            const Address s = h.get<Address>(scene + 0x4c8);
            if (s && cli_ui73::is_visible_node(h, s) && h.get<Address>(s) == module.base + kVtStickerTray) {
                sticker_candidate = s;
            }
        }
    }

    if (tree.valid && out.lobby_layer) {
        if (!out.create_button) out.create_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "create_button");
        if (!out.join_button) out.join_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "join_button");
        if (!out.room_code_field) out.room_code_field = cli_ui73::find_textfield_in_subtree(h, tree, out.lobby_layer, "room_code_input");
        if (!out.skip_vote_button) out.skip_vote_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "skipvote_button");
        if (!out.sticker_open_button) out.sticker_open_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "sticker_button");
        if (!out.leave_button) out.leave_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "close");
        if (!out.open_button) out.open_button = cli_ui73::find_button_in_subtree(h, tree, out.lobby_layer, "toggle_button");
    }

    if (tree.valid && out.active && voting_candidate) {
        // Collect up to 4 song vote buttons named "button" inside MultiplayerVotingLayer.
        // Only treat MultiplayerVotingLayer as active when at least one vote button is clickable.
        size_t vc = 0;
        for (Size i = 0; i < tree.count && vc < 4; ++i) {
            const auto& item = tree.queue[i];
            if (!item.ancestors_enabled || !cli_ui73::is_clickable_button(h, item.node)) continue;
            if (!cli_ui73::reaches(h, item.node, voting_candidate)) continue;
            if (cli_ui73::name_eq(h, item.node, "button")) {
                out.vote_buttons[vc++] = item.node;
            }
        }
        if (vc > 0) {
            out.voting_layer = voting_candidate;
            if (!out.sticker_open_button) {
                out.sticker_open_button = cli_ui73::find_button_in_subtree(h, tree, out.voting_layer, "sticker_button");
            }
            if (!out.leave_button) {
                out.leave_button = cli_ui73::find_button_in_subtree(h, tree, out.voting_layer, "back_button");
            }
        }
    }

    if (tree.valid && out.active && ready_candidate) {
        const Address rb = cli_ui73::find_button_in_subtree(h, tree, ready_candidate, "ready_up_button");
        if (rb) {
            out.ready_layer = ready_candidate;
            out.ready_button = rb;
        }
    }

    if (tree.valid && out.active && sticker_candidate) {
        const char* names[5] = {"sticker_0_button", "sticker_1_button", "sticker_2_button", "sticker_3_button", "sticker_4_button"};
        bool any_sticker = false;
        for (size_t k = 0; k < 5; ++k) {
            out.sticker_buttons[k] = cli_ui73::find_button_in_subtree(h, tree, sticker_candidate, names[k]);
            if (out.sticker_buttons[k]) any_sticker = true;
        }
        if (any_sticker) {
            out.sticker_tray = sticker_candidate;
        }
    }

    if (tree.valid && is_lp_result) {
        out.result_continue_button = cli_ui73::find_button_in_subtree(h, tree, scene, "nextButton");
        if (!out.sticker_open_button) {
            out.sticker_open_button = cli_ui73::find_button_in_subtree(h, tree, scene, "sticker_button");
        }
    }

    // Open Link Play drawer button on SongSelectScene (drawer toggle / multiplayer button) or MainMenuScene network
    if (tree.valid && is_song_select && !out.open_button) {
        out.open_button = cli_ui73::find_button_in_subtree(h, tree, scene, "toggle_button");
        if (!out.open_button) {
            out.open_button = cli_ui73::find_button_in_subtree(h, tree, scene, "multiplayer_button");
        }
    }
    if (tree.valid && svt == module.base + kVtMainMenuScene && !out.open_button) {
        out.open_button = cli_ui73::find_button_in_subtree(h, tree, scene, "soloButton");
    }

    // Derive stage label
    if (is_lp_result) out.stage = "result";
    else if (is_game && out.active) out.stage = "gameplay";
    else if (out.ready_layer) out.stage = "ready_up";
    else if (out.voting_layer) out.stage = "voting";
    else if (out.lobby_layer) out.stage = (out.active && out.room_code[0]) ? "lobby" : "connect";
    else if (out.active) out.stage = "lobby";
    else out.stage = "idle";

    if (h.fault) out = View{};
    return out;
}

inline const char* act(Reader& h, const View& view, const char* arg, bool* immediate_done) {
    if (immediate_done) *immediate_done = false;
    if (!strcmp(arg, "open")) {
        if (view.lobby_layer && (view.create_button || view.active)) {
            if (immediate_done) *immediate_done = true;
            return nullptr;
        }
        return view.open_button ? cli_ui73::click_button(view.open_button) : "LINKPLAY_UNAVAILABLE";
    }
    if (!strcmp(arg, "create")) {
        return view.create_button ? cli_ui73::click_button(view.create_button) : "LINKPLAY_UNAVAILABLE";
    }
    if (!strncmp(arg, "join:", 5)) {
        if (!view.room_code_field || !view.join_button) return "LINKPLAY_UNAVAILABLE";
        char code[12]{};
        const char* src = arg + 5;
        size_t i = 0;
        for (; src[i] && i < 8; ++i) {
            char c = src[i];
            if (c >= 'a' && c <= 'z') c = char(c - 'a' + 'A');
            code[i] = c;
        }
        code[i] = '\0';
        const char* err = cli_ui73::set_textfield_string(h, view.room_code_field, code);
        if (err) return err;
        return cli_ui73::click_button(view.join_button);
    }
    if (!strcmp(arg, "ready")) {
        if (view.ready_button) return cli_ui73::click_button(view.ready_button);
        if (view.skip_vote_button) return cli_ui73::click_button(view.skip_vote_button);
        return "LINKPLAY_UNAVAILABLE";
    }
    if (!strcmp(arg, "vote:skip")) {
        return view.skip_vote_button ? cli_ui73::click_button(view.skip_vote_button) : "LINKPLAY_UNAVAILABLE";
    }
    if (!strncmp(arg, "vote:", 5)) {
        const int idx = arg[5] - '0';
        if (idx < 0 || idx > 3 || !view.vote_buttons[idx]) return "LINKPLAY_UNAVAILABLE";
        return cli_ui73::click_button(view.vote_buttons[idx]);
    }
    if (!strncmp(arg, "sticker:", 8)) {
        const int idx = arg[8] - '0';
        if (idx < 0 || idx > 4) return "INVALID_ARGUMENT";
        if (view.sticker_buttons[idx]) {
            if (immediate_done) *immediate_done = true;
            return cli_ui73::click_button(view.sticker_buttons[idx]);
        }
        if (view.sticker_open_button) {
            return cli_ui73::click_button(view.sticker_open_button);
        }
        return "LINKPLAY_UNAVAILABLE";
    }
    if (!strcmp(arg, "chat_open") || !strcmp(arg, "chat_close")) {
        if (!view.active || !view.token_present) return "LINKPLAY_UNAVAILABLE";
        if (!cli_ui73::perf_chat_set_panel(!strcmp(arg, "chat_open"))) return "CHAT_SEND_FAILED";
        if (immediate_done) *immediate_done = true;
        return nullptr;
    }
    if (!strncmp(arg, "chat_send:", 10)) {
        char decoded[256]{};
        if (!akaine_cli::decode_b64url(arg + 10, strlen(arg + 10), decoded, sizeof(decoded))) {
            return "INVALID_ARGUMENT";
        }
        if (!view.active || !view.token_present) return "LINKPLAY_UNAVAILABLE";
        if (!cli_ui73::perf_chat_send(decoded)) return "CHAT_SEND_FAILED";
        if (immediate_done) *immediate_done = true;
        return nullptr;
    }
    if (!strcmp(arg, "result_continue")) {
        return view.result_continue_button ? cli_ui73::click_button(view.result_continue_button) : "LINKPLAY_UNAVAILABLE";
    }
    if (!strcmp(arg, "leave")) {
        return view.leave_button ? cli_ui73::click_button(view.leave_button) : "LINKPLAY_UNAVAILABLE";
    }
    return "INVALID_ARGUMENT";
}

inline void write_state(Json& json, const View& view) {
    char num[32];
    json.add("{\"active\":"); json.add(view.active ? "true" : "false");
    json.add(",\"stage\":"); json.string(view.stage);
    json.add(",\"conn_phase\":"); snprintf(num, sizeof(num), "%u", view.conn_phase); json.add(num);
    json.add(",\"token_present\":"); json.add(view.token_present ? "true" : "false");
    json.add(",\"room_code\":"); if (view.room_code[0]) json.string(view.room_code); else json.add("null");
    json.add(",\"lobby_open\":"); json.add(view.lobby_layer ? "true" : "false");
    json.add(",\"voting_open\":"); json.add(view.voting_layer ? "true" : "false");
    json.add(",\"ready_open\":"); json.add(view.ready_layer ? "true" : "false");
    json.add(",\"sticker_tray_open\":"); json.add(view.sticker_tray ? "true" : "false");
    json.add(",\"can_open\":"); json.add(view.open_button ? "true" : "false");
    json.add(",\"can_create\":"); json.add(view.create_button ? "true" : "false");
    json.add(",\"can_join\":"); json.add(view.join_button && view.room_code_field ? "true" : "false");
    json.add(",\"can_ready\":"); json.add((view.ready_button || view.skip_vote_button) ? "true" : "false");
    json.add(",\"can_leave\":"); json.add(view.leave_button ? "true" : "false");
    json.add(",\"can_result_continue\":"); json.add(view.result_continue_button ? "true" : "false");
    int vote_cnt = 0;
    for (int i = 0; i < 4; ++i) if (view.vote_buttons[i]) ++vote_cnt;
    json.add(",\"vote_count\":"); snprintf(num, sizeof(num), "%d", vote_cnt); json.add(num);
    json.add(",\"chat\":");
    char chat_buf[8192]{};
    if (cli_ui73::perf_chat_snapshot(chat_buf, static_cast<int>(sizeof(chat_buf)))) {
        json.add(chat_buf);
    } else {
        json.add("{\"active\":false,\"panel_open\":false,\"seq\":0,\"unread\":0,\"room_code\":\"\",\"messages\":[]}");
    }
    json.add("}");
}

} // namespace linkplay_cli73
