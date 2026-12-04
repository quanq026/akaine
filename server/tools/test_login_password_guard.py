"""Execute actual User/UserLogin classes against disposable SQLite sessions."""
import ast
import base64
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from core.password_hash import hash_password as hash_user_password, verify_password as verify_user_password

SOURCE = Path(__file__).resolve().parents[1] / 'core/user.py'


class AuthError(Exception):
    pass


def login_classes(source, *, device_limit=1, auto_ban=False):
    nodes = [node for node in ast.parse(source).body
             if isinstance(node, ast.ClassDef) and node.name in ('User', 'UserLogin')]
    namespace = {'hashlib': hashlib, 'base64': base64, 'time': SimpleNamespace(time=lambda: 1234),
                 'hash_user_password': hash_user_password, 'verify_user_password': verify_user_password,
                 'urandom': Mock(return_value=b'f' * 32), 'ArcLimiter': lambda *unused: SimpleNamespace(hit=lambda name: True),
                 'Config': SimpleNamespace(GAME_LOGIN_RATE_LIMIT='fixture', GAME_LOGIN_IP_RATE_LIMIT='fixture',
                     LOGIN_DEVICE_NUMBER_LIMIT=device_limit,
                     ALLOW_LOGIN_SAME_DEVICE=False, ALLOW_BAN_MULTIDEVICE_USER_AUTO=auto_ban),
                 'Constant': SimpleNamespace(BAN_TIME=(1, 2)),
                 'NoAccess': AuthError, 'NoData': AuthError, 'RateLimit': AuthError, 'UserBan': AuthError}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace['UserLogin'], namespace['urandom']


class PasswordGuardTests(unittest.TestCase):
    def exercise(self, source, password):
        cls, random_bytes = login_classes(source)
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('CREATE TABLE user(user_id,name,password,ban_flag); '
                             'CREATE TABLE login(access_token,user_id,login_time,ip,login_device); '
                             "INSERT INTO login VALUES('retained-fixture-session',7,123,'fixture','same-device');")
            db.execute('INSERT INTO user VALUES(7,?,?,NULL)',
                       ('FixtureUser', hashlib.sha256(b'synthetic9').hexdigest()))
            db.commit()
            before = list(db.iterdump())
            actor = cls(db.cursor())
            check_device = Mock(wraps=actor._check_device)
            actor._check_device = check_device
            if password != 'synthetic9':
                with self.assertRaisesRegex(AuthError, 'Wrong password'):
                    actor.login('FixtureUser', password, 'same-device', 'fixture')
                self.assertIsNone(actor.token)
                random_bytes.assert_not_called()
                check_device.assert_not_called()
                self.assertEqual(list(db.iterdump()), before)
                self.assertFalse(db.in_transaction)
            else:
                actor.login('FixtureUser', password, 'same-device', 'fixture')
                self.assertIsNotNone(actor.token)
                random_bytes.assert_called_once_with(32)
                check_device.assert_called_once_with(['same-device'])
                self.assertEqual(db.execute('SELECT COUNT(*) FROM login').fetchone()[0], 1)
                self.assertEqual(db.execute('SELECT access_token FROM login').fetchone()[0], actor.token)
                upgraded = db.execute('SELECT password FROM user WHERE user_id=7').fetchone()[0]
                self.assertTrue(upgraded.startswith('scrypt$'))
                self.assertEqual(verify_user_password(password, upgraded), (True, False))

    def test_wrong_password_preserves_existing_session_and_has_no_session_side_effects(self):
        self.exercise(SOURCE.read_bytes(), 'incorrect9')

    def test_correct_password_preserves_normal_session_replacement(self):
        self.exercise(SOURCE.read_bytes(), 'synthetic9')

    def test_unlimited_devices_keep_other_sessions_and_replace_same_device(self):
        cls, random_bytes = login_classes(SOURCE.read_bytes(), device_limit=0, auto_ban=True)
        random_bytes.side_effect = [b'a' * 32, b'b' * 32, b'r' * 32]
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('CREATE TABLE user(user_id,name,password,ban_flag); '
                             'CREATE TABLE login(access_token,user_id,login_time,ip,login_device);')
            db.execute('INSERT INTO user VALUES(7,?,?,NULL)',
                       ('FixtureUser', hashlib.sha256(b'synthetic9').hexdigest()))
            sessions = []
            for device in ('registering-device', 'emulator', 'emulator'):
                actor = cls(db.cursor())
                actor.login('FixtureUser', 'synthetic9', device, 'fixture')
                sessions.append(actor.token)
            self.assertEqual(dict(db.execute('SELECT login_device,access_token FROM login')),
                             {'registering-device': sessions[0], 'emulator': sessions[2]})
            self.assertEqual(db.execute('SELECT ban_flag FROM user').fetchone(), (None,))

    def test_historical_disabled_guard_is_caught_by_negative_fixture(self):
        source = SOURCE.read_bytes().replace(b'if not valid:', b'if False and not valid:')
        with self.assertRaises(AssertionError):
            self.exercise(source, 'incorrect9')


if __name__ == '__main__':
    unittest.main()
