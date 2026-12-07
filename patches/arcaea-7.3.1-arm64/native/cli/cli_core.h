#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string.h>

namespace akaine_cli {
constexpr size_t REQUEST_LIMIT = 512;
constexpr size_t ID_CAPACITY = 4096;
struct Request {
    char id[33] = {}, session[33] = {}, command[24] = {};
    char argument[257] = {};
    uint64_t expires = 0;
    int section = 0;
};
inline bool action_name(const char* text, size_t n) {
    constexpr const char* names[] = {"start_continue", "main_music", "pack_open", "pack_hint_continue", "song_hint_continue", "partner_hint_continue", "main_hint_continue", "notification_hint_continue", "onboarding_setup", "onboarding_cancel", "onboarding_skip"};
    for (const char* name : names) if (strlen(name) == n && !memcmp(text, name, n)) return true;
    return false;
}
inline bool identifier(const char* text, size_t n) {
    if (!n || n > 64) return false;
    for (size_t i = 0; i < n; ++i) {
        const char c = text[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
    }
    return true;
}
inline bool decimal(const char* text, size_t n, unsigned maximum) {
    if (!n || n > 4 || (n > 1 && text[0] == '0')) return false;
    unsigned value = 0;
    for (size_t i = 0; i < n; ++i) {
        if (text[i] < '0' || text[i] > '9') return false;
        value = value * 10 + unsigned(text[i] - '0');
    }
    return value <= maximum;
}
inline bool action_token(const char* text, size_t n) {
    if (n < 18 || n > 64) return false;
    const size_t dot = n - 17;
    if (text[dot] != '.' || !action_name(text, dot)) return false;
    for (size_t i = 0; i < dot; ++i) if (!((text[i] >= 'a' && text[i] <= 'z') || text[i] == '_')) return false;
    for (size_t i = dot + 1; i < n; ++i)
        if (!((text[i] >= '0' && text[i] <= '9') || (text[i] >= 'a' && text[i] <= 'f'))) return false;
    return true;
}
inline bool hex_id(const char* value, size_t n) {
    if (n != 32) return false;
    for (size_t i = 0; i < n; ++i)
        if (!((value[i] >= '0' && value[i] <= '9') || (value[i] >= 'a' && value[i] <= 'f'))) return false;
    return true;
}
inline bool filter_argument(const char* text, size_t n) {
    if ((n == 6 && !memcmp(text, "status", 6)) || (n == 4 && !memcmp(text, "open", 4))
        || (n == 5 && (!memcmp(text, "close", 5) || !memcmp(text, "reset", 5)))) return true;
    if (n <= 6 || n > 177 || memcmp(text, "query:", 6) || (n - 6) % 4 == 1) return false;
    for (size_t i = 6; i < n; ++i) {
        const char c = text[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
    }
    return true;
}
inline bool b64url_token(const char* text, size_t n, size_t max_len) {
    if (n < 2 || n > max_len || n % 4 == 1) return false;
    for (size_t i = 0; i < n; ++i) {
        const char c = text[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
    }
    return true;
}
inline bool decode_b64url(const char* text, size_t n, char* out, size_t cap, size_t* out_len = nullptr) {
    if (!text || !out || cap < 2 || !b64url_token(text, n, 240)) return false;
    size_t w = 0;
    unsigned buf = 0;
    int bits = 0;
    for (size_t i = 0; i < n; ++i) {
        const char c = text[i];
        unsigned v = 0;
        if (c >= 'A' && c <= 'Z') v = unsigned(c - 'A');
        else if (c >= 'a' && c <= 'z') v = unsigned(c - 'a' + 26);
        else if (c >= '0' && c <= '9') v = unsigned(c - '0' + 52);
        else if (c == '-') v = 62;
        else if (c == '_') v = 63;
        else return false;
        buf = (buf << 6) | v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            if (w + 1 >= cap) return false;
            const unsigned char b = static_cast<unsigned char>((buf >> bits) & 0xffu);
            if (b < 0x20u || b == 0x7fu) return false;
            out[w++] = static_cast<char>(b);
        }
    }
    out[w] = '\0';
    if (out_len) *out_len = w;
    return w > 0;
}
inline bool room_code_token(const char* text, size_t n) {
    if (n < 4 || n > 8) return false;
    for (size_t i = 0; i < n; ++i) {
        const char c = text[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'))) return false;
    }
    return true;
}
inline bool settings_argument(const char* text, size_t n) {
    if (n == 5 && !memcmp(text, "fps:", 4)) return text[4] == '0' || text[4] == '1';
    if ((n == 6 && !memcmp(text, "status", 6)) || (n == 4 && !memcmp(text, "open", 4))
        || (n == 5 && !memcmp(text, "close", 5))) return true;
    if (n > 6 && !memcmp(text, "speed:", 6)) {
        if (!decimal(text + 6, n - 6, 65)) return false;
        return n == 8; // Native note speed uses integer tenths, 10..65.
    }
    if (n > 7 && !memcmp(text, "offset:", 7)) {
        const bool negative = text[7] == '-';
        const size_t start = negative ? 8 : 7;
        return decimal(text + start, n - start, 2000)
            && (!negative || (n > start && text[start] != '0'));
    }
    if (n == 13 && !memcmp(text, "april_fools:", 12)) return text[12] == '0' || text[12] == '1';
    if (n == 17 && !memcmp(text, "pure_late_early:", 16)) return text[16] == '0' || text[16] == '1';
    if (n == 16 && !memcmp(text, "show_potential:", 15)) return text[15] == '0' || text[15] == '1';
    if (n == 15 && !memcmp(text, "skill_display:", 14)) return text[14] == '0' || text[14] == '1';
    if (n == 12 && !memcmp(text, "pause_type:", 11)) return text[11] >= '0' && text[11] <= '3';
    if (n > 12 && !memcmp(text, "note_volume:", 12)) {
        if (!decimal(text + 12, n - 12, 200)) return false;
        unsigned v = 0;
        for (size_t i = 12; i < n; ++i) v = v * 10 + unsigned(text[i] - '0');
        return (v % 10) == 0;
    }
    if (n == 14 && !memcmp(text, "audio_preset:", 13)) return text[13] == '0' || text[13] == '1';
    if (n == 12 && !memcmp(text, "colorblind:", 11)) return text[11] == '0' || text[11] == '1';
    if (n == 17 && !memcmp(text, "fr_pm_indicator:", 16)) return text[16] >= '0' && text[16] <= '2';
    if (n == 16 && !memcmp(text, "late_early_pos:", 15)) return text[15] >= '0' && text[15] <= '2';
    if (n == 9 && !memcmp(text, "low_res:", 8)) return text[8] == '0' || text[8] == '1';
    if (n == 14 && !memcmp(text, "show_touches:", 13)) return text[13] >= '0' && text[13] <= '2';
    return false;
}
inline bool linkplay_argument(const char* text, size_t n) {
    if ((n == 6 && !memcmp(text, "status", 6)) || (n == 4 && !memcmp(text, "open", 4))
        || (n == 6 && !memcmp(text, "create", 6)) || (n == 5 && !memcmp(text, "ready", 5))
        || (n == 5 && !memcmp(text, "leave", 5)) || (n == 12 && !memcmp(text, "chat_history", 12))
        || (n == 9 && !memcmp(text, "chat_open", 9)) || (n == 10 && !memcmp(text, "chat_close", 10))
        || (n == 15 && !memcmp(text, "result_continue", 15))
        || (n == 9 && !memcmp(text, "vote:skip", 9))) return true;
    if (n > 5 && !memcmp(text, "join:", 5)) return room_code_token(text + 5, n - 5);
    if (n > 7 && !memcmp(text, "select:", 7)) return identifier(text + 7, n - 7);
    if (n > 10 && !memcmp(text, "recommend:", 10)) return identifier(text + 10, n - 10);
    if (n == 6 && !memcmp(text, "vote:", 5)) return text[5] >= '0' && text[5] <= '3';
    if (n == 9 && !memcmp(text, "sticker:", 8)) return text[8] >= '0' && text[8] <= '4';
    if (n > 10 && !memcmp(text, "chat_send:", 10)) return b64url_token(text + 10, n - 10, 240);
    return false;
}
inline bool song_extra_argument(const char* text, size_t n) {
    if (n == 10 && !memcmp(text, "favorite:", 9)) return text[9] == '0' || text[9] == '1';
    if (n == 6 && !memcmp(text, "random", 6)) return true;
    if (n == 18 && !memcmp(text, "leaderboard:status", 18)) return true;
    if (n == 18 && !memcmp(text, "leaderboard:global", 18)) return true;
    if (n == 19 && !memcmp(text, "leaderboard:friends", 19)) return true;
    if (n == 14 && !memcmp(text, "leaderboard:me", 14)) return true;
    return false;
}
inline bool friends_argument(const char* text, size_t n) {
    if ((n == 6 && !memcmp(text, "status", 6)) || (n == 4 && !memcmp(text, "open", 4))
        || (n == 5 && !memcmp(text, "close", 5))) return true;
    if (n > 4 && !memcmp(text, "add:", 4)) return identifier(text + 4, n - 4) && (n - 4) <= 16;
    if (n > 7 && !memcmp(text, "delete:", 7)) return decimal(text + 7, n - 7, 99);
    return false;
}
inline bool parse(const char* bytes, size_t n, Request* output) {
    if (!output || n == 0 || n > REQUEST_LIMIT || bytes[n - 1] != '\n') return false;
    size_t at = 0, start[6] = {}, length[6] = {};
    for (size_t i = 0; i < 6; ++i) {
        start[i] = at;
        while (at < n - 1 && bytes[at] != ' ') {
            if (bytes[at] < 33 || bytes[at] > 126) return false;
            ++at;
        }
        length[i] = at - start[i];
        if (!length[i] || (i < 5 && (at >= n - 1 || bytes[at++] != ' '))) return false;
    }
    if (at != n - 1 || length[0] != 6 || memcmp(bytes, "AKCLI1", 6)
        || !hex_id(bytes + start[1], length[1]) || !hex_id(bytes + start[2], length[2])
        || length[3] > 20) return false;
    Request result;
    memcpy(result.id, bytes + start[1], 32);
    memcpy(result.session, bytes + start[2], 32);
    for (size_t i = 0; i < length[3]; ++i) {
        const char ch = bytes[start[3] + i];
        if (ch < '0' || ch > '9' || result.expires > (UINT64_MAX - unsigned(ch - '0')) / 10) return false;
        result.expires = result.expires * 10 + unsigned(ch - '0');
    }
    if (length[4] == 6 && !memcmp(bytes + start[4], "status", 6)
        && length[5] == 4 && !memcmp(bytes + start[5], "none", 4)) memcpy(result.command, "status", 7);
    else if (length[4] == 8 && !memcmp(bytes + start[4], "category", 8)
        && length[5] == 1 && (bytes[start[5]] == '2' || bytes[start[5]] == '3'
            || bytes[start[5]] == '5' || bytes[start[5]] == '6'
            || bytes[start[5]] == '7' || bytes[start[5]] == '8')) {
        memcpy(result.command, "category", 9);
        result.section = bytes[start[5]] - '0';
    } else if (length[4] == 2 && !memcmp(bytes + start[4], "ui", 2)
        && ((length[5] == 4 && !memcmp(bytes + start[5], "list", 4)) || action_token(bytes + start[5], length[5]))) {
        memcpy(result.command, "ui", 3);
        memcpy(result.argument, bytes + start[5], length[5]);
    } else {
        const char* command = bytes + start[4];
        const char* argument = bytes + start[5];
        const size_t cn = length[4], an = length[5];
        const bool song = cn == 11 && !memcmp(command, "song_select", 11) && identifier(argument, an);
        const bool pack = cn == 11 && !memcmp(command, "pack_select", 11) && identifier(argument, an);
        const bool pack_close = cn == 10 && !memcmp(command, "pack_close", 10) && an == 4 && !memcmp(argument, "none", 4);
        const bool difficulty = cn == 10 && !memcmp(command, "difficulty", 10) && decimal(argument, an, 4);
        const bool sort = cn == 4 && !memcmp(command, "sort", 4) && decimal(argument, an, 5);
        const bool group = cn == 5 && !memcmp(command, "group", 5) && decimal(argument, an, 5);
        const bool reverse = cn == 7 && !memcmp(command, "reverse", 7) && decimal(argument, an, 1);
        const bool replay = cn == 6 && !memcmp(command, "replay", 6) && decimal(argument, an, 1);
        const bool play = cn == 4 && !memcmp(command, "play", 4) && identifier(argument, an);
        const bool play_download = cn == 13 && !memcmp(command, "play_download", 13) && identifier(argument, an);
        const bool play_guide = cn == 10 && !memcmp(command, "play_guide", 10) && identifier(argument, an);
        const bool play_set_speed = cn == 14 && !memcmp(command, "play_set_speed", 14) && identifier(argument, an);
        const bool character = cn == 9 && !memcmp(command, "character", 9) &&
            ((an == 4 && (!memcmp(argument, "list", 4) || !memcmp(argument, "open", 4))) ||
             (an == 6 && !memcmp(argument, "status", 6)) || (an == 5 && !memcmp(argument, "close", 5)) || decimal(argument, an, 9999));
        const bool account = cn == 7 && !memcmp(command, "account", 7) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 4 && !memcmp(argument, "open", 4)) ||
             (an == 10 && !memcmp(argument, "login_open", 10)) || (an == 12 && !memcmp(argument, "terms_accept", 12))
             || (an == 4 && !memcmp(argument, "fill", 4)) || (an == 6 && !memcmp(argument, "submit", 6))
                || (an == 15 && !memcmp(argument, "management_open", 15)) || (an == 6 && !memcmp(argument, "logout", 6)));
        const bool sync = cn == 4 && !memcmp(command, "sync", 4) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 8 && !memcmp(argument, "download", 8))
             || (an == 6 && !memcmp(argument, "upload", 6))
             || (an == 13 && !memcmp(argument, "resolve:local", 13))
             || (an == 14 && !memcmp(argument, "resolve:server", 14)));
        const bool linkplay = cn == 8 && !memcmp(command, "linkplay", 8) && linkplay_argument(argument, an);
        const bool dialog = cn == 6 && !memcmp(command, "dialog", 6) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 7 && !memcmp(argument, "dismiss", 7))
             || (an == 7 && !memcmp(argument, "confirm", 7)) || (an == 6 && !memcmp(argument, "cancel", 6)));
        const bool song_extra = cn == 10 && !memcmp(command, "song_extra", 10) && song_extra_argument(argument, an);
        const bool profile = cn == 7 && !memcmp(command, "profile", 7) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 4 && !memcmp(argument, "open", 4))
             || (an == 5 && !memcmp(argument, "close", 5)));
        const bool friends = cn == 7 && !memcmp(command, "friends", 7) && friends_argument(argument, an);
        const bool present = cn == 7 && !memcmp(command, "present", 7) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 4 && !memcmp(argument, "open", 4))
             || (an == 5 && !memcmp(argument, "claim", 5)) || (an == 5 && !memcmp(argument, "close", 5)));
        const bool filter = cn == 6 && !memcmp(command, "filter", 6) && filter_argument(argument, an);
        const bool navigation = cn == 10 && !memcmp(command, "navigation", 10) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 4 && !memcmp(argument, "back", 4))
             || (an == 8 && !memcmp(argument, "continue", 8)) || (an == 5 && !memcmp(argument, "retry", 5)));
        const bool gameplay = cn == 8 && !memcmp(command, "gameplay", 8) &&
            ((an == 6 && (!memcmp(argument, "status", 6) || !memcmp(argument, "resume", 6)))
             || (an == 5 && (!memcmp(argument, "pause", 5) || !memcmp(argument, "retry", 5)))
             || (an == 4 && !memcmp(argument, "quit", 4)));
        const bool skill = cn == 5 && !memcmp(command, "skill", 5) && an == 6
            && (!memcmp(argument, "status", 6) || (!memcmp(argument, "seal:", 5) && (argument[5] == '0' || argument[5] == '1')));
        const bool bundle = cn == 6 && !memcmp(command, "bundle", 6) &&
            ((an == 6 && !memcmp(argument, "status", 6)) || (an == 7 && !memcmp(argument, "confirm", 7))
             || (an == 13 && !memcmp(argument, "dismiss-error", 13)));
        const bool settings = cn == 8 && !memcmp(command, "settings", 8) && settings_argument(argument, an);
        const bool customize = cn == 9 && !memcmp(command, "customize", 9) &&
            ((an == 4 && (!memcmp(argument, "list", 4) || !memcmp(argument, "open", 4))) ||
             (an == 5 && !memcmp(argument, "close", 5)) || (an == 6 && !memcmp(argument, "status", 6)) ||
             (an == 9 && !memcmp(argument, "tab:title", 9)) || (an == 7 && !memcmp(argument, "tab:bgm", 7)) ||
             (an == 11 && !memcmp(argument, "tab:scenery", 11)) || (an == 16 && !memcmp(argument, "confirm-download", 16)) ||
             (an > 7 && !memcmp(argument, "select:", 7) && identifier(argument + 7, an - 7)));
        if (!(customize || song || pack || pack_close || difficulty || sort || group || reverse || replay || play || play_download || play_guide || play_set_speed || character || account || sync || filter || navigation || gameplay || skill || settings || bundle || linkplay || dialog || song_extra || profile || friends || present)) return false;
        if (cn >= sizeof(result.command) || an >= sizeof(result.argument)) return false;
        memcpy(result.command, command, cn); memcpy(result.argument, argument, an);
    }
    *output = result;
    return true;
}
inline const char* request_guard(const Request& request, const char* session, uint64_t now) {
    if (strcmp(request.session, session)) return "WRONG_SESSION";
    if (!now || request.expires <= now) return "EXPIRED";
    if (request.expires - now > 30000) return "INVALID_EXPIRY";
    return nullptr;
}
struct Ledger {
    char ids[ID_CAPACITY][33] = {};
    size_t count = 0;
    const char* remember(const char* id) {
        for (size_t i = 0; i < count; ++i) if (!strcmp(ids[i], id)) return "DUPLICATE";
        if (count == ID_CAPACITY) return "SESSION_LIMIT";
        memcpy(ids[count++], id, 33);
        return nullptr;
    }
};
inline bool section_ordinal(int section, int ordinal) {
    return (section == 2 && ordinal == 0) || (section == 3 && ordinal == 1)
        || (section == 5 && ordinal == 2) || (section == 6 && ordinal == 3)
        || (section == 7 && ordinal == 4) || (section == 8 && ordinal == 5);
}
inline const char* ordinal_category_name(int ordinal) {
    constexpr const char* names[6] = {"free", "mainstory", "sidestory", "collab", "variety", "mod"};
    return (ordinal >= 0 && ordinal <= 5) ? names[ordinal] : nullptr;
}
inline int ordinal_category_section(int ordinal) {
    constexpr int sections[6] = {2, 3, 5, 6, 7, 8};
    return (ordinal >= 0 && ordinal <= 5) ? sections[ordinal] : -1;
}
inline bool six_stops(const float* values, size_t count) {
    constexpr float expected[] = {-2395, -1905, -1415, -925, -435, 55};
    if (count != 6) return false;
    for (size_t i = 0; i < 6; ++i) if (values[i] != expected[i]) return false;
    return true;
}
// Fixed output buffer; fail closed on overflow. All non-ASCII bytes are escaped.
struct Json {
    char data[32768] = {};
    size_t used = 0;
    bool good = true;
    void unicode(unsigned code) {
        char escape[7] = {'\\', 'u', "0123456789abcdef"[(code >> 12) & 15],
            "0123456789abcdef"[(code >> 8) & 15], "0123456789abcdef"[(code >> 4) & 15],
            "0123456789abcdef"[code & 15], 0};
        add(escape);
    }
    void add(const char* text) {
        size_t n = strlen(text);
        if (!good || n >= sizeof(data) - used) { good = false; return; }
        memcpy(data + used, text, n + 1); used += n;
    }
    void string(const char* text) {
        add("\"");
        for (size_t i = 0; text[i]; ++i) {
            unsigned char ch = static_cast<unsigned char>(text[i]);
            if (ch >= 0xc2 && ch <= 0xf4) {
                const size_t tails = ch < 0xe0 ? 1 : ch < 0xf0 ? 2 : 3;
                unsigned code = ch & (tails == 1 ? 0x1f : tails == 2 ? 0xf : 7);
                bool valid = true;
                for (size_t j = 1; j <= tails; ++j) {
                    const unsigned char next = static_cast<unsigned char>(text[i + j]);
                    if ((next & 0xc0) != 0x80) { valid = false; break; }
                    code = (code << 6) | (next & 0x3f);
                }
                if (valid && code >= (tails == 1 ? 0x80u : tails == 2 ? 0x800u : 0x10000u)
                    && code <= 0x10ffff && (code < 0xd800 || code > 0xdfff)) {
                    if (code <= 0xffff) unicode(code);
                    else { code -= 0x10000; unicode(0xd800 + (code >> 10)); unicode(0xdc00 + (code & 0x3ff)); }
                    i += tails;
                    continue;
                }
            }
            char one[2] = {char(ch), 0};
            char escape[7] = {'\\', 'u', '0', '0', "0123456789abcdef"[ch >> 4], "0123456789abcdef"[ch & 15], 0};
            if (ch == '"') add("\\\"");
            else if (ch == '\\') add("\\\\");
            else if (ch < 32 || ch > 126) add(escape);
            else add(one);
        }
        add("\"");
    }
};
}
