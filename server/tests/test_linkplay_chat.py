from __future__ import annotations

import socket
import sys
import threading
import time
import unittest
from base64 import b64encode
from pathlib import Path
from unittest.mock import patch

from flask import Flask

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

try:
    from linkplay_server.config import Config as LPConfig
except ModuleNotFoundError:
    from linkplay_server.defaults import Config as LPConfig
from linkplay_server.main import HardenedTCPServer, TCP_handler
from linkplay_server.store import Store, TCPRouter, clear_room, sanitize_chat_text
from core.config_manager import Config as MainConfig
from server import multiplayer


def _reset_store() -> None:
    with Store.lock:
        Store.link_play_data.clear()
        Store.room_id_dict.clear()
        Store.room_code_dict.clear()
        Store.player_dict.clear()
        Store.share_token_dict.clear()
    TCPRouter.clean_timer = 0


def _unlock_b64() -> str:
    buf = bytearray(LPConfig.LINK_PLAY_UNLOCK_LENGTH)
    buf[0] = 0xFF
    return b64encode(bytes(buf)).decode('utf-8')


class TestLinkPlayChat(unittest.TestCase):
    def setUp(self) -> None:
        _reset_store()
        self._orig_lp_auth = LPConfig.AUTHENTICATION
        self._orig_lp_secret = LPConfig.TCP_SECRET_KEY
        LPConfig.AUTHENTICATION = 'c' * 64
        LPConfig.TCP_SECRET_KEY = 'd' * 64

        self.tcp_server = HardenedTCPServer(('127.0.0.1', 0), TCP_handler)
        self.tcp_port = self.tcp_server.server_address[1]
        self.tcp_thread = threading.Thread(target=self.tcp_server.serve_forever, daemon=True)
        self.tcp_thread.start()

        self.enterContext(patch.multiple(
            MainConfig,
            LINKPLAY_HOST='127.0.0.1',
            LINKPLAY_TCP_PORT=self.tcp_port,
            LINKPLAY_AUTHENTICATION=LPConfig.AUTHENTICATION,
            LINKPLAY_TCP_SECRET_KEY=LPConfig.TCP_SECRET_KEY,
            SET_LINKPLAY_SERVER_AS_SUB_PROCESS=False,
        ))
        self.app = Flask(__name__)
        self.app.register_blueprint(multiplayer.bp)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tcp_server.shutdown()
        self.tcp_server.server_close()
        self.tcp_thread.join(timeout=2.0)
        _reset_store()
        LPConfig.AUTHENTICATION = self._orig_lp_auth
        LPConfig.TCP_SECRET_KEY = self._orig_lp_secret

    def _create_and_join(self) -> tuple[dict, dict]:
        created = TCPRouter({
            'endpoint': 'create_room',
            'data': {'name': 'HostVN', 'song_unlock': _unlock_b64()},
        }).handle()
        self.assertEqual(created['code'], 0)
        joined = TCPRouter({
            'endpoint': 'join_room',
            'data': {
                'name': 'GuestVN',
                'song_unlock': _unlock_b64(),
                'room_code': created['data']['room_code'],
            },
        }).handle()
        self.assertEqual(joined['code'], 0)
        return created['data'], joined['data']

    def test_sanitize_chat_text(self) -> None:
        self.assertEqual(
            sanitize_chat_text('  chơi\t bài\nGrievous\x00Lady\x7f nhé   ae!  '),
            'chơi bài GrievousLady nhé ae!',
        )
        self.assertEqual(sanitize_chat_text('   \n\t\x00\x1f  '), '')
        self.assertEqual(sanitize_chat_text('a' * 80), 'a' * 80)
        self.assertEqual(sanitize_chat_text('a' * 81), '')
        self.assertEqual(sanitize_chat_text(None), '')
        self.assertEqual(sanitize_chat_text(123), '')

    def test_vietnamese_send_poll_incremental_and_zero_sqlite(self) -> None:
        host, guest = self._create_and_join()
        with patch('server.multiplayer.Connect', side_effect=AssertionError('SQLite must not open')):
            resp1 = self.client.post('/multiplayer/chat/send', json={
                'token': str(host['token']),
                'text': 'chơi bài Grievous Lady nhé ae!',
                'since': 0,
            })
            self.assertEqual(resp1.status_code, 200)
            body1 = resp1.get_json()
            self.assertTrue(body1['success'])
            val1 = body1['value']
            self.assertEqual(val1['roomCode'], host['room_code'])
            self.assertEqual(val1['seq'], 1)
            self.assertEqual(len(val1['messages']), 1)
            msg1 = val1['messages'][0]
            self.assertEqual(msg1['seq'], 1)
            self.assertEqual(msg1['playerIndex'], 0)
            self.assertEqual(msg1['playerId'], str(host['player_id']))
            self.assertEqual(msg1['name'], 'HostVN')
            self.assertEqual(msg1['text'], 'chơi bài Grievous Lady nhé ae!')
            self.assertIsInstance(msg1['ts'], int)

            # Guest polls since 0 -> receives seq 1
            poll_g0 = self.client.post('/multiplayer/chat/poll', json={
                'token': str(guest['token']),
                'since': 0,
            })
            self.assertEqual(poll_g0.status_code, 200)
            self.assertEqual(len(poll_g0.get_json()['value']['messages']), 1)

            # Guest polls since 1 -> empty delta
            poll_g1 = self.client.post('/multiplayer/chat/poll', json={
                'token': str(guest['token']),
                'since': 1,
            })
            self.assertEqual(poll_g1.status_code, 200)
            self.assertEqual(poll_g1.get_json()['value']['messages'], [])
            self.assertEqual(poll_g1.get_json()['value']['seq'], 1)

            # Guest replies -> seq 2; host polls since 1 -> only seq 2
            resp2 = self.client.post('/multiplayer/chat/send', json={
                'token': str(guest['token']),
                'text': 'Ok luôn, chọn FTR đi!',
                'since': 1,
            })
            self.assertEqual(resp2.status_code, 200)
            val2 = resp2.get_json()['value']
            self.assertEqual(val2['seq'], 2)
            self.assertEqual(len(val2['messages']), 1)
            self.assertEqual(val2['messages'][0]['playerIndex'], 1)
            self.assertEqual(val2['messages'][0]['text'], 'Ok luôn, chọn FTR đi!')

    def test_validation_cooldown_invalid_token_and_ring_buffer(self) -> None:
        host, guest = self._create_and_join()
        with patch('server.multiplayer.Connect', side_effect=AssertionError('SQLite must not open')):
            # Invalid token -> 108
            bad_tok = self.client.post('/multiplayer/chat/poll', json={
                'token': '999999999999',
                'since': 0,
            })
            self.assertEqual(bad_tok.status_code, 400)
            self.assertEqual(bad_tok.get_json()['error_code'], 108)

            # Empty / control-only / >80 chars -> 1298
            for bad_text in ('', '   \x00\n\t  ', 'x' * 81):
                r = self.client.post('/multiplayer/chat/send', json={
                    'token': str(host['token']),
                    'text': bad_text,
                    'since': 0,
                })
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.get_json()['error_code'], 1298)

            # 80-char exact boundary passes
            ok80 = self.client.post('/multiplayer/chat/send', json={
                'token': str(host['token']),
                'text': 'ă' * 80,
                'since': 0,
            })
            self.assertEqual(ok80.status_code, 200)
            self.assertEqual(ok80.get_json()['value']['messages'][0]['text'], 'ă' * 80)

            # Immediate second send within 0.6s -> 1299
            spam = self.client.post('/multiplayer/chat/send', json={
                'token': str(host['token']),
                'text': 'too fast',
                'since': 0,
            })
            self.assertEqual(spam.status_code, 400)
            self.assertEqual(spam.get_json()['error_code'], 1299)

            # Ring buffer max 32 stored, max 20 returned
            room = Store.link_play_data[host['token']]['room']
            for i in range(40):
                room.chat_last_send.clear()
                res = TCPRouter({
                    'endpoint': 'chat_send',
                    'data': {'token': host['token'], 'text': f'msg {i}', 'since': 0},
                }).handle()
                self.assertEqual(res['code'], 0)
            self.assertEqual(len(room.chat_messages), 32)
            polled = TCPRouter({
                'endpoint': 'chat_poll',
                'data': {'token': guest['token'], 'since': 0},
            }).handle()
            self.assertEqual(polled['code'], 0)
            self.assertEqual(len(polled['data']['messages']), 20)
            self.assertEqual(polled['data']['messages'][-1]['text'], 'msg 39')

            # Room cleanup frees chat state & invalidates token
            clear_room(room)
            self.assertEqual(room.chat_messages, [])
            after_clean = TCPRouter({
                'endpoint': 'chat_poll',
                'data': {'token': host['token'], 'since': 0},
            }).handle()
            self.assertEqual(after_clean['code'], 108)


if __name__ == '__main__':
    unittest.main()
