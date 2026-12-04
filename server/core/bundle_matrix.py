"""O(1) Content Bundle Matrix router and fail-safe hot-reloading registry for 7.3.1."""
from __future__ import annotations

from collections.abc import Mapping
import json
import logging
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from core.error import NoData

logger = logging.getLogger(__name__)

WIRE_VERSION_RE = re.compile(r'^7\.3\.1\.[1-9][0-9]{0,8}$')
CLIENT_VERSION_RE = re.compile(r'^[0-9]{1,9}(?:\.[0-9]{1,9}){2,3}$')
SHA256_HEX_RE = re.compile(r'^[0-9a-f]{64}$')
PRINTABLE_ASCII_RE = re.compile(r'^[\x20-\x7e]{1,256}$')


def parse_version(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split('.'))


def is_valid_73_wire_version(value: str) -> bool:
    return isinstance(value, str) and WIRE_VERSION_RE.fullmatch(value) is not None


def _validate_https_url(url: str, allowed_hosts: set[str], label: str) -> None:
    if not isinstance(url, str) or not url or any(ch.isspace() for ch in url):
        raise ValueError(f'Invalid URL for {label}')
    parsed = urlsplit(url)
    if (
        parsed.scheme != 'https'
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f'Bundle URL must be clean HTTPS for {label}: {url}')
    if parsed.hostname.lower() not in allowed_hosts:
        raise ValueError(f'Bundle URL host not in allowed_cdn_hosts for {label}: {parsed.hostname}')


def _validate_artifact(artifact: dict, allowed_hosts: set[str], label: str) -> None:
    if not isinstance(artifact, dict):
        raise ValueError(f'Artifact must be an object: {label}')
    _validate_https_url(artifact.get('json_url'), allowed_hosts, f'{label}.json_url')
    json_size = artifact.get('json_size')
    if type(json_size) is not int or json_size <= 0:
        raise ValueError(f'Invalid json_size for {label}')
    m_sha = artifact.get('manifest_sha256')
    if not isinstance(m_sha, str) or SHA256_HEX_RE.fullmatch(m_sha) is None:
        raise ValueError(f'Invalid manifest_sha256 for {label}')
    parts = artifact.get('parts')
    if not isinstance(parts, list) or not parts:
        raise ValueError(f'Artifact parts must be a non-empty list: {label}')
    for idx, part in enumerate(parts):
        if not isinstance(part, dict):
            raise ValueError(f'Part {idx} must be an object: {label}')
        _validate_https_url(part.get('url'), allowed_hosts, f'{label}.parts[{idx}].url')
        size = part.get('size')
        if type(size) is not int or size <= 0:
            raise ValueError(f'Invalid part size for {label}.parts[{idx}]')
        p_sha = part.get('sha256')
        if not isinstance(p_sha, str) or SHA256_HEX_RE.fullmatch(p_sha) is None:
            raise ValueError(f'Invalid part sha256 for {label}.parts[{idx}]')


