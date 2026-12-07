#pragma once

// SongSelectScene extras: Favorite toggle (SongManager), Random song, and Leaderboard tabs (SelectedSongLayer).
namespace song_extras_cli73 {

constexpr Address kGlobalContextSlot = 0x1c33348;
constexpr Address kVtSongSelectScene = 0x1b73dd0;
constexpr Address kVtRandomClosure = 0x1b7abe8;
constexpr Address kFnAddFavorite = 0x1452e0c;
constexpr Address kFnRemoveFavorite = 0x1849434;
constexpr Address kFnRandomInvoke = 0x10a5d5c;
constexpr Address kFnFetchLeaderboard = 0x10bb6d0;

struct View {
    bool available = false;
    Address scene = 0;
    Address song_mgr = 0;
    Address sel_layer = 0;
    Address sel_state = 0;
    Address selected_song = 0;
    unsigned selected_diff = 0;
    unsigned list_count = 0;
    char song_id[65] = {};
    bool can_favorite = false;
    int favorite_state = -1; // -1 unknown, 0 off, 1 on
    Address random_button = 0;
    Address random_button_raw = 0;
    Address random_closure = 0;
    bool can_leaderboard = false;
    const char* leaderboard_tab = nullptr; // "global" | "friends" | "me" | "none"
};

inline const char* score_type_name(uint32_t sc_type) {
    switch (sc_type) {
        case 0u: return "global";
        case 1u: return "me";
        case 2u: return "friends";
        case 3u: return "none";
        default: return nullptr;
    }
}

inline int parse_score_type(const char* name) {
    if (!name) return -1;
    if (!strcmp(name, "global")) return 0;
    if (!strcmp(name, "me")) return 1;
    if (!strcmp(name, "friends")) return 2;
    return -1;
}

inline View inspect(Reader& h, Address scene, const UiTree& tree, const CliSongState& sel) {
    (void)tree;
    View out;
    out.scene = scene;
    if (!scene || !sel.valid || sel.pack_open || sel.filter_open) return out;
    if (!h.readable(scene, sizeof(Address)) || h.get<Address>(scene) != module.base + kVtSongSelectScene) return out;

    out.available = true;
    out.sel_layer = sel.layer;
    out.sel_state = sel.state;
    out.selected_song = sel.selected;
    out.selected_diff = sel.selected_difficulty;
    out.list_count = (sel.pairs_end >= sel.pairs_begin)
        ? static_cast<unsigned>((sel.pairs_end - sel.pairs_begin) / 16) : 0u;
    snprintf(out.song_id, sizeof(out.song_id), "%s", sel.song);

    // 1. Favorite state: read-only walk of std::set<std::string> at SongManager + 0x90 (root at +0x98, value at node + 0x20).
    if (out.song_id[0] && h.readable(module.base + kGlobalContextSlot, sizeof(Address))) {
        const Address ctx_slot = h.get<Address>(module.base + kGlobalContextSlot);
        const Address ctx = (ctx_slot && h.readable(ctx_slot, sizeof(Address))) ? h.get<Address>(ctx_slot) : 0;
        const Address song_mgr = (ctx && h.readable(ctx + 0x20, sizeof(Address))) ? h.get<Address>(ctx + 0x20) : 0;
        if (song_mgr && h.readable(song_mgr, 0xa8)) {
            out.song_mgr = song_mgr;
            Address cur = h.get<Address>(song_mgr + 0x98);
            bool found = false;
            Address seen[32]{};
            for (size_t step = 0; step < 32 && cur && !h.fault; ++step) {
                for (size_t k = 0; k < step; ++k) {
                    if (seen[k] == cur) {
                        cur = 0;
                        break;
                    }
                }
                if (!cur || !h.readable(cur, 0x38)) break;
                seen[step] = cur;
                char key[96]{};
                if (!cli_ui73::read_libcxx(h, cur + 0x20, key, sizeof(key))) break;
                const int cmp = strcmp(out.song_id, key);
                if (cmp == 0) {
                    found = true;
                    break;
                }
                cur = h.get<Address>(cur + (cmp < 0 ? 0x00 : 0x08));
            }
            if (!h.fault) {
                out.can_favorite = true;
                out.favorite_state = found ? 1 : 0;
            }
        }
    }

    // 2. Random song button at [SongSelectScene + 0x3e8] and its addClickEventListener closure at [btn + 0x400] (vtable 0x1b7abe8 -> 0x10a5d5c).
    if (h.readable(scene, 0x3f0)) {
        const Address btn = h.get<Address>(scene + 0x3e8);
        out.random_button_raw = btn;
        if (cli_ui73::is_clickable_button(h, btn)) {
            out.random_button = btn;
        }
        if (btn && h.readable(btn, 0x408) && h.get<Address>(btn) == module.base + cli_ui73::kVtButton) {
            const Address closure = h.get<Address>(btn + 0x400);
            if (closure && h.readable(closure, 0x10)
                && h.get<Address>(closure) == module.base + kVtRandomClosure
                && h.get<Address>(closure + 8) == scene) {
                out.random_closure = closure;
            }
        }
    }

    // 3. Leaderboard ScoreFetchType enum at [SelectedSongLayer + 0x3f4].
    if (sel.layer && h.readable(sel.layer, 0x3f8)) {
        const uint32_t sc_type = h.get<uint32_t>(sel.layer + 0x3f4);
        const char* tab = score_type_name(sc_type);
        if (tab && sel.selected != 0) {
            out.can_leaderboard = true;
            out.leaderboard_tab = tab;
        }
    }

    if (h.fault) out = View{};
    return out;
}

inline const char* act(const View& view, const char* arg, bool* immediate_done) {
    if (immediate_done) *immediate_done = false;
    if (!view.available) return "WRONG_SCENE";

    if (!strncmp(arg, "favorite:", 9)) {
        const int want = arg[9] - '0';
        if ((want != 0 && want != 1) || !view.can_favorite || !view.song_mgr || !view.song_id[0]) {
            return "ACTION_UNAVAILABLE";
        }
        if (view.favorite_state == want) {
            if (immediate_done) *immediate_done = true;
            return nullptr;
        }
        if (!cli_dispatch_allowed()) return "EXPIRED";
        cli_ui73::LibcxxStr str{};
        OfficialHost host;
        host.call<Address>(cli_ui73::kPltStringAssignCstr, Address(&str), Address(view.song_id));
        if (!host.fault) {
            host.call<void>(want ? kFnAddFavorite : kFnRemoveFavorite, view.song_mgr, Address(&str));
        }
        if ((str.tag & 1u) != 0u && str.ptr != nullptr) {
            host.call<void>(cli_ui73::kPltOperatorDelete, Address(str.ptr));
        }
        return host.fault ? "NATIVE_GUARD" : nullptr;
    }

    if (!strcmp(arg, "random")) {
        if (!view.random_button && !view.random_closure) return "ACTION_UNAVAILABLE";
        if (view.list_count <= 1u) {
            if (immediate_done) *immediate_done = true;
            return nullptr;
        }
        if (view.random_button) {
            const char* err = cli_ui73::click_button(view.random_button);
            if (err) return err;
            if (!view.sel_state || *reinterpret_cast<const Address*>(view.sel_state + 0x30) != view.selected_song) {
                return nullptr;
            }
        }
        if (view.random_closure) {
            if (!cli_dispatch_allowed()) return "EXPIRED";
            Address ref_arg = view.random_button_raw;
            OfficialHost host;
            for (int tries = 0; tries < 4; ++tries) {
                host.call<void>(kFnRandomInvoke, view.random_closure, Address(&ref_arg));
                if (host.fault) return "NATIVE_GUARD";
                if (!view.sel_state || *reinterpret_cast<const Address*>(view.sel_state + 0x30) != view.selected_song) {
                    return nullptr;
                }
            }
            return nullptr;
        }
        return "ACTION_UNAVAILABLE";
    }

    if (!strcmp(arg, "leaderboard:status")) {
        if (immediate_done) *immediate_done = true;
        return nullptr;
    }

    if (!strncmp(arg, "leaderboard:", 12)) {
        const char* target = arg + 12;
        const int want = parse_score_type(target);
        if (want < 0) return "INVALID_ARGUMENT";
        if (!view.can_leaderboard || !view.sel_layer || !view.selected_song) return "ACTION_UNAVAILABLE";
        if (view.leaderboard_tab && !strcmp(view.leaderboard_tab, target)) {
            if (immediate_done) *immediate_done = true;
            return nullptr;
        }
        if (!cli_dispatch_allowed()) return "EXPIRED";
        *reinterpret_cast<uint32_t*>(view.sel_layer + 0x3f4) = static_cast<uint32_t>(want);
        struct LeaderboardFetchCtx {
            Address layer;
            Address song;
            uint32_t diff;
            uint32_t pad;
        };
        LeaderboardFetchCtx ctx{view.sel_layer, view.selected_song, view.selected_diff, 0u};
        OfficialHost host;
        host.call<void>(kFnFetchLeaderboard, Address(&ctx), static_cast<uint32_t>(want), static_cast<uint32_t>(view.selected_diff));
        return host.fault ? "NATIVE_GUARD" : nullptr;
    }

    return "INVALID_ARGUMENT";
}

inline void write_state(Json& json, const View& view) {
    json.add("{\"available\":"); json.add(view.available ? "true" : "false");
    json.add(",\"can_favorite\":"); json.add(view.can_favorite ? "true" : "false");
    json.add(",\"favorite\":");
    if (view.favorite_state < 0) json.add("null");
    else json.add(view.favorite_state ? "true" : "false");
    json.add(",\"can_random\":"); json.add((view.random_button || view.random_closure) ? "true" : "false");
    json.add(",\"can_leaderboard\":"); json.add(view.can_leaderboard ? "true" : "false");
    json.add(",\"leaderboard_tab\":");
    if (view.leaderboard_tab) json.string(view.leaderboard_tab);
    else json.add("null");
    json.add("}");
}

} // namespace song_extras_cli73
