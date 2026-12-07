from __future__ import annotations

import logging
import re

from flask import Blueprint, request

from core.config_manager import Config
from core.error import ArcError, RateLimit
from core.limiter import ArcLimiter
from core.linkplay import MatchStore, Player, RemoteMultiPlayer, Room
from core.notification import RoomInviteNotification
from core.sql import Connect

from .auth import auth_required
from .func import arc_try, success_return

bp = Blueprint('multiplayer', __name__, url_prefix='/multiplayer')

_room_action_limiter = ArcLimiter('20/minute', 'linkplay_room_action')
_room_poll_limiter = ArcLimiter('60/minute', 'linkplay_room_poll')
_chat_send_limiter = ArcLimiter('45/minute', 'linkplay_chat_send')
_chat_poll_limiter = ArcLimiter('180/minute', 'linkplay_chat_poll')
_chat_ip_limiter = ArcLimiter('60/minute', 'linkplay_chat_ip')

_ROOM_CODE_RE = re.compile(r'^[A-Za-z0-9]{6}$')
_SHARE_TOKEN_RE = re.compile(r'^[A-Za-z0-9]{10}$')


def _require_linkplay_enabled() -> None:
    if not Config.LINKPLAY_HOST:
        raise ArcError('The link play server is unavailable.', 151, status=404)


def _check_rate_limit(limiter: ArcLimiter, user_id: int) -> None:
    if not limiter.hit(str(user_id)):
        raise RateLimit('Too many Link Play requests.', status=429)


def _require_json_dict() -> dict:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ArcError('Invalid JSON payload.', status=400)
    return payload


def _require_song_map(payload: dict) -> dict:
    song_map = payload.get('clientSongMap')
    if not isinstance(song_map, dict):
        raise ArcError('Missing or invalid clientSongMap.', status=400)
    return song_map


def _validate_room_code(room_code: str) -> str:
    if not isinstance(room_code, str) or not _ROOM_CODE_RE.fullmatch(room_code):
        raise ArcError('Invalid room code.', 1202, status=400)
    return room_code.upper()


def _validate_share_token(share_token) -> str:
    if not isinstance(share_token, str) or not _SHARE_TOKEN_RE.fullmatch(share_token):
        raise ArcError('Invalid shareToken.', status=400)
    return share_token


def _display_endpoint() -> str:
    return request.host.split(':')[0] if Config.LINKPLAY_DISPLAY_HOST == '' else Config.LINKPLAY_DISPLAY_HOST


def _client_ip() -> str:
    return request.remote_addr or 'unknown'


def _parse_chat_token(payload: dict) -> int:
    raw_token = payload.get('token')
    try:
        token = int(raw_token)
    except (TypeError, ValueError) as e:
        raise ArcError('Invalid token.', 108, status=400) from e
    if not (1 <= token < (1 << 63)):
        raise ArcError('Invalid token.', 108, status=400)
    return token


def _parse_chat_since(payload: dict) -> int:
    raw_since = payload.get('since', 0)
    try:
        return max(0, int(raw_since))
    except (TypeError, ValueError) as e:
        raise ArcError('Invalid since.', status=400) from e


@bp.route('/me/room/create', methods=['POST'])
@auth_required(request)
@arc_try
def room_create(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_action_limiter, user_id)
    request_payload = _require_json_dict()
    song_map = _require_song_map(request_payload)

    with Connect() as c:
        logging.info(
            'ROOM_CREATE_REQUEST: protocolVersion=%s clientSongMap_entries=%s',
            request_payload.get('protocolVersion'),
            len(song_map))
        x = RemoteMultiPlayer()
        user = Player(c, user_id)
        user.get_song_unlock(song_map)
        x.create_room(user)
        r = x.to_dict()
        r['endPoint'] = _display_endpoint()
        r['port'] = int(Config.LINKPLAY_UDP_PORT)
        logging.info(
            'ROOM_CREATE_RESPONSE: roomCode=%s roomId=%s playerId=%s unlockBytes=%s endPoint=%s port=%s',
            r.get('roomCode'),
            r.get('roomId'),
            r.get('playerId'),
            len(x.room.song_unlock),
            r.get('endPoint'),
            r.get('port'))
        return success_return(r)


@bp.route('/me/room/join/<room_code>', methods=['POST'])
@auth_required(request)
@arc_try
def room_join(user_id, room_code):
    _require_linkplay_enabled()
    _check_rate_limit(_room_action_limiter, user_id)
    room_code = _validate_room_code(room_code)
    payload = _require_json_dict()
    song_map = _require_song_map(payload)

    with Connect() as c:
        x = RemoteMultiPlayer()
        user = Player(c, user_id)
        user.get_song_unlock(song_map)
        room = Room()
        room.room_code = room_code
        x.join_room(room, user)
        r = x.to_dict()
        r['endPoint'] = _display_endpoint()
        r['port'] = int(Config.LINKPLAY_UDP_PORT)
        return success_return(r)