def validate_registry_dict(data: dict) -> dict:
    """Validate bundle_registry.json structure and return an indexed copy."""
    if not isinstance(data, dict):
        raise ValueError('Bundle registry must be a JSON object')
    if data.get('schema_version') != 1:
        raise ValueError('Unsupported bundle registry schema_version')
    if data.get('app_version') != '7.3.1':
        raise ValueError('Bundle registry app_version must be 7.3.1')

    raw_hosts = data.get('allowed_cdn_hosts')
    if not isinstance(raw_hosts, list) or not raw_hosts or any(
        not isinstance(h, str) or not h.strip() or any(c.isspace() for c in h)
        for h in raw_hosts
    ):
        raise ValueError('allowed_cdn_hosts must be a non-empty list of hostnames')
    allowed_hosts = {h.lower() for h in raw_hosts}

    alpha_open_header = data.get('alpha_open_header', False)
    if not isinstance(alpha_open_header, bool):
        raise ValueError('alpha_open_header must be a boolean')

    raw_alpha_devices = data.get('alpha_devices', [])
    if not isinstance(raw_alpha_devices, list) or any(
        not isinstance(d, str) or PRINTABLE_ASCII_RE.fullmatch(d) is None
        for d in raw_alpha_devices
    ):
        raise ValueError('alpha_devices must be a list of printable device IDs')

    tracks = data.get('tracks')
    if not isinstance(tracks, dict) or not tracks:
        raise ValueError('tracks must be a non-empty object')

    raw_overrides = data.get('device_track_overrides', {})
    if not isinstance(raw_overrides, dict):
        raise ValueError('device_track_overrides must be an object')
    for dev, tname in raw_overrides.items():
        if (
            not isinstance(dev, str)
            or PRINTABLE_ASCII_RE.fullmatch(dev) is None
            or tname not in tracks
        ):
            raise ValueError(f'Invalid device_track_overrides entry: {dev} -> {tname}')

    indexed_tracks = {}
    for track_name, track in tracks.items():
        if not isinstance(track_name, str) or not track_name or not isinstance(track, dict):
            raise ValueError(f'Invalid track definition: {track_name}')
        releases = track.get('releases')
        if not isinstance(releases, dict) or not releases:
            raise ValueError(f'Track {track_name} must define at least one release')
        channels = track.get('channels')
        if not isinstance(channels, dict) or 'prod' not in channels:
            raise ValueError(f'Track {track_name} must define channels.prod')
        prod_slug = channels.get('prod')
        if not isinstance(prod_slug, str) or prod_slug not in releases:
            raise ValueError(f'Track {track_name} channels.prod points to missing release: {prod_slug}')
        alpha_slug = channels.get('alpha')
        if alpha_slug is not None and (not isinstance(alpha_slug, str) or alpha_slug not in releases):
            raise ValueError(f'Track {track_name} channels.alpha points to missing release: {alpha_slug}')

        anchors = track.get('anchors', [])
        if not isinstance(anchors, list) or any(
            not isinstance(a, str) or a not in releases for a in anchors
        ):
            raise ValueError(f'Track {track_name} has invalid anchors')

        seen_wires = set()
        indexed_releases = {}
        for slug, rel in releases.items():
            if not isinstance(slug, str) or not slug or not isinstance(rel, dict):
                raise ValueError(f'Invalid release entry {track_name}/{slug}')
            wire = rel.get('wire_version')
            if not is_valid_73_wire_version(wire):
                raise ValueError(f'Invalid 7.3.1 wire_version for {track_name}/{slug}: {wire}')
            if wire in seen_wires:
                raise ValueError(f'Duplicate wire_version {wire} on track {track_name}')
            seen_wires.add(wire)
            wire_tuple = parse_version(wire)

            equiv = rel.get('equivalent_versions', [])
            if not isinstance(equiv, list) or any(not is_valid_73_wire_version(v) for v in equiv):
                raise ValueError(f'Invalid equivalent_versions for {track_name}/{slug}')

            _validate_artifact(rel.get('root'), allowed_hosts, f'{track_name}/{slug}.root')

            deltas = rel.get('deltas', {})
            if not isinstance(deltas, dict):
                raise ValueError(f'deltas must be an object for {track_name}/{slug}')
            for from_ver, delta in deltas.items():
                if not is_valid_73_wire_version(from_ver):
                    raise ValueError(f'Invalid delta key {from_ver} on {track_name}/{slug}')
                if parse_version(from_ver) >= wire_tuple:
                    raise ValueError(f'Delta {from_ver} -> {wire} must move strictly forward')
                if not isinstance(delta, dict) or delta.get('previous_version') != from_ver:
                    raise ValueError(f'Delta previous_version mismatch for {track_name}/{slug} [{from_ver}]')
                _validate_artifact(delta, allowed_hosts, f'{track_name}/{slug}.deltas[{from_ver}]')

            indexed_releases[slug] = {
                **rel,
                '_wire_tuple': wire_tuple,
                '_equivalent_set': frozenset(equiv),
            }

        indexed_tracks[track_name] = {
            **track,
            'releases': indexed_releases,
        }

    return {
        **data,
        '_allowed_hosts': frozenset(allowed_hosts),
        '_alpha_devices_set': frozenset(raw_alpha_devices),
        '_device_track_overrides': dict(raw_overrides),
        'tracks': indexed_tracks,
    }


def validate_registry_file(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f'Bundle registry file not found: {p}')
    raw = p.read_bytes()
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('Bundle registry exceeds 16 MiB size limit')
    return validate_registry_dict(json.loads(raw))


