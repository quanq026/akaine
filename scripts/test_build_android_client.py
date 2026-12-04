import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from akaine_build import android as stock
from akaine_build import apk as build_android_client


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AndroidClientBuilderTests(unittest.TestCase):
    def test_7_3_input_rejects_an_xapk_with_the_wrong_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'stock.xapk'
            editor = root / 'editor.jar'
            java = root / 'java.exe'
            editor.write_bytes(b'editor')
            java.write_bytes(b'java')
            modules = stock.MODULES_73
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('manifest.json', json.dumps({
                    'package_name': 'moe.low.arc',
                    'version_name': '7.3.0',
                    'version_code': '1210500',
                    'split_apks': [{'file': name, 'id': value} for name, value in modules.items()],
                    'split_configs': list(modules.values())[1:],
                }))
                for name in modules:
                    archive.writestr(name, b'test module')
            with patch.object(stock, 'XAPK_73', (source.stat().st_size, digest(source))), \
                 patch.object(stock, 'EDITOR', (editor.stat().st_size, digest(editor))), \
                 patch.object(stock.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'package/version/split identity'):
                    stock.prepare_input(source, java, editor, root / 'out')
                run.assert_not_called()
                self.assertFalse((root / 'out').exists())

    def test_replaces_payload_and_removes_old_v1_signature(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.apk"
            payload = root / "payload.bin"
            plan = root / "plan.json"
            output = root / "unsigned.apk"
            payload.write_bytes(b"patched-native")
            with zipfile.ZipFile(source, "w") as apk:
                apk.writestr("AndroidManifest.xml", b"manifest")
                apk.writestr("lib/arm64-v8a/libcocos2dcpp.so", b"old-native")
                apk.writestr("META-INF/OLD.SF", b"old-signature")
                apk.writestr("stamp-cert-sha256", b"old-source-stamp")
            plan.write_text(json.dumps({
                "schema": build_android_client.SCHEMA,
                "source_sha256": digest(source),
                "required_entries": ["AndroidManifest.xml"],
                "replacements": [{
                    "archive_path": "lib/arm64-v8a/libcocos2dcpp.so",
                    "file": "payload.bin",
                    "sha256": digest(payload),
                }],
                "expected": {"package": "example.package"},
            }), encoding="utf-8")

            receipt = build_android_client.build(source, plan, root, output)

            with zipfile.ZipFile(output) as apk:
                self.assertEqual(apk.read("lib/arm64-v8a/libcocos2dcpp.so"), b"patched-native")
                self.assertNotIn("META-INF/OLD.SF", apk.namelist())
                self.assertNotIn("stamp-cert-sha256", apk.namelist())
                self.assertIn("AndroidManifest.xml", apk.namelist())
            self.assertEqual(receipt["status"], "unsigned-built")
            self.assertEqual(receipt["expected"]["package"], "example.package")
            self.assertIn("stamp-cert-sha256", receipt["removed_signature_metadata"])

    def test_source_guard_rejects_a_change_after_compilation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'helper.py'
            source.write_text('original')
            hashes = {'helper.py': digest(source)}
            with patch.object(build_android_client, 'ROOT', root):
                build_android_client.verify_sources(hashes)
                source.write_text('changed after native phase')
                with self.assertRaisesRegex(ValueError, 'Source changed'):
                    build_android_client.verify_sources(hashes)

    def test_signing_uses_java_argv_and_stdin_for_paths_aliases_and_passwords(self):
        import shutil
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'operator&build'
            root.mkdir()
            (root / 'lib').mkdir()
            for name in ('zipalign.exe', 'java.exe', 'operator.p12', 'lib/apksigner.jar'):
                (root / name).write_bytes(b'test-only')
            with zipfile.ZipFile(root / 'unsigned.apk', 'w') as archive:
                archive.writestr('assets/original.png', b'original')
            def run(arguments):
                if '-f' in arguments:
                    shutil.copy2(root / 'unsigned.apk', root / 'aligned.apk')
                return b''
            def sign(arguments, **kwargs):
                self.assertEqual(arguments[:3], [str(root / 'java.exe'), '-Dfile.encoding=UTF-8', '-jar'])
                self.assertIn('owner&release', arguments)
                self.assertNotIn('test-only-store', arguments)
                self.assertEqual(kwargs['input'], 'test-only-store-viá»‡t\ntest-only-key\n'.encode())
                shutil.copy2(root / 'aligned.apk', root / 'Akaine-7.3.1.apk')
                return SimpleNamespace(returncode=0)
            with patch.object(build_android_client, 'run_tool', side_effect=run), \
                 patch.object(build_android_client.subprocess, 'run', side_effect=sign), \
                 patch.object(build_android_client.getpass, 'getpass', side_effect=['test-only-store-viá»‡t', 'test-only-key']):
                result = build_android_client.sign_apk(root, root, root / 'operator.p12', 'owner&release', root / 'java.exe')
            self.assertEqual(result.name, 'Akaine-7.3.1.apk')

    def test_rejects_wrong_source_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.apk"
            payload = root / "payload.bin"
            plan = root / "plan.json"
            source.write_bytes(b"not-an-apk")
            payload.write_bytes(b"replacement")
            plan.write_text(json.dumps({
                "schema": build_android_client.SCHEMA,
                "source_sha256": "0" * 64,
                "replacements": [{
                    "archive_path": "classes.dex",
                    "file": "payload.bin",
                    "sha256": digest(payload),
                }],
            }), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "source APK hash mismatch"):
                build_android_client.build(source, plan, root, root / "out.apk")

    def test_accepts_guarded_source_entries_when_archive_hash_varies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.apk"
            payload = root / "payload.bin"
            plan = root / "plan.json"
            output = root / "unsigned.apk"
            payload.write_bytes(b"new")
            with zipfile.ZipFile(source, "w") as apk:
                apk.writestr("AndroidManifest.xml", b"manifest")
                apk.writestr("classes.dex", b"old")
            manifest_hash = hashlib.sha256(b"manifest").hexdigest()
            plan.write_text(json.dumps({
                "schema": build_android_client.SCHEMA,
                "source_entries": {"AndroidManifest.xml": manifest_hash},
                "replacements": [{
                    "archive_path": "classes.dex",
                    "file": "payload.bin",
                    "sha256": digest(payload),
                }],
            }), encoding="utf-8")

            receipt = build_android_client.build(source, plan, root, output)

            self.assertEqual(receipt["status"], "unsigned-built")

    def test_applies_guarded_binary_patch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.apk"
            plan = root / "plan.json"
            output = root / "unsigned.apk"
            native = b"before-01234567"
            patched = b"before-ABCD4567"
            with zipfile.ZipFile(source, "w") as apk:
                apk.writestr("lib/arm64-v8a/test.so", native)
            plan.write_text(json.dumps({
                "schema": build_android_client.SCHEMA,
                "source_sha256": digest(source),
                "binary_patches": [{
                    "archive_path": "lib/arm64-v8a/test.so",
                    "source_sha256": hashlib.sha256(native).hexdigest(),
                    "output_sha256": hashlib.sha256(patched).hexdigest(),
                    "operations": [{
                        "label": "test-operation",
                        "offset": 7,
                        "before": b"0123".hex(),
                        "after": b"ABCD".hex(),
                    }],
                }],
            }), encoding="utf-8")

            receipt = build_android_client.build(source, plan, root, output)

            with zipfile.ZipFile(output) as apk:
                self.assertEqual(apk.read("lib/arm64-v8a/test.so"), patched)
            self.assertEqual(
                receipt["binary_patch_labels"]["lib/arm64-v8a/test.so"],
                ["test-operation"],
            )

    def test_shared_route_xor_encodes_arbitrary_https_host_and_rejects_invalid(self):
        from akaine_build.phase_a import (
            _SHARED_ROUTE_KS32,
            encode_shared_route_blob,
            validate_shared_api_url,
        )

        before_hex = "00" * 54
        encoded = bytes.fromhex(encode_shared_route_blob("https://api.example.com/", before_hex))
        self.assertEqual(len(encoded), 54)
        decoded = bytes(c ^ k for c, k in zip(encoded, _SHARED_ROUTE_KS32)).split(b"\0", 1)[0]
        self.assertEqual(decoded, b"https://api.example.com/")

        with self.assertRaisesRegex(ValueError, "https://"):
            validate_shared_api_url("http://api.example.com/")
        with self.assertRaisesRegex(ValueError, "end with '/'"):
            validate_shared_api_url("https://api.example.com")
        with self.assertRaisesRegex(ValueError, "maximum supported length"):
            validate_shared_api_url("https://very-long-api-subdomain.example.com/")

    def test_catalogue_key_loader_supports_generate_raw_hex_and_base64(self):
        import base64
        from akaine_build.phase_a import decode_catalogue_key_bytes, load_or_generate_catalogue_key

        with tempfile.TemporaryDirectory() as directory:
            key_path = Path(directory) / "catalogue.key"
            with self.assertRaises(FileNotFoundError):
                load_or_generate_catalogue_key(key_path, generate=False)
            generated = bytes(load_or_generate_catalogue_key(key_path, generate=True))
            self.assertEqual(len(generated), 64)
            self.assertEqual(bytes(load_or_generate_catalogue_key(key_path, generate=False)), generated)
            self.assertEqual(bytes(decode_catalogue_key_bytes(generated.hex().encode("ascii"))), generated)
            self.assertEqual(bytes(decode_catalogue_key_bytes(base64.b64encode(generated))), generated)
            with self.assertRaisesRegex(ValueError, "64 raw bytes"):
                decode_catalogue_key_bytes(b"too-short")

    def test_revert_manifest_round_trip_restores_exact_stock_bytes(self):
        from akaine_build.elf_tools import RevertManifest, apply_revert

        stock = b"HEADER" + b"A" * 16 + b"TAIL"
        patched = b"HDR_ED" + b"A" * 4 + b"ZZZZ" + b"A" * 12 + b"INSERTED" + b"TAIL"
        manifest = RevertManifest(
            target_binary="libtest.so",
            stock_sha256=hashlib.sha256(stock).hexdigest(),
            inserted_slices=[{"offset": 22, "length": 8}],
            pre_shift_header_edits=[{"stock_offset": 0, "original_hex": b"HEADER".hex()}],
            byte_patches=[{"stock_offset": 10, "original_hex": b"AAAA".hex()}],
        )
        # Apply byte patch onto a patched buffer that matches the revert order
        buf = bytearray(stock)
        buf[10:14] = b"ZZZZ"
        buf[0:6] = b"HDR_ED"
        buf[22:22] = b"INSERTED"
        self.assertEqual(apply_revert(bytes(buf), manifest), stock)

    def test_builder73_routes_and_spec_selection(self):
        from akaine_build.builder73 import BuildConfig, build_routes_dict, select_active_specs

        routes = build_routes_dict("https://api.example.com/")
        self.assertEqual(routes["login"], "https://api.example.com/auth/login")
        self.assertEqual(routes["aggregate"], "https://api.example.com/compose/aggregate?calls=")
        self.assertEqual(routes["bundle"], "https://api.example.com/game/content_bundle")
        routes_split = build_routes_dict("https://api.example.com/", "https://auth.example.com/auth/login")
        self.assertEqual(routes_split["login"], "https://auth.example.com/auth/login")

        cfg = BuildConfig(
            source=Path("dummy.apk"),
            output=Path("out.apk"),
            api_url="https://api.example.com/",
            ndk=Path("ndk"),
            build_tools=Path("bt"),
            java=Path("java"),
            jadx=Path("jadx.jar"),
            keep_stock_catalogue_key=True,
            without_akfc=True,
            with_cli=False,
        )
        ids = [s.id for s in select_active_specs(cfg)]
        self.assertNotIn("catalogue_auth", ids)
        self.assertNotIn("akfc", ids)
        self.assertNotIn("cli", ids)
        self.assertIn("routes", ids)
        self.assertIn("packs", ids)
        self.assertIn("video_af", ids)
        self.assertIn("perf_120fps", ids)


if __name__ == "__main__":
    unittest.main()
