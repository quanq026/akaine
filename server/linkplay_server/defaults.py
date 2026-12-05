from __future__ import annotations

import os


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, '').strip()
    if not raw:
        return default
    return int(raw)


class Config:
    '''
        Default env-driven Link Play server configuration (no hardcoded secrets).
        Used automatically when local gitignored linkplay_server/config.py is absent.
    '''

    # Control TCP binds strictly to loopback by default; UDP binds separately.
    HOST = os.environ.get('LINKPLAY_HOST', '127.0.0.1').strip() or '127.0.0.1'
    UDP_HOST = os.environ.get('LINKPLAY_UDP_HOST', '0.0.0.0').strip() or '0.0.0.0'
    UDP_PORT = _env_int('LINKPLAY_UDP_PORT', 10900)
    TCP_PORT = _env_int('LINKPLAY_TCP_PORT', 10901)
    AUTHENTICATION = os.environ.get('LINKPLAY_AUTHENTICATION', '')
    TCP_SECRET_KEY = os.environ.get('LINKPLAY_TCP_SECRET_KEY', '')

    DEBUG = os.environ.get('LINKPLAY_DEBUG', '').strip().lower() in ('1', 'true', 'yes')

    TCP_MAX_LENGTH = 65536
    UDP_MIN_PACKET_LENGTH = 52
    UDP_MAX_PACKET_LENGTH = 1400

    # Unit: milliseconds (converted to microseconds inside memory_clean)
    TIME_LIMIT = 3600000
    # Unit: seconds
    CLEAN_INTERVAL = 60

    COMMAND_INTERVAL = 1000000

    PLAYER_PRE_TIMEOUT = 3000000
    PLAYER_TIMEOUT = 15000000

    LINK_PLAY_UNLOCK_LENGTH = 1024

    # Anti-DoS & memory safety caps
    MAX_ROOMS = 256
    MAX_TOKENS = 1024
    MAX_COMMAND_QUEUE = 128
    MAX_COMMANDS_PER_PACKET = 16
    MAX_EXTRA_COMMAND_QUEUE = 24

    UDP_TOKEN_RATE_LIMIT = 60
    UDP_TOKEN_RATE_BURST = 120
    UDP_IP_INVALID_RATE_LIMIT = 20
    UDP_IP_INVALID_RATE_BURST = 40
    MAX_RATE_LIMIT_IPS = 4096

    COUNTDOWN_SONG_READY = 4 * 1000000
    COUNTDOWN_SONG_START = 6 * 1000000

    # Timed mode countdowns (microseconds)
    COUNTDOWN_MATCHING = 15 * 1000000
    COUNTDOWN_SELECT_SONG = 45 * 1000000
    COUNTDOWN_SELECT_DIFFICULTY = 45 * 1000000
    COUNTDOWN_RESULT = 60 * 1000000
