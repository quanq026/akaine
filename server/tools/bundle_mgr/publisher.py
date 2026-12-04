"""Pure-stdlib Cloudflare R2 SigV4 uploader, CDN verifier, SQLite device lookup, and atomic SSH sync."""
from __future__ import annotations

from collections.abc import Mapping
import contextlib
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
from urllib.parse import quote, urlsplit
import urllib.error
import urllib.request

from core.bundle_matrix import validate_registry_file

CHUNK_SIZE = 4 * 1024 * 1024
DEFAULT_SSH_USER = 'ubuntu'
DEFAULT_LIGHTSAIL_REGION = 'ap-southeast-1'
DEFAULT_REMOTE_REGISTRY_PATH = '/srv/akaine/repo/server/database/bundle/bundle_registry.json'
DEFAULT_REMOTE_DB_PATH = '/srv/akaine/repo/server/database/arcaea_database.db'


def load_operator_env(env_file: str | Path | None = None) -> dict[str, str]:
    """Load KEY=VALUE pairs from an explicit operator .env file in memory (never logs values)."""
    if not env_file and os.environ.get('AKAINE_NO_DEFAULT_ENV') == '1':
        return {}
    candidate = env_file or os.environ.get('AKAINE_ENV_FILE')
    if not candidate:
        return {}
    p = Path(candidate)
    if not p.is_file():
        if env_file:
            raise FileNotFoundError(f'Env file not found: {p}')
        return {}
    parsed: dict[str, str] = {}
    for raw_line in p.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        parsed[k.strip()] = v.strip().strip('"').strip("'")
    return parsed


# Backwards-compatible alias for operator scripts
load_migration_env = load_operator_env


def _sha256_file_hex(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode('utf-8'), hashlib.sha256).digest()


class S3R2Client:
    """Minimal pure-stdlib AWS SigV4 client for Cloudflare R2 immutable bundle uploads."""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        region: str = 'auto',
    ):
        self.endpoint = endpoint.rstrip('/')
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        parsed = urlsplit(self.endpoint)
        if parsed.scheme != 'https' or not parsed.netloc:
            raise ValueError(f'R2 endpoint must be HTTPS: {endpoint}')
        self.host = parsed.netloc

    def sign_request(
        self,
        method: str,
        bucket: str,
        key: str,
        headers: dict[str, str] | None = None,
        payload_sha256: str = 'UNSIGNED-PAYLOAD',
        now_utc_iso: str | None = None,
    ) -> tuple[str, dict[str, str]]:
        amz_date = now_utc_iso or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        date_stamp = amz_date[:8]
        clean_key = key.lstrip('/')
        encoded_path = '/' + quote(f'{bucket}/{clean_key}', safe='/~-_.')
        url = f'{self.endpoint}{encoded_path}'

        req_headers = {
            'host': self.host,
            'x-amz-content-sha256': payload_sha256,
            'x-amz-date': amz_date,
        }
        for k, v in (headers or {}).items():
            req_headers[k.lower()] = str(v).strip()

        sorted_keys = sorted(req_headers)
        canonical_headers = ''.join(f'{k}:{req_headers[k]}\n' for k in sorted_keys)
        signed_headers = ';'.join(sorted_keys)
        canonical_request = '\n'.join([
            method.upper(),
            encoded_path,
            '',
            canonical_headers,
            signed_headers,
            payload_sha256,
        ])
        scope = f'{date_stamp}/{self.region}/s3/aws4_request'
        string_to_sign = '\n'.join([
            'AWS4-HMAC-SHA256',
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode('utf-8')).hexdigest(),
        ])

        k_date = _hmac_sha256(('AWS4' + self.secret_key).encode('utf-8'), date_stamp)
        k_region = _hmac_sha256(k_date, self.region)
        k_service = _hmac_sha256(k_region, 's3')
        k_signing = _hmac_sha256(k_service, 'aws4_request')
        signature = hmac.new(k_signing, string_to_sign.encode('utf-8'), hashlib.sha256).hexdigest()

        out_headers = {k: v for k, v in req_headers.items() if k != 'host'}
        out_headers['Authorization'] = (
            f'AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, '
            f'SignedHeaders={signed_headers}, Signature={signature}'
        )
        return url, out_headers

    def head_object(self, bucket: str, key: str, timeout: int = 30) -> dict | None:
        empty_hash = hashlib.sha256(b'').hexdigest()
        url, headers = self.sign_request('HEAD', bucket, key, payload_sha256=empty_hash)
        req = urllib.request.Request(url, headers=headers, method='HEAD')
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {
                    'status': resp.status,
                    'content_length': int(resp.headers.get('Content-Length') or 0),
                    'etag': resp.headers.get('ETag', ''),
                }
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            raise

    def put_file(
        self,
        bucket: str,
        key: str,
        local_path: Path,
        content_type: str = 'application/octet-stream',
        timeout: int = 600,
    ) -> dict:
        size = local_path.stat().st_size
        existing = self.head_object(bucket, key)
        if existing is not None and existing['content_length'] == size:
            return {'key': key, 'status': 'skipped-immutable', 'size': size}

        payload_sha = _sha256_file_hex(local_path)
        url, headers = self.sign_request(
            'PUT',
            bucket,
            key,
            headers={'Content-Type': content_type, 'Content-Length': str(size)},
            payload_sha256=payload_sha,
        )
        with local_path.open('rb') as fh:
            req = urllib.request.Request(url, data=fh, headers=headers, method='PUT')
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {'key': key, 'status': resp.status, 'size': size, 'sha256': payload_sha}


