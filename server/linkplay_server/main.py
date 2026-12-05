from __future__ import annotations

import hashlib
import hmac
import logging
import socket
import socketserver
import threading
import time
from json import dumps, loads

from .aes import decrypt, encrypt
try:
    from .config import Config
except ModuleNotFoundError:
    from .defaults import Config
from .store import Store, TCPRouter, clear_player, clear_room, memory_clean
from .udp_class import bi
from .udp_parser import CommandParser

logging.basicConfig(
    format='[%(asctime)s] %(levelname)s in %(module)s: %(message)s',
    level=logging.INFO,
)


def _tcp_aes_key() -> bytes:
    return hashlib.sha256(Config.TCP_SECRET_KEY.encode('utf-8')).digest()[:16]


MAX_TCP_BODY = min(int(getattr(Config, 'TCP_MAX_LENGTH', 65536)), 65536)


def _read_exact(stream, length: int) -> bytes:
    if length == 0:
        return b''
    chunks = []
    remaining = length
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b''.join(chunks)


class TokenBucketLimiter:
    '''Bounded-cardinality in-memory token bucket limiter (O(max_keys) RAM).'''

    def __init__(self, rate: float, burst: float, max_keys: int = 4096) -> None:
        self.rate = float(rate)
        self.burst = float(burst)
        self.max_keys = int(max_keys)
        self._buckets = {}  # key -> [tokens, last_monotonic]
        self._lock = threading.Lock()

    def allow(self, key) -> bool:
        now = time.monotonic()
        with self._lock:
            entry = self._buckets.get(key)
            if entry is None:
                if len(self._buckets) >= self.max_keys:
                    self._evict(now)
                self._buckets[key] = [self.burst - 1.0, now]
                return True

            tokens, last = entry
            elapsed = max(0.0, now - last)
            tokens = min(self.burst, tokens + elapsed * self.rate)
            if tokens < 1.0:
                entry[0] = tokens
                entry[1] = now
                return False
            entry[0] = tokens - 1.0
            entry[1] = now
            return True

    def _evict(self, now: float) -> None:
        stale_cutoff = now - 60.0
        stale = [k for k, (_, last) in self._buckets.items() if last < stale_cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) >= self.max_keys:
            # Drop oldest 25% keys to keep eviction amortized O(1)
            drop_count = max(1, self.max_keys // 4)
            oldest = sorted(self._buckets.items(), key=lambda item: item[1][1])[:drop_count]
            for k, _ in oldest:
                self._buckets.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


_token_limiter = TokenBucketLimiter(
    rate=getattr(Config, 'UDP_TOKEN_RATE_LIMIT', 60),
    burst=getattr(Config, 'UDP_TOKEN_RATE_BURST', 120),
    max_keys=getattr(Config, 'MAX_TOKENS', 1024) * 2,
)
_ip_invalid_limiter = TokenBucketLimiter(
    rate=getattr(Config, 'UDP_IP_INVALID_RATE_LIMIT', 20),
    burst=getattr(Config, 'UDP_IP_INVALID_RATE_BURST', 40),
    max_keys=getattr(Config, 'MAX_RATE_LIMIT_IPS', 4096),
)


class HardenedUDPServer(socketserver.UDPServer):
    allow_reuse_address = True
    max_packet_size = 2048

    def server_bind(self):
        super().server_bind()
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2 * 1024 * 1024)
        except OSError:
            pass


class HardenedTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class UDP_handler(socketserver.BaseRequestHandler):
    def handle(self):
        client_msg, server = self.request
        msg_len = len(client_msg)
        min_len = getattr(Config, 'UDP_MIN_PACKET_LENGTH', 52)
        max_len = getattr(Config, 'UDP_MAX_PACKET_LENGTH', 1400)
        if msg_len < min_len or msg_len > max_len:
            return None

        client_ip = self.client_address[0]
        token_bytes = client_msg[:8]
        iv = client_msg[8:20]
        tag = client_msg[20:36]
        ciphertext = client_msg[36:]
        token_int = bi(token_bytes)

        with Store.lock:
            user = Store.link_play_data.get(token_int)
            if user is None:
                _ip_invalid_limiter.allow(client_ip)
                return None

            if not _token_limiter.allow(token_int):
                return None

            key = user['key']
            try:
                plaintext = decrypt(key, b'', iv, ciphertext, tag)
            except Exception:
                _ip_invalid_limiter.allow(client_ip)
                return None

            room = user['room']
            player_index = user['player_index']
            try:
                commands = CommandParser(room, player_index).get_commands(plaintext)
            except Exception as e:
                if _ip_invalid_limiter.allow(client_ip):
                    logging.warning(f'UDP parse error from {client_ip}: {e}')
                return None

            if room.players[player_index].player_id == 0:
                clear_player(token_int)
                if room.player_num == 0:
                    clear_room(room)
                commands = [cmd for cmd in commands if len(cmd) > 2 and cmd[2] == 0x12]

        for cmd in commands:
            out_iv, out_ciphertext, out_tag = encrypt(key, cmd, b'')
            try:
                server.sendto(token_bytes + out_iv + out_tag + out_ciphertext, self.client_address)
            except OSError:
                break


