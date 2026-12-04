import base64
import hashlib
import hmac
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import build_content_bundle as builder


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "scripts" / "build_content_bundle.py"


def digest(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")


class ContentBundleBuilderTests(unittest.TestCase):
    def make_source(self, root: Path, *, song_set: str = "base", prefix: str = "7.3.1") -> tuple[Path, bytes]:
        source = root / "source"
        source.mkdir()
        key = bytes(range(64))
        payloads = {
            "songs/packlist": json.dumps({"packs": [{"id": "base"}]}).encode(),
            "songs/songlist": json.dumps(
                {"songs": [{"id": "song", "idx": 1, "set": song_set}]}
            ).encode(),
            "misc/file.bin": b"unchanged",
        }
        rows = []
        path_hashes = {}
        details = {}
        parts = [bytearray(), bytearray()]
        for index, (path, data) in enumerate(payloads.items()):
            part_index = min(index, 1)
            offset = len(parts[part_index])
            parts[part_index].extend(data)
            encoded = digest(data)
            rows.append(
                {
                    "path": path,
                    "byteOffset": offset,
                    "length": len(data),
                    "partIndex": part_index,
                    "sha256HashBase64Encoded": encoded,
                }
            )
            path_hashes[path] = encoded
            if path.startswith("songs/"):
                details[path] = base64.b64encode(
                    hmac.new(key, data, hashlib.sha256).digest()
                ).decode("ascii")
        manifest = {
            "added": rows,
            "applicationVersionNumber": "7.3.1",
            "generatedUnixTimestamp": 1,
            "pathToDetails": details,
            "pathToHash": path_hashes,
            "previousVersionNumber": None,
            "removed": [],
            "totalPartitions": 2,
            "uuid": "source00",
            "versionNumber": "7.3.1.1",
        }
        (source / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        for index, data in enumerate(parts):
            (source / f"{prefix}_{index}.cb").write_bytes(data)
        (root / "catalogue.key").write_bytes(key)
        return source, key

    def run_builder(self, root: Path, source: Path, key_file: Path | None = None) -> subprocess.CompletedProcess[str]:
        overlay = root / "overlay"
        (overlay / "songs").mkdir(parents=True, exist_ok=True)
        (overlay / "songs" / "songlist").write_text(
            json.dumps({"songs": [{"id": "song", "idx": 1, "set": "base"}]}),
            encoding="utf-8",
        )
        (overlay / "new.bin").write_bytes(b"new")
        return subprocess.run(
            [
                sys.executable,
                str(BUILDER),
                "--source",
                str(source),
                "--overlay",
                str(overlay),
                "--output",
                str(root / "output"),
                "--alias",
                "guide-test",
                "--version",
                "7.3.1.2",
                "--catalogue-key",
                str(key_file or (root / "catalogue.key")),
                "--max-part-bytes",
                "1024",
            ],
            text=True,
            capture_output=True,
        )

    def test_builds_verified_full_root_with_auto_detected_prefix(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, key = self.make_source(root, prefix="baseline73")
            result = self.run_builder(root, source)

            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            output = root / "output"
            manifest = json.loads((output / "guide-test.json").read_text())
            ready = json.loads((output / "ready-manifest.json").read_text())
            self.assertEqual(manifest["applicationVersionNumber"], "7.3.1")
            self.assertEqual(manifest["versionNumber"], "7.3.1.2")
            self.assertIsNone(manifest["previousVersionNumber"])
            self.assertEqual(manifest["totalPartitions"], 2)
            self.assertEqual({row["path"] for row in manifest["added"]}, {
                "songs/packlist", "songs/songlist", "misc/file.bin", "new.bin"
            })
            expected_hmac = base64.b64encode(
                hmac.new(key, (root / "overlay" / "songs" / "songlist").read_bytes(), hashlib.sha256).digest()
            ).decode("ascii")
            self.assertEqual(manifest["pathToDetails"]["songs/songlist"], expected_hmac)
            self.assertEqual(ready["status"], "ready")
            self.assertTrue(ready["artifact_verified"])

    def test_accepts_hex_and_base64_catalogue_key_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key = bytes(range(64))
            hex_path = root / "hex.key"
            b64_path = root / "b64.key"
            hex_path.write_text(key.hex() + "\n", encoding="ascii")
            b64_path.write_text(base64.b64encode(key).decode("ascii") + "\n", encoding="ascii")
            self.assertEqual(builder.load_catalogue_key(hex_path), key)
            self.assertEqual(builder.load_catalogue_key(b64_path), key)

    def test_rejects_versions_outside_the_7_3_1_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for version in ("7.1.0.2", "7.3.1.0", "7.3.1.01", "7.3.1.x", "7.3.1.1000000000"):
                args = SimpleNamespace(source=root, output=root / "out", alias="test", version=version)
                with self.subTest(version=version), self.assertRaisesRegex(ValueError, "bundle-version-must"):
                    builder.build(args)

    def test_allows_more_than_100_packs_for_dynamic_owned_store(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            songlist, packlist = root / "songlist", root / "packlist"
            songlist.write_text(json.dumps({"songs": [{"id": "song", "set": "pack104"}]}))
            packlist.write_text(json.dumps({"packs": [{"id": f"pack{i}"} for i in range(105)]}))
            builder.validate_catalog(root, "source", {}, {"songs/songlist": songlist, "songs/packlist": packlist})

    def test_rejects_a_song_that_references_a_missing_pack(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, _ = self.make_source(root)
            overlay = root / "overlay"
            (overlay / "songs").mkdir(parents=True)
            (overlay / "songs" / "songlist").write_text(
                json.dumps({"songs": [{"id": "song", "idx": 1, "set": "deleted-pack"}]}),
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(BUILDER),
                    "--source",
                    str(source),
                    "--overlay",
                    str(overlay),
                    "--output",
                    str(root / "output"),
                    "--alias",
                    "guide-test",
                    "--version",
                    "7.3.1.2",
                    "--catalogue-key",
                    str(root / "catalogue.key"),
                ],
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("song-pack-missing:song:deleted-pack", result.stdout)
            self.assertFalse((root / "output").exists())

    def test_rejects_missing_catalogue_key_even_when_overlay_skips_catalogue_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, _ = self.make_source(root)
            overlay = root / "overlay"
            overlay.mkdir()
            (overlay / "misc_only.bin").write_bytes(b"asset-only")
            result = subprocess.run(
                [
                    sys.executable,
                    str(BUILDER),
                    "--source",
                    str(source),
                    "--overlay",
                    str(overlay),
                    "--output",
                    str(root / "output"),
                    "--alias",
                    "guide-test",
                    "--version",
                    "7.3.1.2",
                    "--catalogue-key",
                    str(root / "nonexistent.key"),
                ],
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("catalogue-key-required", result.stdout)
            self.assertFalse((root / "output").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
