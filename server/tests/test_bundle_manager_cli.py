"""Unit tests for bundle_manager CLI, Tail-Partition Reuse, Direct-Jump Deltas, Rollback, and R2 SigV4."""
import base64
import contextlib
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import unittest
import zipfile

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))


def _sha256_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode('ascii')


def _build_synthetic_bundle(
    out_dir: Path,
    manifest_name: str,
    cb_prefix: str,
    wire_version: str,
    files_by_part: list[dict[str, bytes]],
    hmac_key: bytes,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    added = []
    path_to_hash = {}
    all_files = {}
    for part_idx, part_files in enumerate(files_by_part):
        buf = bytearray()
        for rel_path, content in part_files.items():
            offset = len(buf)
            buf.extend(content)
            digest = _sha256_b64(content)
            added.append({
                'path': rel_path,
                'partIndex': part_idx,
                'byteOffset': offset,
                'length': len(content),
                'sha256HashBase64Encoded': digest,
            })
            path_to_hash[rel_path] = digest
            all_files[rel_path] = content
        (out_dir / f'{cb_prefix}_{part_idx}.cb').write_bytes(bytes(buf))

    path_to_details = {}
    for cat in ('songs/songlist', 'songs/packlist', 'songs/unlocks'):
        tag = hmac.new(hmac_key, all_files[cat], hashlib.sha256).digest()
        path_to_details[cat] = base64.b64encode(tag).decode('ascii')

    manifest = {
        'applicationVersionNumber': '7.3.1',
        'versionNumber': wire_version,
        'previousVersionNumber': None,
        'uuid': hashlib.sha256(wire_version.encode()).hexdigest()[:8],
        'generatedUnixTimestamp': 1764700000,
        'totalPartitions': len(files_by_part),
        'added': added,
        'removed': [],
        'pathToHash': path_to_hash,
        'pathToDetails': path_to_details,
    }
    manifest_path = out_dir / manifest_name
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest_path


def _make_synthetic_elf64_so(target_va: int, key_bytes: bytes) -> bytes:
    """Create a minimal ELF64 binary with one PT_LOAD segment mapping target_va."""
    file_offset = 0x200
    vaddr_base = target_va - 0x40
    seg_size = 0x100
    e_ident = b'\x7fELF\x02\x01\x01' + b'\x00' * 9
    ehdr = e_ident + struct.pack(
        '<HHIQQQIHHHHHH',
        3,       # ET_DYN
        183,     # EM_AARCH64
        1,       # EV_CURRENT
        0,       # e_entry
        64,      # e_phoff
        0,       # e_shoff
        0,       # e_flags
        64,      # e_ehsize
        56,      # e_phentsize
        1,       # e_phnum
        0, 0, 0,
    )
    phdr = struct.pack(
        '<IIQQQQQQ',
        1,           # PT_LOAD
        4,           # PF_R
        file_offset, # p_offset
        vaddr_base,  # p_vaddr
        vaddr_base,  # p_paddr
        seg_size,    # p_filesz
        seg_size,    # p_memsz
        0x1000,      # p_align
    )
    blob = bytearray(file_offset + seg_size)
    blob[0:len(ehdr)] = ehdr
    blob[64:64 + len(phdr)] = phdr
    key_off = file_offset + (target_va - vaddr_base)
    blob[key_off:key_off + len(key_bytes)] = key_bytes
    return bytes(blob)


def _simulate_apply_delta(base_files: dict[str, bytes], delta_manifest: dict, part_paths: list[Path]) -> dict[str, bytes]:
    state = dict(base_files)
    for rem in delta_manifest['removed']:
        del state[rem]
    part_blobs = [p.read_bytes() for p in part_paths]
    for entry in delta_manifest['added']:
        blob = part_blobs[entry['partIndex']]
        chunk = blob[entry['byteOffset']:entry['byteOffset'] + entry['length']]
        state[entry['path']] = chunk
    return state


class BundleManagerCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.hmac_key = bytes((i * 7 + 3) % 256 for i in range(64))

    def tearDown(self):
        self.tmp.cleanup()

    def test_crypto_keys_extraction_and_catalogue_hmac(self):
        from tools.bundle_mgr.crypto_keys import (
            ANDROID_SO_HMAC_VA,
            IOS_MACHO_HMAC_OFFSET,
            compute_catalogue_tags,
            load_key_from_apk,
            load_key_from_file,
            load_key_from_ios_macho,
            verify_catalogue_tags,
        )

        # 1. File key (base64 + raw + hex)
        b64_file = self.root / 'key.b64'
        b64_file.write_text(base64.b64encode(self.hmac_key).decode('ascii') + '\n', encoding='utf-8')
        self.assertEqual(load_key_from_file(b64_file), self.hmac_key)

        raw_file = self.root / 'key.bin'
        raw_file.write_bytes(self.hmac_key)
        self.assertEqual(load_key_from_file(raw_file), self.hmac_key)

        hex_file = self.root / 'key.hex'
        hex_file.write_text(self.hmac_key.hex() + '\n', encoding='utf-8')
        self.assertEqual(load_key_from_file(hex_file), self.hmac_key)

        # 2. Synthetic APK ELF64 PT_LOAD extraction
        so_bytes = _make_synthetic_elf64_so(ANDROID_SO_HMAC_VA, self.hmac_key)
        apk_path = self.root / 'test.apk'
        with zipfile.ZipFile(apk_path, 'w') as zf:
            zf.writestr('lib/arm64-v8a/libcocos2dcpp.so', so_bytes)
        self.assertEqual(load_key_from_apk(apk_path), self.hmac_key)

        # 3. Synthetic iOS Mach-O extraction (custom offset to keep test file tiny)
        macho_path = self.root / 'Arc-mobile-test'
        test_offset = 0x200
        b64_ascii = base64.b64encode(self.hmac_key) + b'\x00'
        macho_path.write_bytes(b'\x00' * test_offset + b64_ascii + b'\x00' * 32)
        self.assertEqual(load_key_from_ios_macho(macho_path, offset=test_offset), self.hmac_key)
        self.assertEqual(IOS_MACHO_HMAC_OFFSET, 0x13E0432)

        # 4. Compute & verify tags
        cat_bytes = {
            'songs/songlist': b'{"songs":[]}',
            'songs/packlist': b'{"packs":[]}',
            'songs/unlocks': b'{"unlocks":[]}',
        }
        tags = compute_catalogue_tags(cat_bytes, self.hmac_key)
        self.assertTrue(verify_catalogue_tags(cat_bytes, tags, self.hmac_key))
        tampered = dict(tags)
        tampered['songs/unlocks'] = base64.b64encode(b'\x00' * 32).decode('ascii')
        self.assertFalse(verify_catalogue_tags(cat_bytes, tampered, self.hmac_key))

    def test_import_build_tail_reuse_direct_jump_and_cutoff(self):
        from core.bundle_matrix import BundleMatrixRegistry, resolve_73_bundle_list
        from tools.bundle_mgr.builder import (
            build_release,
            import_existing_bundle,
            run_matrix_test,
        )

        workspace = self.root / 'ws'
        v4_dir = self.root / 'existing_v4'
        static_asset = b'S' * 4096
        base_song_v4 = b'B' * 2048
        songlist_v4 = json.dumps({'songs': [{'id': 'base1', 'remote_dl': False}]}).encode()
        packlist_v4 = json.dumps({'packs': [{'id': 'base'}]}).encode()
        unlocks_v4 = json.dumps({'unlocks': []}).encode()

        _build_synthetic_bundle(
            v4_dir,
            manifest_name='7.3.1-stage.json',
            cb_prefix='7.3.1-stage',
            wire_version='7.3.1.4',
            files_by_part=[
                {'img/bg/static.png': static_asset, 'songs/base1/base.ogg': base_song_v4},
                {'songs/songlist': songlist_v4, 'songs/packlist': packlist_v4, 'songs/unlocks': unlocks_v4},
            ],
            hmac_key=self.hmac_key,
        )
        # Ensure auxiliary JSON files from scripts/build_content_bundle.py do not confuse auto-detection
        (v4_dir / 'build-report.json').write_text('{"ok": true}\n', encoding='utf-8')
        (v4_dir / 'ready-manifest.json').write_text('{"ok": true}\n', encoding='utf-8')

        import_existing_bundle(
            workspace=workspace,
            track='android-online',
            label='v4',
            bundle_dir=v4_dir,
            cdn_base_url='https://assets.example.com/bundle/v4',
            hmac_key=self.hmac_key,
            set_channel='prod',
            add_anchor=True,
        )

        # Build v12 (adds song2 + updates songlist; static part 0 MUST be reused)
        ov_v12 = self.root / 'ov_v12'
        (ov_v12 / 'songs' / 'song2').mkdir(parents=True)
        song2_jacket = b'J' * 512
        songlist_v12 = json.dumps({
            'songs': [
                {'id': 'base1', 'remote_dl': False},
                {'id': 'song2', 'remote_dl': True},
            ]
        }).encode()
        (ov_v12 / 'songs' / 'song2' / 'base.jpg').write_bytes(song2_jacket)
        (ov_v12 / 'songs' / 'songlist').write_bytes(songlist_v12)

        res_v12 = build_release(
            workspace=workspace,
            track='android-online',
            label='v12',
            base_label='v4',
            overlay_dir=ov_v12,
            cdn_base_url='https://assets.example.com/bundle',
            hmac_key=self.hmac_key,
            anchors=['v4'],
            set_channel='prod',
            add_anchor=True,
        )
        self.assertEqual(res_v12['wire_version'], '7.3.1.120')

        # Build v12.1 (adds song3 + updates songlist; builds micro-delta v12->v12.1 AND direct-jump v4->v12.1)
        ov_v12_1 = self.root / 'ov_v12_1'
        (ov_v12_1 / 'songs' / 'song3').mkdir(parents=True)
        song3_jacket = b'K' * 600
        songlist_v12_1 = json.dumps({
            'songs': [
                {'id': 'base1', 'remote_dl': False},
                {'id': 'song2', 'remote_dl': True},
                {'id': 'song3', 'remote_dl': True},
            ]
        }).encode()
        (ov_v12_1 / 'songs' / 'song3' / 'base.jpg').write_bytes(song3_jacket)
        (ov_v12_1 / 'songs' / 'songlist').write_bytes(songlist_v12_1)

        res_v12_1 = build_release(
            workspace=workspace,
            track='android-online',
            label='v12.1',
            base_label='v12',
            overlay_dir=ov_v12_1,
            cdn_base_url='https://assets.example.com/bundle',
            hmac_key=self.hmac_key,
            anchors=['v4', 'v12'],
            set_channel='alpha',
        )
        self.assertEqual(res_v12_1['wire_version'], '7.3.1.121')

        reg_path = workspace / 'bundle_registry.json'
        reg = json.loads(reg_path.read_text(encoding='utf-8'))
        rel_v4 = reg['tracks']['android-online']['releases']['v4']
        rel_v12 = reg['tracks']['android-online']['releases']['v12']
        rel_v12_1 = reg['tracks']['android-online']['releases']['v12.1']

        # Tail-Partition Reuse: Part 0 URL and SHA-256 MUST stay identical across v4 -> v12 -> v12.1
        self.assertEqual(rel_v12['root']['parts'][0]['url'], rel_v4['root']['parts'][0]['url'])
        self.assertEqual(rel_v12['root']['parts'][0]['sha256'], rel_v4['root']['parts'][0]['sha256'])
        self.assertEqual(rel_v12_1['root']['parts'][0]['url'], rel_v4['root']['parts'][0]['url'])
        self.assertEqual(rel_v12_1['root']['parts'][0]['sha256'], rel_v4['root']['parts'][0]['sha256'])
        self.assertNotEqual(rel_v12_1['root']['parts'][-1]['url'], rel_v12['root']['parts'][-1]['url'])

        # Both direct-jump deltas exist: v4 -> v12.1 AND v12 -> v12.1
        self.assertIn('7.3.1.4', rel_v12_1['deltas'])
        self.assertIn('7.3.1.120', rel_v12_1['deltas'])

        # Verify micro-delta size < direct-jump delta size < full root size
        micro_sz = sum(p['size'] for p in rel_v12_1['deltas']['7.3.1.120']['parts'])
        jump_sz = sum(p['size'] for p in rel_v12_1['deltas']['7.3.1.4']['parts'])
        root_sz = sum(p['size'] for p in rel_v12_1['root']['parts'])
        self.assertLess(micro_sz, jump_sz)
        self.assertLess(jump_sz, root_sz)

        # Verify simulated application of v4 -> v12.1 delta produces exact v12.1 target files
        v4_state = {
            'img/bg/static.png': static_asset,
            'songs/base1/base.ogg': base_song_v4,
            'songs/songlist': songlist_v4,
            'songs/packlist': packlist_v4,
            'songs/unlocks': unlocks_v4,
        }
        delta_4_manifest = json.loads(
            (workspace / 'android-online' / 'v12.1' / 'delta_from_7.3.1.4.json').read_text(encoding='utf-8')
        )
        delta_4_part = workspace / 'android-online' / 'v12.1' / 'delta_from_7.3.1.4_0.cb'
        reconstructed = _simulate_apply_delta(v4_state, delta_4_manifest, [delta_4_part])
        self.assertEqual(reconstructed['songs/songlist'], songlist_v12_1)
        self.assertEqual(reconstructed['songs/song2/base.jpg'], song2_jacket)
        self.assertEqual(reconstructed['songs/song3/base.jpg'], song3_jacket)
        self.assertEqual(len(delta_4_manifest['pathToHash']), len(reconstructed))
        self.assertEqual(set(delta_4_manifest['pathToDetails'].keys()), {'songs/songlist', 'songs/packlist', 'songs/unlocks'})

        # Test 70% delta cutoff: huge overlay >= 70% of root skips delta so v4 falls back to Full Root
        ov_v13 = self.root / 'ov_v13'
        (ov_v13 / 'img' / 'bg').mkdir(parents=True)
        (ov_v13 / 'img' / 'bg' / 'huge.png').write_bytes(b'H' * 30000)
        res_v13 = build_release(
            workspace=workspace,
            track='android-online',
            label='v13',
            base_label='v12',
            overlay_dir=ov_v13,
            cdn_base_url='https://assets.example.com/bundle',
            hmac_key=self.hmac_key,
            anchors=['v4'],
            delta_cutoff=0.70,
            set_channel='alpha',
        )
        self.assertIn('7.3.1.4', res_v13['skipped_deltas'])
        reg_after = json.loads(reg_path.read_text(encoding='utf-8'))
        self.assertNotIn('7.3.1.4', reg_after['tracks']['android-online']['releases']['v13']['deltas'])

        # Run matrix test: every case returns <= 1 item
        BundleMatrixRegistry.clear_cache()
        rows = run_matrix_test(reg_path, track='android-online')
        self.assertGreaterEqual(len(rows), 4)
        for row in rows:
            self.assertLessEqual(row['result_count'], 1)
        alpha_v4 = resolve_73_bundle_list(
            reg_path, '7.3.1', '7.3.1.4', device_id=None, headers={}
        )
        self.assertEqual(len(alpha_v4), 1)

    def test_soft_and_evacuate_rollback(self):
        from core.bundle_matrix import BundleMatrixRegistry, resolve_73_bundle_list
        from tools.bundle_mgr.builder import (
            build_release,
            import_existing_bundle,
            rollback_channel,
        )

        workspace = self.root / 'ws_rb'
        v4_dir = self.root / 'rb_v4'
        static_asset = b'A' * 4096
        songlist_v4 = json.dumps({'songs': [{'id': 's1', 'remote_dl': False}]}).encode()
        packlist_v4 = json.dumps({'packs': [{'id': 'base'}]}).encode()
        unlocks_v4 = json.dumps({'unlocks': []}).encode()

        _build_synthetic_bundle(
            v4_dir, 'v4.json', 'v4', '7.3.1.4',
            [
                {'img/static.png': static_asset},
                {'songs/songlist': songlist_v4, 'songs/packlist': packlist_v4, 'songs/unlocks': unlocks_v4},
            ],
            self.hmac_key,
        )
        import_existing_bundle(
            workspace=workspace,
            track='android-online',
            label='v4',
            bundle_dir=v4_dir,
            cdn_base_url='https://assets.example.com/bundle/v4',
            hmac_key=self.hmac_key,
            set_channel='prod',
            add_anchor=True,
        )

        # Build v12 (good)
        ov12 = self.root / 'rb_ov12'
        (ov12 / 'songs' / 'good').mkdir(parents=True)
        good_chart = b'GOOD_CHART_DATA'
        songlist_v12 = json.dumps({'songs': [{'id': 's1', 'remote_dl': False}, {'id': 'good', 'remote_dl': True}]}).encode()
        (ov12 / 'songs' / 'good' / '2.aff').write_bytes(good_chart)
        (ov12 / 'songs' / 'songlist').write_bytes(songlist_v12)
        build_release(
            workspace=workspace, track='android-online', label='v12', base_label='v4',
            overlay_dir=ov12, cdn_base_url='https://assets.example.com/bundle',
            hmac_key=self.hmac_key, anchors=['v4'], set_channel='prod', add_anchor=True,
        )

        # Build v12.1 (broken — modifies songlist and adds bad file)
        ov12_1 = self.root / 'rb_ov12_1'
        (ov12_1 / 'songs' / 'broken').mkdir(parents=True)
        songlist_v12_1 = json.dumps({'songs': [{'id': 's1', 'remote_dl': False}, {'id': 'broken', 'remote_dl': True}]}).encode()
        (ov12_1 / 'songs' / 'broken' / 'bad.aff').write_bytes(b'CORRUPT')
        (ov12_1 / 'songs' / 'songlist').write_bytes(songlist_v12_1)
        build_release(
            workspace=workspace, track='android-online', label='v12.1', base_label='v12',
            overlay_dir=ov12_1, cdn_base_url='https://assets.example.com/bundle',
            hmac_key=self.hmac_key, anchors=['v4', 'v12'], set_channel='alpha',
        )

        # 1. Soft rollback on alpha -> v12
        soft_res = rollback_channel(
            workspace=workspace, track='android-online', channel='alpha', to_label='v12', evacuate=False
        )
        self.assertEqual(soft_res['mode'], 'soft')
        self.assertEqual(soft_res['active_label'], 'v12')
        history_files = list((workspace / 'history').glob('*.json'))
        self.assertGreaterEqual(len(history_files), 1)

        # Promote v12.1 to prod, then run --evacuate rollback to v12
        reg_path = workspace / 'bundle_registry.json'
        reg = json.loads(reg_path.read_text(encoding='utf-8'))
        reg['tracks']['android-online']['channels']['prod'] = 'v12.1'
        reg_path.write_text(json.dumps(reg, indent=2), encoding='utf-8')

        evac_res = rollback_channel(
            workspace=workspace,
            track='android-online',
            channel='prod',
            to_label='v12',
            hmac_key=self.hmac_key,
            evacuate=True,
        )
        self.assertEqual(evac_res['mode'], 'evacuate')
        self.assertEqual(evac_res['wire_version'], '7.3.1.122')
        evac_label = evac_res['active_label']

        reg_after = json.loads(reg_path.read_text(encoding='utf-8'))
        rel_v12 = reg_after['tracks']['android-online']['releases']['v12']
        rel_evac = reg_after['tracks']['android-online']['releases'][evac_label]

        # Preserves operator /bundle prefix automatically when --cdn-base-url is omitted
        self.assertTrue(rel_evac['root']['json_url'].startswith('https://assets.example.com/bundle/android-online/'))
        # Root parts MUST reuse 100% of v12's .cb URLs (0 new root .cb files)
        self.assertEqual(rel_evac['root']['parts'], rel_v12['root']['parts'])
        evac_dir = workspace / 'android-online' / evac_label
        cb_names = sorted(p.name for p in evac_dir.glob('*.cb'))
        self.assertEqual(cb_names, ['delta_from_7.3.1.121_0.cb'])

        # Router checks
        BundleMatrixRegistry.clear_cache()
        self.assertEqual(resolve_73_bundle_list(reg_path, '7.3.1', '7.3.1.120'), [])
        broken_resp = resolve_73_bundle_list(reg_path, '7.3.1', '7.3.1.121')
        self.assertEqual(len(broken_resp), 1)
        self.assertEqual(broken_resp[0]['contentBundleVersion'], '7.3.1.122')
        self.assertIn('delta_from_7.3.1.121', broken_resp[0]['jsonUrl'])
        v4_resp = resolve_73_bundle_list(reg_path, '7.3.1', '7.3.1.4')
        self.assertEqual(len(v4_resp), 1)
        self.assertEqual(v4_resp[0]['contentBundleVersion'], '7.3.1.122')
        self.assertEqual(rel_evac['deltas']['7.3.1.4']['parts'], rel_v12['deltas']['7.3.1.4']['parts'])

        # Simulate applying reverse-delta on broken v12.1 state -> byte-exact match to v12
        v12_1_state = {
            'img/static.png': static_asset,
            'songs/songlist': songlist_v12_1,
            'songs/packlist': packlist_v4,
            'songs/unlocks': unlocks_v4,
            'songs/good/2.aff': good_chart,
            'songs/broken/bad.aff': b'CORRUPT',
        }
        rev_manifest = json.loads((evac_dir / 'delta_from_7.3.1.121.json').read_text(encoding='utf-8'))
        recovered = _simulate_apply_delta(v12_1_state, rev_manifest, [evac_dir / 'delta_from_7.3.1.121_0.cb'])
        self.assertEqual(recovered['songs/songlist'], songlist_v12)
        self.assertNotIn('songs/broken/bad.aff', recovered)
        self.assertEqual(recovered['songs/good/2.aff'], good_chart)

        # CLI guard: rollback --evacuate --push-ssh MUST fail closed before SSH when R2 credentials are unset
        from tools.bundle_manager import main as cli_main
        key_file = self.root / 'rb.key'
        key_file.write_bytes(self.hmac_key)
        env_backup = {k: os.environ.pop(k, None) for k in (
            'AKAINE_R2_ENDPOINT', 'AKAINE_R2_ACCESS_KEY_ID', 'AKAINE_R2_SECRET_ACCESS_KEY', 'AKAINE_R2_BUCKET',
            'R2_ENDPOINT', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY', 'R2_BUCKET',
            'AKAINE_ENV_FILE', 'AKAINE_NO_DEFAULT_ENV',
        )}
        os.environ['AKAINE_NO_DEFAULT_ENV'] = '1'
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, 'R2 credentials required'):
                    cli_main([
                        '--workspace', str(workspace),
                        'rollback', '--track', 'android-online', '--channel', 'prod',
                        '--to', 'v12', '--evacuate', '--push-ssh',
                        '--catalogue-key', str(key_file),
                    ])
        finally:
            os.environ.pop('AKAINE_NO_DEFAULT_ENV', None)
            for k, v in env_backup.items():
                if v is not None:
                    os.environ[k] = v

    def test_ios_lite_hard_gate_rejects_akfc_on_offline_song(self):
        from tools.bundle_mgr.builder import build_release, import_existing_bundle

        workspace = self.root / 'ws_ios'
        ios_dir = self.root / 'ios_v19'
        songlist = json.dumps({'songs': [{'id': 'fan1', 'remote_dl': False}]}).encode()
        packlist = json.dumps({'packs': [{'id': 'base'}]}).encode()
        unlocks = json.dumps({'unlocks': []}).encode()
        _build_synthetic_bundle(
            ios_dir, '7.3.1-ios-lite.json', 'ios-7.3.1-lite', '7.3.1.19',
            [{
                'songs/songlist': songlist,
                'songs/packlist': packlist,
                'songs/unlocks': unlocks,
                'songs/fan1/2.aff': b'AudioOffset:0\n-\ntiming(0,120.00,4.00);\n',
            }],
            self.hmac_key,
        )
        import_existing_bundle(
            workspace=workspace,
            track='ios-lite',
            label='v19',
            bundle_dir=ios_dir,
            cdn_base_url='https://api.example.com/dl',
            hmac_key=self.hmac_key,
            set_channel='prod',
            add_anchor=True,
        )

        # Overlay injects AKFC header on offline song -> MUST raise ValueError
        bad_ov = self.root / 'bad_ios_ov'
        (bad_ov / 'songs' / 'fan1').mkdir(parents=True)
        (bad_ov / 'songs' / 'fan1' / '2.aff').write_bytes(b'AKFC\x01\x00\x00\x00encrypted')
        with self.assertRaisesRegex(ValueError, 'AKFC'):
            build_release(
                workspace=workspace,
                track='ios-lite',
                label='v20',
                base_label='v19',
                overlay_dir=bad_ov,
                cdn_base_url='https://assets.example.com/bundle',
                hmac_key=self.hmac_key,
            )

    def test_publisher_sigv4_and_sqlite_user_device_lookup_and_cli(self):
        from tools.bundle_mgr.publisher import S3R2Client, load_operator_env, resolve_user_devices_sqlite
        from tools.bundle_manager import main as cli_main

        # 0. Operator env file parsing
        env_p = self.root / 'operator.env'
        env_p.write_text(
            '# comment\n'
            'R2_ENDPOINT=https://acct.r2.cloudflarestorage.com\n'
            'R2_ACCESS_KEY_ID="test-only-access-key"\n'
            'R2_SECRET_ACCESS_KEY=test-only-secret-key\n',
            encoding='utf-8',
        )
        parsed_env = load_operator_env(env_p)
        self.assertEqual(parsed_env['R2_ENDPOINT'], 'https://acct.r2.cloudflarestorage.com')
        self.assertEqual(parsed_env['R2_ACCESS_KEY_ID'], 'test-only-access-key')
        self.assertEqual(parsed_env['R2_SECRET_ACCESS_KEY'], 'test-only-secret-key')

        # 1. Pure-stdlib SigV4 signing produces valid Authorization & x-amz-* headers
        client = S3R2Client(
            endpoint='https://acct123.r2.cloudflarestorage.com',
            access_key='test-only-access-key',
            secret_key='test-only-secret-key',
        )
        url, headers = client.sign_request(
            method='PUT',
            bucket='akaine-assets',
            key='bundle/android-online/v12/manifest.json',
            headers={'Content-Type': 'application/json'},
            payload_sha256='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
            now_utc_iso='20261203T120000Z',
        )
        self.assertEqual(url, 'https://acct123.r2.cloudflarestorage.com/akaine-assets/bundle/android-online/v12/manifest.json')
        self.assertTrue(
            headers['Authorization'].startswith('AWS4-HMAC-SHA256 Credential=test-only-access-key/20261203/auto/s3/aws4_request,')
        )
        self.assertIn('Signature=', headers['Authorization'])
        self.assertEqual(headers['x-amz-date'], '20261203T120000Z')
        self.assertEqual(headers['x-amz-content-sha256'], 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855')

        # 2. SQLite lookup for alpha add-user (with contextlib.closing for Windows cleanup)
        db_path = self.root / 'test_arcaea.db'
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            conn.execute('CREATE TABLE user (user_id INTEGER PRIMARY KEY, name TEXT)')
            conn.execute('CREATE TABLE login (access_token TEXT, user_id INTEGER, login_time INTEGER, login_ip TEXT, login_device TEXT, device_id TEXT)')
            conn.execute("INSERT INTO user VALUES (1, 'TestPlayer')")
            conn.execute("INSERT INTO login VALUES ('tok1', 1, 100, '1.1.1.1', 'Pixel', 'dev-tester-001')")
            conn.execute("INSERT INTO login VALUES ('tok2', 1, 200, '1.1.1.1', 'iPad', 'dev-tester-002')")
            conn.commit()
        devices = resolve_user_devices_sqlite(db_path, 'testplayer')
        self.assertEqual(devices, ['dev-tester-002', 'dev-tester-001'])

        # 3. End-to-end CLI smoke: import-existing -> alpha add-user -> status -> matrix-test
        ws = self.root / 'cli_ws'
        bdir = self.root / 'cli_v4'
        key_file = self.root / 'cli.key'
        key_file.write_bytes(self.hmac_key)
        _build_synthetic_bundle(
            bdir, 'v4.json', 'v4', '7.3.1.4',
            [{
                'songs/songlist': b'{"songs":[]}',
                'songs/packlist': b'{"packs":[]}',
                'songs/unlocks': b'{"unlocks":[]}',
            }],
            self.hmac_key,
        )

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main([
                '--workspace', str(ws),
                'import-existing',
                '--track', 'android-online',
                '--label', 'v4',
                '--bundle-dir', str(bdir),
                '--cdn-base-url', 'https://assets.example.com/bundle/v4',
                '--catalogue-key', str(key_file),
            ])
        self.assertEqual(rc, 0)

        with contextlib.redirect_stdout(buf):
            rc = cli_main([
                '--workspace', str(ws),
                'alpha', 'add-user',
                '--username', 'TestPlayer',
                '--db', str(db_path),
            ])
        self.assertEqual(rc, 0)

        reg = json.loads((ws / 'bundle_registry.json').read_text(encoding='utf-8'))
        self.assertIn('dev-tester-001', reg['alpha_devices'])
        self.assertIn('dev-tester-002', reg['alpha_devices'])

        with contextlib.redirect_stdout(buf):
            rc = cli_main(['--workspace', str(ws), 'status'])
            self.assertEqual(rc, 0)
            rc = cli_main(['--workspace', str(ws), 'matrix-test', '--track', 'android-online'])
            self.assertEqual(rc, 0)


if __name__ == '__main__':
    unittest.main()