@bp.route('/me/update', methods=['POST'])
@auth_required(request)
@arc_try
def multiplayer_update(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_poll_limiter, user_id)
    payload = _require_json_dict()
    raw_token = payload.get('token')
    try:
        token = int(raw_token)
    except (TypeError, ValueError) as e:
        raise ArcError('Invalid token.', status=400) from e
    if not (1 <= token < (1 << 64)):
        raise ArcError('Invalid token.', status=400)

    with Connect() as c:
        x = RemoteMultiPlayer()
        user = Player(c, user_id)
        user.token = token
        x.update_room(user)
        r = x.to_dict()
        r['endPoint'] = _display_endpoint()
        r['port'] = int(Config.LINKPLAY_UDP_PORT)
        return success_return(r)


@bp.route('/me/room/<room_code>/invite', methods=['POST'])
@auth_required(request)
@arc_try
def room_invite(user_id, room_code):
    _require_linkplay_enabled()
    _check_rate_limit(_room_action_limiter, user_id)
    room_code = _validate_room_code(room_code)

    other_user_id = request.form.get('to', type=int)
    if other_user_id is None or other_user_id <= 0 or other_user_id == user_id:
        raise ArcError('Invalid invite target.', status=400)

    x = RemoteMultiPlayer()
    share_token = x.select_room(room_code=room_code)['share_token']

    with Connect(in_memory=True) as c_m:
        with Connect() as c:
            sender = Player(c, user_id)
            sender.select_user_about_link_play()
            n = RoomInviteNotification.from_sender(
                sender, Player(c, other_user_id), share_token, c_m)
            n.insert()

    return success_return({})


@bp.route('/me/room/status', methods=['POST'])
@auth_required(request)
@arc_try
def room_status(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_poll_limiter, user_id)
    share_token = _validate_share_token(request.form.get('shareToken', type=str))

    x = RemoteMultiPlayer()
    room_code = x.select_room(share_token=share_token)['room_code']

    return success_return({
        'roomId': room_code,
    })


@bp.route('/me/matchmaking/join/', methods=['POST'])
@auth_required(request)
@arc_try
def matchmaking_join(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_action_limiter, user_id)
    payload = _require_json_dict()
    song_map = _require_song_map(payload)

    with Connect() as c:
        user = Player(None, user_id)
        user.get_song_unlock(song_map)

        x = MatchStore(c)
        x.init_player(user)
        r = x.match(user_id)

        if r is None:
            return success_return({
                'userId': user_id,
                'status': 2,
            })

        r['endPoint'] = _display_endpoint()
        r['port'] = int(Config.LINKPLAY_UDP_PORT)
        return success_return(r)


@bp.route('/me/matchmaking/status/', methods=['POST'])
@auth_required(request)
@arc_try
def matchmaking_status(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_poll_limiter, user_id)

    with Connect() as c:
        r = MatchStore(c).match(user_id)
        if r is None:
            return success_return({
                'userId': user_id,
                'status': 0,
            })

        r['endPoint'] = _display_endpoint()
        r['port'] = int(Config.LINKPLAY_UDP_PORT)
        return success_return(r)


@bp.route('/me/matchmaking/leave/', methods=['POST'])
@auth_required(request)
@arc_try
def matchmaking_leave(user_id):
    _require_linkplay_enabled()
    _check_rate_limit(_room_poll_limiter, user_id)

    MatchStore().clear_player(user_id)

    return success_return({})


@bp.route('/chat/send', methods=['POST'])
@arc_try
def chat_send():
    _require_linkplay_enabled()
    if not _chat_ip_limiter.hit(_client_ip()):
        raise RateLimit('Too many Link Play chat requests.', status=429)
    payload = _require_json_dict()
    token = _parse_chat_token(payload)
    since = _parse_chat_since(payload)
    text = payload.get('text')
    if not isinstance(text, str):
        raise ArcError('Invalid chat message.', 1298, status=400)
    if not _chat_send_limiter.hit(str(token)):
        raise RateLimit('Too many Link Play chat messages.', status=429)

    data = RemoteMultiPlayer().chat_send(token, text, since)
    return success_return(data)


@bp.route('/chat/poll', methods=['POST'])
@arc_try
def chat_poll():
    _require_linkplay_enabled()
    payload = _require_json_dict()
    try:
        token = _parse_chat_token(payload)
    except ArcError:
        _chat_ip_limiter.hit(_client_ip())
        raise
    since = _parse_chat_since(payload)
    if not _chat_poll_limiter.hit(str(token)):
        raise RateLimit('Too many Link Play chat polls.', status=429)

    try:
        data = RemoteMultiPlayer().chat_poll(token, since)
    except ArcError as e:
        if e.error_code == 108 and not _chat_ip_limiter.hit(_client_ip()):
            raise RateLimit('Too many Link Play chat requests.', status=429) from e
        raise
    return success_return(data)
