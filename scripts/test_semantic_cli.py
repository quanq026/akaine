import base64
import hashlib
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from akaine_cli import bridge, catalogue, contracts, protocol


class _FakeAdb:
    def __init__(self, executable, serial, *, target):
        self.executable = executable
        self.serial = serial
        self.target = target


class _RecordingClient:
    calls = []

    def __init__(self, adb, timeout):
        self.adb = adb
        self.timeout = timeout

    def execute(self, command, argument, output, options, credentials, **kwargs):
        _RecordingClient.calls.append(
            {
                "package": self.adb.target.package,
                "environment": self.adb.target.environment,
                "command": command,
                "argument": argument,
                "options": options,
            }
        )
        return {"ok": True, "command": command, "package": self.adb.target.package}


class SemanticCliTests(unittest.TestCase):
    def setUp(self):
        _RecordingClient.calls.clear()

    def test_production_accepts_custom_package_and_rejects_invalid_package(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = bridge.main(
                ["--serial", "emulator-5554", "--package", "com.example.akaine", "status"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(code, 0)
        self.assertEqual(_RecordingClient.calls[-1]["package"], "com.example.akaine")
        self.assertEqual(_RecordingClient.calls[-1]["environment"], "production")

        bad_stdout = io.StringIO()
        with redirect_stdout(bad_stdout):
            bad_code = bridge.main(
                ["--serial", "emulator-5554", "--package", "bad;rm -rf /", "status"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(bad_code, 1)
        payload = json.loads(bad_stdout.getvalue())
        self.assertEqual(payload["error"]["code"], "ARGUMENT_ERROR")

    def test_customize_works_on_production_731_and_custom_package(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = bridge.main(
                ["--serial", "emulator-5554", "--package", "com.example.akaine", "customize", "status"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(code, 0)
        self.assertEqual(_RecordingClient.calls[-1]["command"], "customize")
        self.assertEqual(_RecordingClient.calls[-1]["argument"], "status")

    def test_production_731_protocol_supports_chart_download_and_tutorial_quit(self):
        custom_target = contracts.Target("com.example.akaine", "production")
        download_state = {
            "screen": "song_select",
            "gameplay": False,
            "song_selection": {"song_id": "sayonarahatsukoi", "selected_difficulty": 2, "difficulty": 2},
            "ui": {"modal_present": False},
            "chart_download": {
                "song_id": "sayonarahatsukoi",
                "difficulty": 2,
                "can_confirm": False,
                "prompt_dismissed": True,
            },
        }
        protocol.validate_domain_response(
            download_state, "play_download", "sayonarahatsukoi", "7.3.1", target=custom_target
        )

        quit_state = {
            "screen": "main_menu",
            "navigation": {
                "available": True,
                "scene": "gameplay",
                "paused": False,
                "can_back": False,
                "can_continue": False,
                "can_pause": False,
                "can_resume": False,
                "can_retry": False,
                "can_quit": False,
            },
        }
        protocol.validate_domain_response(quit_state, "gameplay", "quit", "7.3.1", target=custom_target)

    def test_parser_error_never_echoes_secret_argv(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = bridge.main(
                ["--serial", "emulator-5554", "--unknown-secret-flag=super_secret_token_123"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(code, 1)
        self.assertNotIn("super_secret_token_123", stdout.getvalue())

    def test_catalogue_hash_verification_and_query_for_custom_package(self):
        self.assertEqual(catalogue.bundle_version_pattern("com.example.akaine"), r"7\.3\.1\.[1-9][0-9]{0,8}")
        raw_songs = json.dumps(
            {
                "songs": [
                    {
                        "id": "demo_song",
                        "title_localized": {"en": "Demo Song"},
                        "artist": "Composer",
                        "set": "xd_fan_album",
                        "bpm": "180",
                        "side": 0,
                        "difficulties": [{"ratingClass": 2, "rating": 9, "ratingPlus": True}],
                    }
                ]
            }
        ).encode("utf-8")
        expected = base64.b64encode(hashlib.sha256(raw_songs).digest()).decode("ascii")
        digest_hex, parsed = catalogue.verify_catalogue_file(raw_songs, expected)
        self.assertEqual(len(digest_hex), 64)
        cat = catalogue.validated_catalogue(
            "7.3.1.10",
            {"songs/songlist": digest_hex},
            {
                "songs": parsed,
                "packs": {"packs": [{"id": "xd_fan_album", "name_localized": {"en": "Fan Charts"}, "section": "variety"}]},
            },
        )
        res = catalogue.query(cat, "songs", {"pack": "xd_fan_album", "level": "9+"})
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["results"][0]["id"], "demo_song")

    def test_all_six_categories_dispatch(self):
        for name, expected_sec in contracts.CATEGORY_SECTIONS.items():
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = bridge.main(
                    ["--serial", "emulator-5554", "category", "select", name],
                    target=contracts.PRODUCTION,
                    adb_factory=_FakeAdb,
                    client_factory=_RecordingClient,
                )
            self.assertEqual(code, 0, msg=name)
            self.assertEqual(_RecordingClient.calls[-1]["command"], "category")
            self.assertEqual(_RecordingClient.calls[-1]["argument"], expected_sec)

    def test_april_fools_settings_and_play_validation(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = bridge.main(
                ["--serial", "emulator-5554", "settings", "april-fools", "on"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(code, 0)
        self.assertEqual(_RecordingClient.calls[-1]["command"], "settings")
        self.assertEqual(_RecordingClient.calls[-1]["argument"], "april_fools:1")
        protocol.validate_domain_response(
            {
                "april_fools": True,
                "settings": {"available": True, "panel_open": False},
                "settings_control": {
                    "available": False, "open": False, "can_open": True,
                    "can_close": False, "can_set_note_speed": False, "can_set_offset": False,
                },
            },
            "settings", "april_fools:1", "7.3.1", target=contracts.PRODUCTION,
        )
        # Play accepts April Fools target ID when april_fools is True, rejects when False.
        self.assertEqual(contracts.APRIL_FOOLS_TARGETS["livefastdieyoung"], "lfdyrmx")
        self.assertNotIn("lovelessdress", contracts.APRIL_FOOLS_TARGETS)
        protocol.validate_domain_response(
            {"screen": "gameplay", "gameplay": True, "april_fools": True, "song_id": "ifirmx", "difficulty": 2},
            "play", "ifi", "7.3.1", target=contracts.PRODUCTION,
        )
        protocol.validate_domain_response(
            {"screen": "gameplay", "gameplay": True, "april_fools": True, "song_id": "lfdyrmx", "difficulty": 2},
            "play", "livefastdieyoung", "7.3.1", target=contracts.PRODUCTION,
        )
        with self.assertRaises(contracts.CliError):
            protocol.validate_domain_response(
                {"screen": "gameplay", "gameplay": True, "april_fools": False, "song_id": "ifirmx", "difficulty": 2},
                "play", "ifi", "7.3.1", target=contracts.PRODUCTION,
            )

    def test_linkplay_and_vietnamese_utf8_chat(self):
        msg = "Chào cả phòng! Chúc chơi vui nhé"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = bridge.main(
                ["--serial", "emulator-5554", "linkplay", "chat-send", msg],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(code, 0)
        arg = _RecordingClient.calls[-1]["argument"]
        self.assertTrue(arg.startswith("chat_send:"))
        self.assertTrue(contracts.domain_argument("linkplay", arg))
        self.assertFalse(contracts.mutation("linkplay", "chat_history"))
        self.assertTrue(contracts.mutation("linkplay", arg))

        # >80 chars rejected before dispatch
        bad_out = io.StringIO()
        with redirect_stdout(bad_out):
            bad_code = bridge.main(
                ["--serial", "emulator-5554", "linkplay", "chat-send", "a" * 81],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(bad_code, 1)
        self.assertEqual(json.loads(bad_out.getvalue())["error"]["code"], "ARGUMENT_ERROR")

        for sub, expected_arg in (
            (["status"], "status"),
            (["open"], "open"),
            (["create"], "create"),
            (["join", "ab12cd"], "join:AB12CD"),
            (["ready"], "ready"),
            (["select", "sayonarahatsukoi"], "select:sayonarahatsukoi"),
            (["recommend", "ifi"], "recommend:ifi"),
            (["vote", "2"], "vote:2"),
            (["vote", "skip"], "vote:skip"),
            (["sticker", "4"], "sticker:4"),
            (["chat-history"], "chat_history"),
            (["result-continue"], "result_continue"),
            (["leave"], "leave"),
        ):
            out = io.StringIO()
            with redirect_stdout(out):
                rc = bridge.main(
                    ["--serial", "emulator-5554", "linkplay", *sub],
                    target=contracts.PRODUCTION,
                    adb_factory=_FakeAdb,
                    client_factory=_RecordingClient,
                )
            self.assertEqual(rc, 0, msg=sub)
            self.assertEqual(_RecordingClient.calls[-1]["command"], "linkplay")
            self.assertEqual(_RecordingClient.calls[-1]["argument"], expected_arg)
            self.assertTrue(contracts.domain_argument("linkplay", expected_arg))

    def test_group2_settings_dialog_song_sync_mainmenu(self):
        # Sync upload requires --confirm-upload
        out = io.StringIO()
        with redirect_stdout(out):
            rc = bridge.main(
                ["--serial", "emulator-5554", "sync", "upload"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(out.getvalue())["error"]["code"], "ARGUMENT_ERROR")

        # Sync upload with --confirm-upload dispatches cleanly
        out2 = io.StringIO()
        with redirect_stdout(out2):
            rc2 = bridge.main(
                ["--serial", "emulator-5554", "sync", "upload", "--confirm-upload"],
                target=contracts.PRODUCTION,
                adb_factory=_FakeAdb,
                client_factory=_RecordingClient,
            )
        self.assertEqual(rc2, 0)
        self.assertEqual(_RecordingClient.calls[-1]["argument"], "upload")

        # Legacy 4-key sync contract preserved + new 8-key 7.3.1 contract accepted
        protocol.validate_domain_response(
            {"sync": {"phase": "ready", "error_code": None, "download_only": True, "can_download": True}},
            "sync", "status", "7.3.1", target=contracts.PRODUCTION,
        )
        with self.assertRaises(contracts.CliError):
            protocol.validate_domain_response(
                {"sync": {"phase": "ready", "error_code": None, "download_only": False, "can_download": True}},
                "sync", "status", "7.3.1", target=contracts.PRODUCTION,
            )
        protocol.validate_domain_response(
            {
                "sync": {
                    "phase": "conflict", "error_code": None, "download_only": False, "can_download": True,
                    "can_upload": True, "conflict_open": True, "can_resolve_local": True, "can_resolve_server": True,
                }
            },
            "sync", "status", "7.3.1", target=contracts.PRODUCTION,
        )

        # Group 2 CLI commands dispatch properly
        cases = [
            (["settings", "note-volume", "80"], "settings", "note_volume:80"),
            (["settings", "pure-late-early", "on"], "settings", "pure_late_early:1"),
            (["settings", "show-potential", "off"], "settings", "show_potential:0"),
            (["settings", "skill-display", "on"], "settings", "skill_display:1"),
            (["settings", "pause-type", "2"], "settings", "pause_type:2"),
            (["settings", "audio-preset", "1"], "settings", "audio_preset:1"),
            (["settings", "colorblind", "on"], "settings", "colorblind:1"),
            (["settings", "fr-pm-indicator", "2"], "settings", "fr_pm_indicator:2"),
            (["settings", "late-early-pos", "1"], "settings", "late_early_pos:1"),
            (["settings", "low-res", "off"], "settings", "low_res:0"),
            (["settings", "show-touches", "2"], "settings", "show_touches:2"),
            (["dialog", "dismiss"], "dialog", "dismiss"),
            (["song", "favorite", "on"], "song_extra", "favorite:1"),
            (["song", "random"], "song_extra", "random"),
            (["song", "leaderboard", "friends"], "song_extra", "leaderboard:friends"),
            (["sync", "resolve-conflict", "local"], "sync", "resolve:local"),
            (["profile", "open"], "profile", "open"),
            (["friends", "add", "123456789"], "friends", "add:123456789"),
            (["friends", "delete", "0"], "friends", "delete:0"),
            (["present", "claim"], "present", "claim"),
            (["linkplay", "chat-open"], "linkplay", "chat_open"),
            (["linkplay", "chat-close"], "linkplay", "chat_close"),
        ]
        for argv, exp_cmd, exp_arg in cases:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_c = bridge.main(
                    ["--serial", "emulator-5554", *argv],
                    target=contracts.PRODUCTION,
                    adb_factory=_FakeAdb,
                    client_factory=_RecordingClient,
                )
            self.assertEqual(rc_c, 0, msg=argv)
            self.assertEqual(_RecordingClient.calls[-1]["command"], exp_cmd)
            self.assertEqual(_RecordingClient.calls[-1]["argument"], exp_arg)
            self.assertTrue(contracts.domain_argument(exp_cmd, exp_arg))


if __name__ == "__main__":
    unittest.main()