class BundleMatrixRegistry:
    """mtime_ns + size hot-reloading cache with last-known-good fail-safe."""

    _cache: dict[str, tuple[tuple[int, int], dict]] = {}

    @classmethod
    def clear_cache(cls) -> None:
        cls._cache.clear()

    @classmethod
    def load(cls, registry_path: str | Path) -> dict:
        key = str(Path(registry_path).resolve())
        cached = cls._cache.get(key)
        try:
            st = os.stat(key)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError as exc:
            if cached is not None:
                logger.error('Failed to stat bundle registry %s (%s); retaining last known-good snapshot', key, exc)
                return cached[1]
            raise NoData('Bundle registry is unavailable.', status=503) from exc

        if cached is not None and cached[0] == stamp:
            return cached[1]

        try:
            parsed = validate_registry_file(key)
        except Exception as exc:
            if cached is not None:
                logger.error('Failed to hot-reload bundle registry %s (%s); retaining last known-good snapshot', key, exc)
                return cached[1]
            raise NoData('Bundle registry configuration is invalid.', status=503) from exc

        cls._cache[key] = (stamp, parsed)
        return parsed


def _header_get(headers: Mapping | None, name: str) -> str:
    if not headers:
        return ''
    if name in headers:
        return str(headers.get(name) or '').strip()
    lower = name.lower()
    for k, v in headers.items():
        if isinstance(k, str) and k.lower() == lower:
            return str(v or '').strip()
    return ''


def select_track_and_channel(
    registry: dict,
    device_id: str | None,
    headers: Mapping | None,
) -> tuple[str, str]:
    tracks = registry['tracks']
    explicit_track = _header_get(headers, 'Akaine-Track')
    if explicit_track and explicit_track in tracks:
        track_name = explicit_track
    elif device_id and device_id in registry['_device_track_overrides']:
        track_name = registry['_device_track_overrides'][device_id]
    else:
        platform = _header_get(headers, 'Platform').lower()
        ua = _header_get(headers, 'User-Agent')
        is_ios = platform == 'ios' or 'Arc-mobile/' in ua or 'CFNetwork/' in ua
        if is_ios and 'ios-lite' in tracks:
            track_name = 'ios-lite'
        elif 'android-online' in tracks:
            track_name = 'android-online'
        else:
            track_name = next(iter(tracks))

    track = tracks[track_name]
    alpha_target = track['channels'].get('alpha')
    is_alpha_device = bool(device_id and device_id in registry['_alpha_devices_set'])
    is_alpha_header = bool(
        registry.get('alpha_open_header') and _header_get(headers, 'Akaine-Channel') == 'alpha'
    )
    if alpha_target is not None and (is_alpha_device or is_alpha_header):
        channel_name = 'alpha'
    else:
        channel_name = 'prod'
    return track_name, channel_name


def serialize_artifact(app_version: str, wire_version: str, artifact: dict) -> dict:
    parts = artifact['parts']
    total_size = sum(p['size'] for p in parts)
    result = {
        'appVersion': app_version,
        'contentBundleVersion': wire_version,
        'jsonSize': artifact['json_size'],
        'bundleSize': total_size,
        'jsonUrl': artifact['json_url'],
        'bundleUrl': parts[0]['url'],
    }
    if len(parts) > 1:
        result['bundleParts'] = [
            {
                'url': p['url'],
                'size': p['size'],
                'bundleUrl': p['url'],
                'bundleSize': p['size'],
            }
            for p in parts
        ]
    return result


def resolve_73_bundle_list(
    registry_path: str | Path,
    app_version: str,
    bundle_version: str | None,
    device_id: str | None = None,
    headers: Mapping | None = None,
) -> list[dict]:
    current = bundle_version or '0.0.0'
    if not isinstance(current, str) or CLIENT_VERSION_RE.fullmatch(current) is None:
        raise NoData('Invalid content bundle version.', status=400)

    registry = BundleMatrixRegistry.load(registry_path)
    track_name, channel_name = select_track_and_channel(registry, device_id, headers)
    track = registry['tracks'][track_name]
    target_slug = track['channels'][channel_name]
    release = track['releases'][target_slug]
    target_wire = release['wire_version']

    if current == target_wire or current in release['_equivalent_set']:
        return []
    if current.startswith('7.3.1.') and parse_version(current) >= release['_wire_tuple']:
        return []

    deltas = release.get('deltas', {})
    if current != '0.0.0' and current in deltas:
        return [serialize_artifact(app_version, target_wire, deltas[current])]
    return [serialize_artifact(app_version, target_wire, release['root'])]
