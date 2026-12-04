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


if __name__ == "__main__":
    unittest.main()