def verify_cdn_urls(items: list[tuple[str, int]], timeout: int = 30) -> list[dict]:
    results = []
    for url, expected_size in items:
        req = urllib.request.Request(
            url,
            headers={'Range': 'bytes=0-0', 'User-Agent': 'AkaineBundle/1.0'},
            method='GET',
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            if status not in (200, 206):
                raise RuntimeError(f'CDN check failed ({status}) for {url}')
            cr = resp.headers.get('Content-Range', '')
            if status == 206 and '/' in cr:
                actual_size = int(cr.rsplit('/', 1)[1])
            else:
                actual_size = int(resp.headers.get('Content-Length') or 0)
            if actual_size != expected_size:
                raise RuntimeError(f'CDN size mismatch for {url}: expected {expected_size}, got {actual_size}')
            results.append({'url': url, 'status': status, 'size': actual_size})
    return results


def resolve_user_devices_sqlite(db_path: str | Path, username: str) -> list[str]:
    p = Path(db_path)
    if not p.is_file():
        raise FileNotFoundError(f'SQLite database not found: {p}')
    uri = f'file:{p.as_posix()}?mode=ro'
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
        rows = conn.execute(
            """
            SELECT l.device_id
            FROM login l
            JOIN user u ON u.user_id = l.user_id
            WHERE LOWER(u.name) = LOWER(?)
              AND l.device_id IS NOT NULL
              AND l.device_id != ''
            ORDER BY l.login_time DESC
            """,
            (username,),
        ).fetchall()
    return list(dict.fromkeys(r[0] for r in rows if r and r[0]))


def _tcp_port_open(host: str, port: int, timeout: float = 2.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _lightsail_rpc(
    action: str,
    payload: dict,
    access_key: str,
    secret_key: str,
    region: str = DEFAULT_LIGHTSAIL_REGION,
) -> dict:
    """Pure-stdlib AWS SigV4 JSON 1.1 RPC for optional Lightsail temporary port-22 rules."""
    host = f'lightsail.{region}.amazonaws.com'
    url = f'https://{host}/'
    body = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    amz_date = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    date_stamp = amz_date[:8]
    payload_hash = hashlib.sha256(body).hexdigest()
    target = f'Lightsail_20161128.{action}'
    req_headers = {
        'content-type': 'application/x-amz-json-1.1',
        'host': host,
        'x-amz-date': amz_date,
        'x-amz-target': target,
    }
    sorted_keys = sorted(req_headers)
    canonical_headers = ''.join(f'{k}:{req_headers[k]}\n' for k in sorted_keys)
    signed_headers = ';'.join(sorted_keys)
    canonical_request = '\n'.join(['POST', '/', '', canonical_headers, signed_headers, payload_hash])
    scope = f'{date_stamp}/{region}/lightsail/aws4_request'
    string_to_sign = '\n'.join([
        'AWS4-HMAC-SHA256',
        amz_date,
        scope,
        hashlib.sha256(canonical_request.encode('utf-8')).hexdigest(),
    ])
    k_date = _hmac_sha256(('AWS4' + secret_key).encode('utf-8'), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, 'lightsail')
    k_signing = _hmac_sha256(k_service, 'aws4_request')
    signature = hmac.new(k_signing, string_to_sign.encode('utf-8'), hashlib.sha256).hexdigest()

    headers = {
        'Content-Type': 'application/x-amz-json-1.1',
        'X-Amz-Date': amz_date,
        'X-Amz-Target': target,
        'Authorization': (
            f'AWS4-HMAC-SHA256 Credential={access_key}/{scope}, '
            f'SignedHeaders={signed_headers}, Signature={signature}'
        ),
    }
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode('utf-8') or '{}')


@contextlib.contextmanager
def _ssh_session_target(
    ssh_config: Mapping[str, str] | None = None,
    env_file: str | Path | None = None,
):
    """Resolve SSH command from CLI flags, env vars, or an explicit operator env file."""
    cfg = dict(ssh_config or {})
    env_map = load_operator_env(env_file)

    user = (
        cfg.get('user')
        or os.environ.get('AKAINE_SSH_USER')
        or env_map.get('AKAINE_SSH_USER')
        or DEFAULT_SSH_USER
    )
    key = (
        cfg.get('key')
        or os.environ.get('AKAINE_SSH_KEY')
        or env_map.get('AKAINE_SSH_KEY', '')
    )
    port = int(
        cfg.get('port')
        or os.environ.get('AKAINE_SSH_PORT')
        or env_map.get('AKAINE_SSH_PORT')
        or '22'
    )
    host = (
        cfg.get('host')
        or os.environ.get('AKAINE_SSH_HOST')
        or env_map.get('AKAINE_SSH_HOST')
        or os.environ.get('SSH_HOST')
        or env_map.get('SSH_HOST', '')
    )
    tailscale_host = os.environ.get('AKAINE_TAILSCALE_HOST') or env_map.get('AKAINE_TAILSCALE_HOST', '')
    if not host and tailscale_host and _tcp_port_open(tailscale_host, port):
        host = tailscale_host

    if not host:
        raise ValueError(
            'SSH host is not configured. Pass --ssh-host or set AKAINE_SSH_HOST (or AKAINE_TAILSCALE_HOST).'
        )

    opened_cidr = None
    ls_instance = os.environ.get('AKAINE_LIGHTSAIL_INSTANCE') or env_map.get('AKAINE_LIGHTSAIL_INSTANCE', '')
    ls_region = (
        os.environ.get('AKAINE_LIGHTSAIL_REGION')
        or env_map.get('AKAINE_LIGHTSAIL_REGION')
        or DEFAULT_LIGHTSAIL_REGION
    )
    ls_ak = (
        os.environ.get('AKAINE_LIGHTSAIL_ACCESS_KEY_ID')
        or env_map.get('AKAINE_LIGHTSAIL_ACCESS_KEY_ID')
        or os.environ.get('AWS_ACCESS_KEY_ID')
        or env_map.get('AWS_ACCESS_KEY_ID', '')
    )
    ls_sk = (
        os.environ.get('AKAINE_LIGHTSAIL_SECRET_ACCESS_KEY')
        or env_map.get('AKAINE_LIGHTSAIL_SECRET_ACCESS_KEY')
        or os.environ.get('AWS_SECRET_ACCESS_KEY')
        or env_map.get('AWS_SECRET_ACCESS_KEY', '')
    )

    if ls_instance and ls_ak and ls_sk and not _tcp_port_open(host, port):
        with urllib.request.urlopen('https://checkip.amazonaws.com', timeout=8) as r:
            my_ip = r.read().decode('ascii').strip()
        opened_cidr = f'{my_ip}/32'
        _lightsail_rpc(
            'OpenInstancePublicPorts',
            {
                'instanceName': ls_instance,
                'portInfo': {'fromPort': port, 'toPort': port, 'protocol': 'tcp', 'cidrs': [opened_cidr]},
            },
            ls_ak,
            ls_sk,
            region=ls_region,
        )

    cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', '-p', str(port)]
    if key:
        cmd.extend(['-i', key])
    cmd.append(f'{user}@{host}')
    try:
        yield cmd
    finally:
        if opened_cidr and ls_instance and ls_ak and ls_sk:
            try:
                _lightsail_rpc(
                    'CloseInstancePublicPorts',
                    {
                        'instanceName': ls_instance,
                        'portInfo': {'fromPort': port, 'toPort': port, 'protocol': 'tcp', 'cidrs': [opened_cidr]},
                    },
                    ls_ak,
                    ls_sk,
                    region=ls_region,
                )
            except Exception:
                pass


def ssh_push_registry(
    local_registry_path: Path,
    remote_registry_path: str = DEFAULT_REMOTE_REGISTRY_PATH,
    ssh_config: Mapping[str, str] | None = None,
    env_file: str | Path | None = None,
) -> dict:
    validate_registry_file(local_registry_path)
    payload = local_registry_path.read_bytes()
    remote_script = (
        "python3 -c \""
        "import json, os, shutil, sys, time; "
        "from pathlib import Path; "
        "dest = Path(sys.argv[1]); "
        "dest.parent.mkdir(parents=True, exist_ok=True); "
        "raw = sys.stdin.buffer.read(); "
        "json.loads(raw); "
        "hist = dest.parent / 'history'; hist.mkdir(exist_ok=True); "
        "dest.is_file() and shutil.copy2(dest, hist / f'{int(time.time())}-push.json'); "
        "tmp = dest.with_name(f'.{dest.name}.tmp.{os.getpid()}'); "
        "fh = tmp.open('wb'); fh.write(raw); fh.flush(); os.fsync(fh.fileno()); fh.close(); "
        "os.replace(tmp, dest); "
        "print('OK', len(raw))\" "
        f"'{remote_registry_path}'"
    )
    with _ssh_session_target(ssh_config, env_file=env_file) as base_cmd:
        proc = subprocess.run(base_cmd + [remote_script], input=payload, capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f'SSH registry push failed: {proc.stderr.decode(errors="replace").strip()}')
    return {'remote_path': remote_registry_path, 'bytes': len(payload), 'stdout': proc.stdout.decode().strip()}


def ssh_resolve_user_devices(
    username: str,
    remote_db_path: str = DEFAULT_REMOTE_DB_PATH,
    ssh_config: Mapping[str, str] | None = None,
    env_file: str | Path | None = None,
) -> list[str]:
    remote_script = (
        "python3 -c \""
        "import contextlib, json, sqlite3, sys; "
        "uri = f'file:{sys.argv[1]}?mode=ro'; "
        "with contextlib.closing(sqlite3.connect(uri, uri=True)) as c: "
        "  rows = c.execute('SELECT l.device_id FROM login l JOIN user u ON u.user_id = l.user_id "
        "WHERE LOWER(u.name) = LOWER(?) AND l.device_id IS NOT NULL AND l.device_id != \\\"\\\" "
        "ORDER BY l.login_time DESC', (sys.argv[2],)).fetchall(); "
        "print(json.dumps(list(dict.fromkeys(r[0] for r in rows if r and r[0]))))\" "
        f"'{remote_db_path}' '{username}'"
    )
    with _ssh_session_target(ssh_config, env_file=env_file) as base_cmd:
        proc = subprocess.run(base_cmd + [remote_script], capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f'SSH user device lookup failed: {proc.stderr.decode(errors="replace").strip()}')
    return json.loads(proc.stdout.decode('utf-8'))
