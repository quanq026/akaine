"""Unit tests for 7.3.1 O(1) bundle matrix routing, hot-reload, fail-safe retention, and content checks."""
import contextlib
import io
import json
import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from core.bundle import BundleParser
from core.bundle_matrix import (
    BundleMatrixRegistry,
    resolve_73_bundle_list,
    validate_registry_dict,
)
from core.config_manager import Config
from core.constant import Constant
from core.error import NoData
from core.init import FileChecker
from main import validate_runtime_config
from server import others
from tools import check_content


def _sample_registry(alpha_open_header: bool = False) -> dict:
    h = 'a' * 64
    return {
        'schema_version': 1,
        'app_version': '7.3.1',
        'updated_at': '2026-12-03T12:00:00Z',
        'updated_by': 'test',
        'allowed_cdn_hosts': ['assets.example.com', 'api.example.com'],
        'alpha_open_header': alpha_open_header,
        'alpha_devices': ['alpha-dev-1'],
        'device_track_overrides': {'offline-dev-1': 'android-offline'},
        'tracks': {
            'android-online': {
                'channels': {'prod': 'v12', 'alpha': 'v12.1'},
                'anchors': ['v4', 'v12'],
                'releases': {
                    'v4': {
                        'wire_version': '7.3.1.4',
                        'equivalent_versions': [],
                        'root': {
                            'json_url': 'https://assets.example.com/bundle/android-online/v4/manifest.json',
                            'json_size': 1024,
                            'manifest_sha256': h,
                            'parts': [
                                {'url': 'https://assets.example.com/bundle/android-online/v4/part_0.cb', 'size': 1000, 'sha256': h},
                            ],
                        },
                        'deltas': {},
                    },
                    'v12': {
                        'wire_version': '7.3.1.120',
                        'equivalent_versions': [],
                        'root': {
                            'json_url': 'https://assets.example.com/bundle/android-online/v12/manifest.json',
                            'json_size': 2048,
                            'manifest_sha256': h,
                            'parts': [
                                {'url': 'https://assets.example.com/bundle/android-online/v12/part_0.cb', 'size': 2000, 'sha256': h},
                                {'url': 'https://assets.example.com/bundle/android-online/v12/tail_1.cb', 'size': 500, 'sha256': h},
                            ],
                        },
                        'deltas': {
                            '7.3.1.4': {
                                'previous_version': '7.3.1.4',
                                'json_url': 'https://assets.example.com/bundle/android-online/v12/delta_4.json',
                                'json_size': 1900,
                                'manifest_sha256': h,
                                'parts': [
                                    {'url': 'https://assets.example.com/bundle/android-online/v12/delta_4_0.cb', 'size': 300, 'sha256': h},
                                ],
                            },
                        },
                    },
                    'v12.1': {
                        'wire_version': '7.3.1.121',
                        'equivalent_versions': [],
                        'root': {
                            'json_url': 'https://assets.example.com/bundle/android-online/v12.1/manifest.json',
                            'json_size': 2060,
                            'manifest_sha256': h,
                            'parts': [
                                {'url': 'https://assets.example.com/bundle/android-online/v12/part_0.cb', 'size': 2000, 'sha256': h},
                                {'url': 'https://assets.example.com/bundle/android-online/v12.1/tail_1.cb', 'size': 540, 'sha256': h},
                            ],
                        },
                        'deltas': {
                            '7.3.1.120': {
                                'previous_version': '7.3.1.120',
                                'json_url': 'https://assets.example.com/bundle/android-online/v12.1/delta_120.json',
                                'json_size': 2050,
                                'manifest_sha256': h,
                                'parts': [
                                    {'url': 'https://assets.example.com/bundle/android-online/v12.1/delta_120_0.cb', 'size': 40, 'sha256': h},
                                ],
                            },
                            '7.3.1.4': {
                                'previous_version': '7.3.1.4',
                                'json_url': 'https://assets.example.com/bundle/android-online/v12.1/delta_4.json',
                                'json_size': 2055,
                                'manifest_sha256': h,
                                'parts': [
                                    {'url': 'https://assets.example.com/bundle/android-online/v12.1/delta_4_0.cb', 'size': 340, 'sha256': h},
                                ],
                            },
                        },
                    },
                },
            },
            'android-offline': {
                'channels': {'prod': 'off-v1', 'alpha': None},
                'anchors': ['off-v1'],
                'releases': {
                    'off-v1': {
                        'wire_version': '7.3.1.10',
                        'equivalent_versions': [],
                        'root': {
                            'json_url': 'https://assets.example.com/bundle/android-offline/off-v1/manifest.json',
                            'json_size': 1500,
                            'manifest_sha256': h,
                            'parts': [
                                {'url': 'https://assets.example.com/bundle/android-offline/off-v1/part_0.cb', 'size': 9000, 'sha256': h},
                            ],
                        },
                        'deltas': {},
                    },
                },
            },
            'ios-lite': {
                'channels': {'prod': 'v19', 'alpha': None},
                'anchors': ['v19'],
                'releases': {
                    'v19': {
                        'wire_version': '7.3.1.19',
                        'equivalent_versions': [],
                        'root': {
                            'json_url': 'https://api.example.com/dl/7.3.1-ios-lite.json',
                            'json_size': 1047711,
                            'manifest_sha256': h,
                            'parts': [
                                {'url': 'https://api.example.com/dl/ios-7.3.1-lite_0.cb', 'size': 272754531, 'sha256': h},
                                {'url': 'https://api.example.com/dl/ios-7.3.1-lite_1.cb', 'size': 272066215, 'sha256': h},
                            ],
                        },
                        'deltas': {},
                    },
                },
            },
        },
    }


class BundleMatrixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.reg_path = self.root / 'bundle_registry.json'
        self.reg_path.write_text(json.dumps(_sample_registry()), encoding='utf-8')
        BundleMatrixRegistry.clear_cache()
        self.addCleanup(BundleMatrixRegistry.clear_cache)

    def test_validation_rejects_bad_urls_hosts_versions_and_delta_direction(self):
        bad_cases = []
        r1 = _sample_registry()
        r1['tracks']['ios-lite']['releases']['v19']['root']['json_url'] = 'http://api.example.com/dl/7.3.1-ios-lite.json'
        bad_cases.append(('http_not_https', r1))

        r2 = _sample_registry()
        r2['tracks']['ios-lite']['releases']['v19']['root']['json_url'] = 'https://evil.example.org/dl/7.3.1-ios-lite.json'
        bad_cases.append(('unlisted_host', r2))

        r3 = _sample_registry()
        r3['tracks']['android-online']['releases']['v12.1']['wire_version'] = '7.3.1.12.1'
        bad_cases.append(('five_segment_version', r3))

        r4 = _sample_registry()
        r4['tracks']['android-online']['releases']['v12.1']['wire_version'] = '7.3.1.01'
        bad_cases.append(('leading_zero_version', r4))

        r5 = _sample_registry()
        r5['tracks']['android-online']['channels']['prod'] = 'missing-slug'
        bad_cases.append(('missing_channel_target', r5))

        r6 = _sample_registry()
        r6['tracks']['android-online']['releases']['v12']['deltas']['7.3.1.120'] = {
            'previous_version': '7.3.1.120',
            'json_url': 'https://assets.example.com/bundle/android-online/v12/bad.json',
            'json_size': 100,
            'manifest_sha256': 'a' * 64,
            'parts': [{'url': 'https://assets.example.com/bundle/android-online/v12/bad.cb', 'size': 10, 'sha256': 'a' * 64}],
        }
        bad_cases.append(('non_forward_delta', r6))

        for name, candidate in bad_cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    validate_registry_dict(candidate)

    def test_direct_jump_matrix_and_equivalent_versions(self):
        # Fresh installs & legacy 7.1.0.1 get Full Root (1 hop)
        for cur in (None, '', '0.0.0', '7.1.0.1', '7.3.1.2'):
            res = resolve_73_bundle_list(str(self.reg_path), '7.3.1', cur, device_id='normal-dev', headers={})
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0]['contentBundleVersion'], '7.3.1.120')
            self.assertEqual(res[0]['jsonUrl'], 'https://assets.example.com/bundle/android-online/v12/manifest.json')
            self.assertEqual(len(res[0]['bundleParts']), 2)

        # Anchor v4 on prod jumps directly v4 -> v12 (1 delta hop)
        res_v4 = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.4', device_id='normal-dev', headers={})
        self.assertEqual(len(res_v4), 1)
        self.assertEqual(res_v4[0]['contentBundleVersion'], '7.3.1.120')
        self.assertEqual(res_v4[0]['jsonUrl'], 'https://assets.example.com/bundle/android-online/v12/delta_4.json')
        self.assertNotIn('bundleParts', res_v4[0])

        # Alpha device on v4 jumps directly v4 -> v12.1 (1 hop, never v4->v12->v12.1)
        res_a4 = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.4', device_id='alpha-dev-1', headers={})
        self.assertEqual(len(res_a4), 1)
        self.assertEqual(res_a4[0]['contentBundleVersion'], '7.3.1.121')
        self.assertEqual(res_a4[0]['jsonUrl'], 'https://assets.example.com/bundle/android-online/v12.1/delta_4.json')

        # Alpha device on v12 gets tiny micro-delta v12 -> v12.1
        res_a12 = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.120', device_id='alpha-dev-1', headers={})
        self.assertEqual(len(res_a12), 1)
        self.assertEqual(res_a12[0]['bundleSize'], 40)

        # Up-to-date or higher version gets []
        self.assertEqual(resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.120', device_id='normal-dev', headers={}), [])
        self.assertEqual(resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.999', device_id='normal-dev', headers={}), [])

        # Invalid ContentBundle raises 400 NoData
        with self.assertRaises(NoData) as ctx:
            resolve_73_bundle_list(str(self.reg_path), '7.3.1', 'not-a-ver', device_id='normal-dev', headers={})
        self.assertEqual(ctx.exception.status, 400)

        # Equivalent versions (evacuate rollback): healthy v12 (120) downloads 0 bytes when prod is 122
        reg = _sample_registry()
        h = 'b' * 64
        reg['tracks']['android-online']['releases']['v12-rb1'] = {
            'wire_version': '7.3.1.122',
            'equivalent_versions': ['7.3.1.120'],
            'root': reg['tracks']['android-online']['releases']['v12']['root'],
            'deltas': {
                '7.3.1.121': {
                    'previous_version': '7.3.1.121',
                    'json_url': 'https://assets.example.com/bundle/android-online/v12-rb1/rev_121.json',
                    'json_size': 2000,
                    'manifest_sha256': h,
                    'parts': [{'url': 'https://assets.example.com/bundle/android-online/v12-rb1/rev_121_0.cb', 'size': 45, 'sha256': h}],
                },
            },
        }
        reg['tracks']['android-online']['channels']['prod'] = 'v12-rb1'
        self.reg_path.write_text(json.dumps(reg), encoding='utf-8')
        os.utime(self.reg_path, ns=(self.reg_path.stat().st_atime_ns, self.reg_path.stat().st_mtime_ns + 5_000_000))
        self.assertEqual(resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.120', device_id='normal-dev', headers={}), [])
        evac = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '7.3.1.121', device_id='normal-dev', headers={})
        self.assertEqual(len(evac), 1)
        self.assertEqual(evac[0]['contentBundleVersion'], '7.3.1.122')
        self.assertEqual(evac[0]['bundleSize'], 45)

    def test_track_and_channel_detection_security(self):
        # Spoofed Akaine-Channel: alpha ignored when alpha_open_header=False
        res = resolve_73_bundle_list(
            str(self.reg_path), '7.3.1', '7.3.1.120', device_id='stranger',
            headers={'Akaine-Channel': 'alpha'},
        )
        self.assertEqual(res, [])

        # iOS User-Agent auto-routes to ios-lite; alpha=None falls back to prod v19
        ios_res = resolve_73_bundle_list(
            str(self.reg_path), '7.3.1', '0.0.0', device_id='alpha-dev-1',
            headers={'User-Agent': 'Arc-mobile/1210500 CFNetwork/1498.700.2 Darwin/23.6.0'},
        )
        self.assertEqual(ios_res[0]['contentBundleVersion'], '7.3.1.19')
        self.assertIn('ios-7.3.1-lite_0.cb', ios_res[0]['bundleUrl'])

        # Device override routes to android-offline without APK header
        off_res = resolve_73_bundle_list(
            str(self.reg_path), '7.3.1', '0.0.0', device_id='offline-dev-1', headers={},
        )
        self.assertEqual(off_res[0]['contentBundleVersion'], '7.3.1.10')

        # Explicit Akaine-Track header selects android-offline
        hdr_res = resolve_73_bundle_list(
            str(self.reg_path), '7.3.1', '0.0.0', device_id='normal-dev',
            headers={'Akaine-Track': 'android-offline'},
        )
        self.assertEqual(hdr_res[0]['contentBundleVersion'], '7.3.1.10')

        # alpha_open_header=True allows explicit Akaine-Channel: alpha
        self.reg_path.write_text(json.dumps(_sample_registry(alpha_open_header=True)), encoding='utf-8')
        os.utime(self.reg_path, ns=(self.reg_path.stat().st_atime_ns, self.reg_path.stat().st_mtime_ns + 5_000_000))
        open_res = resolve_73_bundle_list(
            str(self.reg_path), '7.3.1', '7.3.1.120', device_id='stranger',
            headers={'Akaine-Channel': 'alpha'},
        )
        self.assertEqual(open_res[0]['contentBundleVersion'], '7.3.1.121')

    def test_hot_reload_and_failsafe_retains_last_good_snapshot(self):
        first = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '0.0.0', device_id='normal-dev', headers={})
        self.assertEqual(first[0]['contentBundleVersion'], '7.3.1.120')

        # Promote prod -> v12.1 atomically (no restart)
        reg = _sample_registry()
        reg['tracks']['android-online']['channels']['prod'] = 'v12.1'
        self.reg_path.write_text(json.dumps(reg), encoding='utf-8')
        os.utime(self.reg_path, ns=(self.reg_path.stat().st_atime_ns, self.reg_path.stat().st_mtime_ns + 10_000_000))
        promoted = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '0.0.0', device_id='normal-dev', headers={})
        self.assertEqual(promoted[0]['contentBundleVersion'], '7.3.1.121')

        # Corrupt registry on disk -> logs error and retains v12.1 snapshot
        self.reg_path.write_text('{bad json', encoding='utf-8')
        os.utime(self.reg_path, ns=(self.reg_path.stat().st_atime_ns, self.reg_path.stat().st_mtime_ns + 20_000_000))
        with self.assertLogs('core.bundle_matrix', level='ERROR'):
            retained = resolve_73_bundle_list(str(self.reg_path), '7.3.1', '0.0.0', device_id='normal-dev', headers={})
        self.assertEqual(retained[0]['contentBundleVersion'], '7.3.1.121')

    def test_flask_route_validate_runtime_and_check_content_integration(self):
        app = Flask(__name__)
        app.register_blueprint(others.bp)
        client = app.test_client()
        with patch.multiple(
            Config,
            CLIENT_7_3_ENABLED=True,
            ALLOW_APPVERSION=['7.3.1'],
            BUNDLE_REGISTRY_PATH=str(self.reg_path),
        ), patch('server.others.Connect'):
            r_ios = client.get('/game/content_bundle', headers={
                'AppVersion': '7.3.1',
                'ContentBundle': '0.0.0',
                'DeviceId': 'd-ios',
                'User-Agent': 'Arc-mobile/1210500 CFNetwork/1498.700.2 Darwin/23.6.0',
            })
            self.assertEqual(r_ios.status_code, 200)
            self.assertEqual(r_ios.headers['Cache-Control'], 'private, no-store')
            self.assertEqual(r_ios.get_json()['value']['orderedResults'][0]['contentBundleVersion'], '7.3.1.19')

            r_alpha = client.get('/game/content_bundle', headers={
                'AppVersion': '7.3.1',
                'ContentBundle': '7.3.1.120',
                'DeviceId': 'alpha-dev-1',
            })
            self.assertEqual(r_alpha.status_code, 200)
            self.assertEqual(r_alpha.get_json()['value']['orderedResults'][0]['contentBundleVersion'], '7.3.1.121')

        # validate_runtime_config accepts BUNDLE_REGISTRY_PATH without legacy single-manifest pin
        matrix_cfg = dict(
            USERNAME='u', PASSWORD='p', SECRET_KEY='s',
            HOST='127.0.0.1', ALLOW_APPVERSION=['7.3.1'],
            CLIENT_7_3_ENABLED=True,
            SET_LINKPLAY_SERVER_AS_SUB_PROCESS=False, LINKPLAY_HOST='',
            CHARACTER_FULL_UNLOCK=False, WORLD_SONG_FULL_UNLOCK=False,
            WORLD_SCENERY_FULL_UNLOCK=False, DYNAMIC_PACKS_FULL_CATALOG=False,
            INSECURE_LOCAL_OAUTH_COMPAT_ENABLED=False,
            ALLOW_SCORE_WITH_NO_SONG=False, DOWNLOAD_FORBID_WHEN_NO_ITEM=True,
            DYNAMIC_PACKS_ENABLED=True, DYNAMIC_PACKS_7_3_NATIVE_ACCEPTED=True,
            DOWNLOAD_LINK_PREFIX_7_3_1='https://api.example.com/download/',
            SONGLIST_7_3_SHA256='a' * 64, SONG_METADATA_7_3_SHA256='b' * 64,
            BUNDLE_REGISTRY_PATH=str(self.reg_path),
            FRESH_INSTALL_APP_BUNDLE_OVERRIDES={},
            BUNDLE_MANIFEST_7_3_SHA256='',
        )
        with patch.multiple(Config, **matrix_cfg):
            validate_runtime_config()
            with patch.object(Config, 'BUNDLE_REGISTRY_PATH', str(self.root / 'missing.json')):
                with self.assertRaises(RuntimeError):
                    validate_runtime_config()

        # FileChecker.check_content_bundle and tools.check_content succeed when bundle_registry.json + history/ sit inside CONTENT_BUNDLE_FOLDER_PATH
        data_dir = self.root / 'data'
        (data_dir / 'bundle/history').mkdir(parents=True, exist_ok=True)
        (data_dir / 'songs').mkdir(parents=True, exist_ok=True)
        (data_dir / 'bundle/bundle_registry.json').write_bytes(self.reg_path.read_bytes())
        (data_dir / 'bundle/history/old.json').write_bytes(self.reg_path.read_bytes())
        bundle_folder = str(data_dir / 'bundle') + '/'
        songs_folder = str(data_dir / 'songs')
        with patch.multiple(
            Config,
            **{
                **matrix_cfg,
                'CONTENT_BUNDLE_FOLDER_PATH': bundle_folder,
                'BUNDLE_REGISTRY_PATH': str(data_dir / 'bundle/bundle_registry.json'),
                'BUNDLE_ASSETSET_PROFILES_ENABLED': False,
            },
        ), patch.object(Constant, 'CONTENT_BUNDLE_FOLDER_PATH', bundle_folder), \
                patch.object(Constant, 'SONG_FILE_FOLDER_PATH', songs_folder), \
                patch('core.download.DownloadList.initialize_cache'), \
                patch('core.client_packs.dynamic_catalog_pack_ids', return_value=['base']), \
                patch('core.download.song_metadata', {}):
            BundleParser().re_init()
            self.assertTrue(FileChecker(logging.getLogger('test_bundle_matrix')).check_content_bundle())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                check_content.main()
            self.assertIn('7.3.1 content ready: 7.3.1.120 (matrix), 1 packs, 0 local song files.', out.getvalue())


if __name__ == '__main__':
    unittest.main()