class TCP_handler(socketserver.StreamRequestHandler):

    def handle(self):
        try:
            self.request.settimeout(10.0)
            auth_secret = Config.AUTHENTICATION
            tcp_secret = Config.TCP_SECRET_KEY
            if not auth_secret or not tcp_secret:
                self.wfile.write(b'No authentication')
                return None

            auth_expected = auth_secret.encode('utf-8')
            auth_bytes = _read_exact(self.rfile, len(auth_expected))
            if len(auth_bytes) != len(auth_expected) or not hmac.compare_digest(
                auth_bytes, auth_expected
            ):
                self.wfile.write(b'No authentication')
                logging.warning(f'TCP-{self.client_address[0]}-No authentication')
                return None

            len_bytes = _read_exact(self.rfile, 8)
            if len(len_bytes) != 8:
                return None
            cipher_len = int.from_bytes(len_bytes, byteorder='little')
            max_tcp_body = min(int(getattr(Config, 'TCP_MAX_LENGTH', 65536)), 65536)
            if cipher_len < 0 or cipher_len > max_tcp_body:
                self.wfile.write(b'Body too long')
                logging.warning(f'TCP-{self.client_address[0]}-Body too long')
                return None

            iv = _read_exact(self.rfile, 12)
            tag = _read_exact(self.rfile, 16)
            ciphertext = _read_exact(self.rfile, cipher_len)
            if len(iv) != 12 or len(tag) != 16 or len(ciphertext) != cipher_len:
                return None

            aes_key = _tcp_aes_key()
            self.data = decrypt(aes_key, b'', iv, ciphertext, tag)
            message = self.data.decode('utf-8')
            data = loads(message)
        except Exception as e:
            logging.warning(f'TCP request error from {self.client_address[0]}: {e}')
            return None

        if Config.DEBUG:
            logging.info(f'TCP-From-{self.client_address[0]}-{message}')

        r = TCPRouter(data).handle()
        try:
            r_json = dumps(r)
            if Config.DEBUG:
                logging.info(f'TCP-To-{self.client_address[0]}-{r_json}')
            out_iv, out_ciphertext, out_tag = encrypt(aes_key, r_json.encode('utf-8'), b'')
            payload = len(out_ciphertext).to_bytes(
                8, byteorder='little') + out_iv + out_tag + out_ciphertext
        except Exception as e:
            logging.error(e)
            return None
        self.wfile.write(payload)


def _memory_janitor(stop_event: threading.Event) -> None:
    interval = max(5, int(getattr(Config, 'CLEAN_INTERVAL', 60)))
    while not stop_event.wait(interval):
        try:
            memory_clean()
        except Exception as e:
            logging.error(f'Memory janitor error: {e}')


def link_play(
    ip: str = None,
    udp_port: int = None,
    tcp_port: int = None,
    udp_ip: str = None,
):
    if len(Config.AUTHENTICATION) < 32 or len(Config.TCP_SECRET_KEY) < 32:
        raise RuntimeError(
            'Refusing to start Link Play server: LINKPLAY_AUTHENTICATION and '
            'LINKPLAY_TCP_SECRET_KEY must each be at least 32 characters.'
        )

    tcp_host = Config.HOST if ip is None else ip
    udp_host = getattr(Config, 'UDP_HOST', '0.0.0.0') if udp_ip is None else udp_ip
    udp_port = Config.UDP_PORT if udp_port is None else int(udp_port)
    tcp_port = Config.TCP_PORT if tcp_port is None else int(tcp_port)

    udp_server = HardenedUDPServer((udp_host, udp_port), UDP_handler)
    tcp_server = HardenedTCPServer((tcp_host, tcp_port), TCP_handler)
    stop_event = threading.Event()

    logging.info(
        f'Link Play server listening: TCP {tcp_host}:{tcp_port}, UDP {udp_host}:{udp_port}'
    )

    threads = [
        threading.Thread(target=udp_server.serve_forever, name='linkplay-udp', daemon=True),
        threading.Thread(target=tcp_server.serve_forever, name='linkplay-tcp', daemon=True),
        threading.Thread(target=_memory_janitor, args=(stop_event,), name='linkplay-janitor', daemon=True),
    ]
    for t in threads:
        t.start()
    try:
        for t in threads[:2]:
            t.join()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        udp_server.shutdown()
        tcp_server.shutdown()
        udp_server.server_close()
        tcp_server.server_close()
