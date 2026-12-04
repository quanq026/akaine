"""Bundle Matrix Builder: Tail-Partition Reuse, Direct-Jump Deltas, -1013 Validator & Instant Rollback."""
from __future__ import annotations

import base64
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.parse import urlsplit

from core.bundle_matrix import (
    BundleMatrixRegistry,
    WIRE_VERSION_RE,
    is_valid_73_wire_version,
    parse_version,
    resolve_73_bundle_list,
    validate_registry_dict,
)
from . import (
    CATALOGUE_PATHS,
    DEFAULT_ALLOWED_CDN_HOSTS,
    DEFAULT_DELTA_CUTOFF,
    DEFAULT_PART_LIMIT,
)
from .crypto_keys import compute_catalogue_tags, verify_catalogue_tags

CHUNK_SIZE = 4 * 1024 * 1024


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _sha256_file_hex(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _sha256_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode('ascii')


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.tmp.{os.getpid()}.{time.time_ns()}')
    with tmp.open('wb') as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def atomic_write_json(path: Path, data: dict) -> None:
    payload = (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    atomic_write_bytes(path, payload)


def archive_registry_history(registry_path: Path, action: str) -> Path | None:
    if not registry_path.is_file():
        return None
    hist_dir = registry_path.parent / 'history'
    hist_dir.mkdir(parents=True, exist_ok=True)
    safe_action = re.sub(r'[^A-Za-z0-9._-]+', '-', action).strip('-') or 'update'
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    dest = hist_dir / f'{stamp}-{safe_action}.json'
    suffix = 1
    while dest.exists():
        dest = hist_dir / f'{stamp}-{safe_action}-{suffix}.json'
        suffix += 1
    shutil.copy2(registry_path, dest)
    return dest


def load_or_init_registry(
    workspace: Path,
    allowed_cdn_hosts: Iterable[str] | None = None,
) -> tuple[Path, dict]:
    workspace.mkdir(parents=True, exist_ok=True)
    reg_path = workspace / 'bundle_registry.json'
    if reg_path.is_file():
        data = json.loads(reg_path.read_text(encoding='utf-8'))
    else:
        hosts = list(dict.fromkeys(allowed_cdn_hosts or DEFAULT_ALLOWED_CDN_HOSTS))
        data = {
            'schema_version': 1,
            'app_version': '7.3.1',
            'updated_at': _utc_now_iso(),
            'updated_by': 'akaine-bundle',
            'allowed_cdn_hosts': hosts,
            'alpha_open_header': False,
            'alpha_devices': [],
            'device_track_overrides': {},
            'tracks': {},
        }
    return reg_path, data


def save_validated_registry(reg_path: Path, data: dict, action: str) -> dict:
    data['updated_at'] = _utc_now_iso()
    data.setdefault('updated_by', 'akaine-bundle')
    validate_registry_dict(data)
    archive_registry_history(reg_path, action)
    atomic_write_json(reg_path, data)
    return data


def _ensure_host_allowed(registry: dict, url: str) -> None:
    host = (urlsplit(url).hostname or '').lower()
    if not host:
        raise ValueError(f'Invalid HTTPS URL: {url}')
    existing = [h.lower() for h in registry.get('allowed_cdn_hosts', [])]
    if host not in existing:
        registry.setdefault('allowed_cdn_hosts', []).append(host)


def allocate_wire_version(existing_wires: Iterable[str], label: str) -> str:
    max_n = 0
    for w in existing_wires:
        if is_valid_73_wire_version(w):
            max_n = max(max_n, int(w.split('.')[3]))

    major_match = re.fullmatch(r'v?([1-9][0-9]*)', label.strip())
    minor_match = re.fullmatch(r'v?([1-9][0-9]*)\.([0-9]+)', label.strip())
    if major_match:
        candidate = int(major_match.group(1)) * 10
        n = candidate if candidate > max_n else ((max_n // 10) + 1) * 10
    elif minor_match:
        major_num = int(minor_match.group(1))
        minor_num = int(minor_match.group(2))
        candidate = major_num * 10 + minor_num if minor_num < 10 else max_n + 1
        n = candidate if candidate > max_n else max_n + 1
    else:
        n = max_n + 1

    wire = f'7.3.1.{n}'
    if not WIRE_VERSION_RE.fullmatch(wire):
        raise ValueError(f'Allocated wire version out of range: {wire}')
    return wire


def _read_slice_from_part(part_path: Path, byte_offset: int, length: int) -> bytes:
    with part_path.open('rb') as fh:
        fh.seek(byte_offset)
        data = fh.read(length)
    if len(data) != length:
        raise ValueError(f'Short read in {part_path} at {byte_offset} (expected {length}, got {len(data)})')
    return data


def read_file_from_tree_index(tree_index: dict, rel_path: str) -> bytes:
    entry = tree_index['files'][rel_path]
    part = tree_index['parts'][entry['part_index']]
    return _read_slice_from_part(Path(part['local_cb_path']), entry['byte_offset'], entry['length'])


def _detect_bundle_files(bundle_dir: Path, manifest_name: str | None, cb_prefix: str | None) -> tuple[Path, list[Path]]:
    if manifest_name:
        mpath = bundle_dir / manifest_name
        if not mpath.is_file():
            raise FileNotFoundError(f'Manifest not found: {mpath}')
    else:
        candidates = []
        for p in sorted(bundle_dir.glob('*.json')):
            if p.name in ('tree_index.json', 'BUILD_REPORT.json', 'build-report.json', 'ready-manifest.json'):
                continue
            try:
                probe = json.loads(p.read_text(encoding='utf-8'))
            except Exception:
                continue
            if isinstance(probe, dict) and 'applicationVersionNumber' in probe and 'pathToHash' in probe:
                candidates.append(p)
        if len(candidates) != 1:
            raise ValueError(
                f'Expected exactly 1 bundle manifest .json in {bundle_dir}, found {[p.name for p in candidates]}'
            )
        mpath = candidates[0]

    manifest = json.loads(mpath.read_text(encoding='utf-8'))
    total_parts = int(manifest.get('totalPartitions') or 0)
    if total_parts <= 0:
        raise ValueError(f'Invalid totalPartitions in {mpath}')

    prefix = cb_prefix
    if not prefix:
        stem = mpath.stem
        if (bundle_dir / f'{stem}_0.cb').is_file():
            prefix = stem
        else:
            zeros = sorted(bundle_dir.glob('*_0.cb'))
            if len(zeros) != 1:
                raise ValueError(f'Unable to auto-detect .cb prefix in {bundle_dir}; pass --cb-prefix')
            prefix = zeros[0].name[:-len('_0.cb')]

    parts = []
    for idx in range(total_parts):
        part_path = bundle_dir / f'{prefix}_{idx}.cb'
        if not part_path.is_file():
            raise FileNotFoundError(f'Missing bundle partition: {part_path}')
        parts.append(part_path)
    return mpath, parts


def import_existing_bundle(
    workspace: str | Path,
    track: str,
    label: str,
    bundle_dir: str | Path,
    cdn_base_url: str,
    manifest_name: str | None = None,
    cb_prefix: str | None = None,
    hmac_key: bytes | None = None,
    set_channel: str | None = 'prod',
    add_anchor: bool = True,
    allowed_cdn_hosts: Iterable[str] | None = None,
) -> dict:
    ws = Path(workspace)
    bdir = Path(bundle_dir).resolve()
    mpath, part_paths = _detect_bundle_files(bdir, manifest_name, cb_prefix)
    manifest = json.loads(mpath.read_text(encoding='utf-8'))

    wire_version = manifest.get('versionNumber')
    if not is_valid_73_wire_version(wire_version):
        raise ValueError(f'Invalid 7.3.1 wire version in {mpath}: {wire_version}')
    if manifest.get('previousVersionNumber') is not None:
        raise ValueError(f'import-existing requires a Full Root manifest (previousVersionNumber=null): {mpath}')

    cdn_prefix = cdn_base_url.rstrip('/')
    part_sizes = [p.stat().st_size for p in part_paths]
    parts_meta = []
    for idx, p in enumerate(part_paths):
        parts_meta.append({
            'index': idx,
            'local_cb_path': str(p),
            'url': f'{cdn_prefix}/{p.name}',
            'size': part_sizes[idx],
            'sha256': _sha256_file_hex(p),
        })

    files_index = {}
    for entry in manifest.get('added', []):
        rel = entry['path']
        p_idx = int(entry['partIndex'])
        offset = int(entry['byteOffset'])
        length = int(entry['length'])
        digest = entry['sha256HashBase64Encoded']
        if p_idx < 0 or p_idx >= len(part_paths) or offset < 0 or offset + length > part_sizes[p_idx]:
            raise ValueError(f'Out-of-bounds entry in {mpath}: {rel} (part {p_idx}, {offset}+{length})')
        files_index[rel] = {
            'sha256_b64': digest,
            'length': length,
            'part_index': p_idx,
            'byte_offset': offset,
        }

    # Verify catalogue files hash + optional HMAC-SHA256
    cat_bytes = {}
    for cat in CATALOGUE_PATHS:
        if cat not in files_index:
            raise ValueError(f'Manifest {mpath} is missing catalogue file: {cat}')
        info = files_index[cat]
        raw = _read_slice_from_part(part_paths[info['part_index']], info['byte_offset'], info['length'])
        if _sha256_b64(raw) != info['sha256_b64']:
            raise ValueError(f'Catalogue SHA-256 mismatch in {mpath}: {cat}')
        cat_bytes[cat] = raw

    hmac_verified = False
    if hmac_key is not None:
        if not verify_catalogue_tags(cat_bytes, manifest.get('pathToDetails', {}), hmac_key):
            raise ValueError(f'Catalogue HMAC-SHA256 verification FAILED for {mpath}')
        hmac_verified = True

    rel_dir = ws / track / label
    rel_dir.mkdir(parents=True, exist_ok=True)
    tree_index = {
        'schema_version': 1,
        'track': track,
        'label': label,
        'wire_version': wire_version,
        'manifest_path': str(mpath),
        'parts': parts_meta,
        'files': files_index,
    }
    atomic_write_json(rel_dir / 'tree_index.json', tree_index)

    reg_path, reg = load_or_init_registry(ws, allowed_cdn_hosts=allowed_cdn_hosts)
    json_url = f'{cdn_prefix}/{mpath.name}'
    _ensure_host_allowed(reg, json_url)
    for pm in parts_meta:
        _ensure_host_allowed(reg, pm['url'])

    track_obj = reg['tracks'].setdefault(track, {
        'channels': {'prod': label, 'alpha': None},
        'anchors': [],
        'releases': {},
    })
    track_obj['releases'][label] = {
        'wire_version': wire_version,
        'equivalent_versions': [],
        'root': {
            'json_url': json_url,
            'json_size': mpath.stat().st_size,
            'manifest_sha256': _sha256_file_hex(mpath),
            'parts': [{'url': pm['url'], 'size': pm['size'], 'sha256': pm['sha256']} for pm in parts_meta],
        },
        'deltas': {},
    }
    if set_channel in ('prod', 'alpha'):
        track_obj['channels'][set_channel] = label
    elif not track_obj['channels'].get('prod'):
        track_obj['channels']['prod'] = label
    if add_anchor and label not in track_obj['anchors']:
        track_obj['anchors'].append(label)

    save_validated_registry(reg_path, reg, action=f'import-{track}-{label}')
    return {
        'track': track,
        'label': label,
        'wire_version': wire_version,
        'file_count': len(files_index),
        'part_count': len(parts_meta),
        'total_bytes': sum(part_sizes),
        'hmac_verified': hmac_verified,
        'registry_path': str(reg_path),
    }


def apply_remote_dl_mode(
    songlist_bytes: bytes,
    mode: str = 'keep',
    offline_packs: list[str] | None = None,
) -> bytes:
    if mode == 'keep':
        return songlist_bytes
    doc = json.loads(songlist_bytes.decode('utf-8'))
    songs = doc.get('songs', [])
    if mode == 'online':
        for s in songs:
            s['remote_dl'] = (s.get('set') != 'base')
    elif mode == 'offline':
        allow_all = not offline_packs or 'all' in offline_packs
        pack_set = set(offline_packs or [])
        for s in songs:
            if allow_all or s.get('set') in pack_set:
                s['remote_dl'] = False
    else:
        raise ValueError(f'Unsupported remote_dl mode: {mode}')
    return json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def validate_ios_lite_gate(
    file_readers: Mapping[str, Callable[[], bytes]],
    songlist_bytes: bytes,
) -> None:
    doc = json.loads(songlist_bytes.decode('utf-8'))
    offline_ids = {
        s['id']
        for s in doc.get('songs', [])
        if isinstance(s, dict) and s.get('id') and not s.get('remote_dl', False)
    }
    for rel_path, reader in file_readers.items():
        if not rel_path.startswith('songs/') or not rel_path.endswith('.aff'):
            continue
        parts = rel_path.split('/')
        if len(parts) >= 3 and parts[1] in offline_ids:
            head = reader()[:4]
            if head == b'AKFC':
                raise ValueError(f'ios-lite gate rejected AKFC chart on offline song: {rel_path}')


def validate_manifest_no_1013(
    manifest: dict,
    part_paths: list[Path],
    base_tree_hashes: Mapping[str, str] | None,
    target_tree_hashes: Mapping[str, str],
    hmac_key: bytes,
    target_catalogue_bytes: Mapping[str, bytes],
) -> None:
    if manifest.get('applicationVersionNumber') != '7.3.1':
        raise ValueError('Manifest applicationVersionNumber must be 7.3.1')
    wire = manifest.get('versionNumber')
    if not is_valid_73_wire_version(wire):
        raise ValueError(f'Invalid 7.3.1 wire versionNumber: {wire}')
    if int(manifest.get('totalPartitions', 0)) != len(part_paths):
        raise ValueError('Manifest totalPartitions does not match partition file count')

    is_delta = manifest.get('previousVersionNumber') is not None
    if is_delta and not is_valid_73_wire_version(manifest['previousVersionNumber']):
        raise ValueError(f"Invalid previousVersionNumber: {manifest['previousVersionNumber']}")

    part_sizes = [p.stat().st_size for p in part_paths]
    expected_offsets = [0] * len(part_paths)
    added_paths = {}
    for entry in manifest.get('added', []):
        rel = entry['path']
        p_idx = int(entry['partIndex'])
        offset = int(entry['byteOffset'])
        length = int(entry['length'])
        digest = entry['sha256HashBase64Encoded']
        if p_idx < 0 or p_idx >= len(part_paths):
            raise ValueError(f'Invalid partIndex {p_idx} for {rel}')
        if offset != expected_offsets[p_idx]:
            raise ValueError(f'Non-contiguous byteOffset for {rel}: got {offset}, expected {expected_offsets[p_idx]}')
        if offset + length > part_sizes[p_idx]:
            raise ValueError(f'Entry exceeds part size for {rel}')
        raw = _read_slice_from_part(part_paths[p_idx], offset, length)
        if _sha256_b64(raw) != digest:
            raise ValueError(f'Byte SHA-256 mismatch in part {p_idx} for {rel}')
        expected_offsets[p_idx] = offset + length
        added_paths[rel] = digest

    for p_idx, total_used in enumerate(expected_offsets):
        if total_used != part_sizes[p_idx]:
            raise ValueError(f'Part {p_idx} has trailing unreferenced bytes ({total_used} != {part_sizes[p_idx]})')

    removed = manifest.get('removed', [])
    if any(r in added_paths for r in removed):
        raise ValueError('removed overlaps with added')

    sim_state = dict(base_tree_hashes or {}) if is_delta else {}
    for r in removed:
        if is_delta and r not in sim_state:
            raise ValueError(f'Delta removes path absent from base: {r}')
        sim_state.pop(r, None)
    sim_state.update(added_paths)

    if manifest.get('pathToHash') != dict(target_tree_hashes):
        raise ValueError('Manifest pathToHash does not equal full target file hash map')
    if sim_state != dict(target_tree_hashes):
        raise ValueError('Simulated bundle application does not match target pathToHash (-1013 violation)')

    if not verify_catalogue_tags(target_catalogue_bytes, manifest.get('pathToDetails', {}), hmac_key):
        raise ValueError('Manifest pathToDetails HMAC-SHA256 verification failed (-1013 violation)')


def _pack_entries_to_parts(
    entries: list[tuple[str, Callable[[], bytes]]],
    out_dir: Path,
    file_prefix: str,
    start_part_index: int,
    part_limit: int,
    cdn_dir_url: str,
) -> tuple[list[dict], list[dict]]:
    """Pack (rel_path, reader) into 1+ contiguous .cb files starting at start_part_index."""
    out_dir.mkdir(parents=True, exist_ok=True)
    added_records: list[dict] = []
    parts_meta: list[dict] = []

    current_idx = start_part_index
    current_path = out_dir / f'{file_prefix}_{current_idx}.cb'
    fh = current_path.open('wb')
    hasher = hashlib.sha256()
    offset = 0

    def _finish_current():
        nonlocal fh
        fh.flush()
        os.fsync(fh.fileno())
        fh.close()
        parts_meta.append({
            'index': current_idx,
            'local_cb_path': str(current_path),
            'url': f'{cdn_dir_url}/{current_path.name}',
            'size': offset,
            'sha256': hasher.hexdigest(),
        })

    try:
        for rel_path, reader in entries:
            data = reader()
            if offset > 0 and offset + len(data) > part_limit:
                _finish_current()
                current_idx += 1
                current_path = out_dir / f'{file_prefix}_{current_idx}.cb'
                fh = current_path.open('wb')
                hasher = hashlib.sha256()
                offset = 0
            fh.write(data)
            hasher.update(data)
            added_records.append({
                'path': rel_path,
                'partIndex': current_idx,
                'byteOffset': offset,
                'length': len(data),
                'sha256HashBase64Encoded': _sha256_b64(data),
            })
            offset += len(data)
        _finish_current()
    except Exception:
        if not fh.closed:
            fh.close()
        raise

    return parts_meta, added_records


def _build_delta_artifact(
    from_tree: dict,
    target_files_readers: Mapping[str, Callable[[], bytes]],
    target_hashes: Mapping[str, str],
    target_catalogue_bytes: Mapping[str, bytes],
    target_wire: str,
    out_dir: Path,
    cdn_dir_url: str,
    hmac_key: bytes,
    part_limit: int,
    delta_cutoff: float | None,
    root_total_bytes: int,
) -> tuple[dict | None, dict | None]:
    """Build 1-hop delta from_tree -> target. Returns (artifact_dict, skip_info)."""
    from_wire = from_tree['wire_version']
    from_files = from_tree['files']
    from_hashes = {p: info['sha256_b64'] for p, info in from_files.items()}

    changed_paths = sorted(
        p for p, h in target_hashes.items()
        if from_hashes.get(p) != h
    )
    removed_paths = sorted(p for p in from_hashes if p not in target_hashes)

    # Check delta_cutoff if enabled
    changed_bytes_cache: dict[str, bytes] = {}
    delta_raw_bytes = 0
    for p in changed_paths:
        blob = target_files_readers[p]()
        changed_bytes_cache[p] = blob
        delta_raw_bytes += len(blob)

    if delta_cutoff is not None and root_total_bytes > 0 and delta_raw_bytes > 0:
        ratio = delta_raw_bytes / root_total_bytes
        if ratio >= delta_cutoff:
            return None, {
                'from_wire': from_wire,
                'reason': 'cutoff',
                'delta_bytes': delta_raw_bytes,
                'root_bytes': root_total_bytes,
                'ratio': round(ratio, 4),
            }

    # Client requires totalPartitions >= 1 and non-empty part file (size > 0);
    # if only removals occurred (0 changed files), include songs/unlocks in added so part_0 has > 0 bytes.
    if not changed_paths:
        fallback = 'songs/unlocks'
        changed_paths = [fallback]
        changed_bytes_cache[fallback] = target_catalogue_bytes[fallback]

    entries = [(p, (lambda b=changed_bytes_cache[p]: b)) for p in changed_paths]
    prefix = f'delta_from_{from_wire}'
    parts_meta, added_records = _pack_entries_to_parts(
        entries=entries,
        out_dir=out_dir,
        file_prefix=prefix,
        start_part_index=0,
        part_limit=part_limit,
        cdn_dir_url=cdn_dir_url,
    )

    tags = compute_catalogue_tags(target_catalogue_bytes, hmac_key)
    manifest = {
        'applicationVersionNumber': '7.3.1',
        'versionNumber': target_wire,
        'previousVersionNumber': from_wire,
        'uuid': hashlib.sha256(f'{from_wire}->{target_wire}:{len(added_records)}:{len(removed_paths)}'.encode()).hexdigest()[:8],
        'generatedUnixTimestamp': int(time.time()),
        'totalPartitions': len(parts_meta),
        'added': added_records,
        'removed': removed_paths,
        'pathToHash': dict(target_hashes),
        'pathToDetails': tags,
    }
    validate_manifest_no_1013(
        manifest=manifest,
        part_paths=[Path(pm['local_cb_path']) for pm in parts_meta],
        base_tree_hashes=from_hashes,
        target_tree_hashes=target_hashes,
        hmac_key=hmac_key,
        target_catalogue_bytes=target_catalogue_bytes,
    )
    manifest_path = out_dir / f'{prefix}.json'
    atomic_write_json(manifest_path, manifest)

    artifact = {
        'previous_version': from_wire,
        'json_url': f'{cdn_dir_url}/{manifest_path.name}',
        'json_size': manifest_path.stat().st_size,
        'manifest_sha256': _sha256_file_hex(manifest_path),
        'parts': [{'url': pm['url'], 'size': pm['size'], 'sha256': pm['sha256']} for pm in parts_meta],
    }
    return artifact, None


def build_release(
    workspace: str | Path,
    track: str,
    label: str,
    base_label: str | None,
    overlay_dir: str | Path | None,
    cdn_base_url: str,
    hmac_key: bytes,
    anchors: list[str] | None = None,
    delta_cutoff: float = DEFAULT_DELTA_CUTOFF,
    part_limit: int = DEFAULT_PART_LIMIT,
    wire_version: str | None = None,
    removed_paths: Iterable[str] | None = None,
    remote_dl_mode: str = 'keep',
    offline_packs: list[str] | None = None,
    compact: bool = False,
    set_channel: str | None = None,
    add_anchor: bool = False,
) -> dict:
    ws = Path(workspace)
    reg_path, reg = load_or_init_registry(ws)
    track_obj = reg['tracks'].get(track)
    existing_wires = [
        r['wire_version'] for r in (track_obj or {}).get('releases', {}).values()
    ]
    target_wire = wire_version or allocate_wire_version(existing_wires, label)
    if not is_valid_73_wire_version(target_wire):
        raise ValueError(f'Invalid wire_version: {target_wire}')

    base_tree = None
    if base_label:
        base_idx_path = ws / track / base_label / 'tree_index.json'
        if not base_idx_path.is_file():
            raise FileNotFoundError(f'Base tree_index.json not found: {base_idx_path}')
        base_tree = json.loads(base_idx_path.read_text(encoding='utf-8'))

    overlay_files: dict[str, bytes] = {}
    if overlay_dir is not None:
        ov_root = Path(overlay_dir)
        if not ov_root.is_dir():
            raise FileNotFoundError(f'Overlay directory not found: {ov_root}')
        for f in sorted(ov_root.rglob('*')):
            if f.is_file():
                rel = f.relative_to(ov_root).as_posix()
                overlay_files[rel] = f.read_bytes()

    removed_set = {p.replace('\\', '/').lstrip('/') for p in (removed_paths or ())}

    # Apply remote_dl_mode transformation on songs/songlist if requested
    if remote_dl_mode != 'keep':
        if 'songs/songlist' in overlay_files:
            sl_raw = overlay_files['songs/songlist']
        elif base_tree and 'songs/songlist' in base_tree['files']:
            sl_raw = read_file_from_tree_index(base_tree, 'songs/songlist')
        else:
            raise ValueError('songs/songlist required for remote_dl_mode transformation')
        overlay_files['songs/songlist'] = apply_remote_dl_mode(sl_raw, mode=remote_dl_mode, offline_packs=offline_packs)

    # Assemble target file readers & hashes
    target_readers: dict[str, Callable[[], bytes]] = {}
    target_hashes: dict[str, str] = {}
    target_lengths: dict[str, int] = {}

    if base_tree:
        for rel, info in base_tree['files'].items():
            if rel in removed_set or rel in overlay_files:
                continue
            part_path = Path(base_tree['parts'][info['part_index']]['local_cb_path'])
            off, ln = info['byte_offset'], info['length']
            target_readers[rel] = (lambda pp=part_path, o=off, l=ln: _read_slice_from_part(pp, o, l))
            target_hashes[rel] = info['sha256_b64']
            target_lengths[rel] = ln

    for rel, blob in overlay_files.items():
        if rel in removed_set:
            continue
        target_readers[rel] = (lambda b=blob: b)
        target_hashes[rel] = _sha256_b64(blob)
        target_lengths[rel] = len(blob)

    for cat in CATALOGUE_PATHS:
        if cat not in target_readers:
            raise ValueError(f'Target bundle missing required catalogue file: {cat}')

    target_catalogue_bytes = {cat: target_readers[cat]() for cat in CATALOGUE_PATHS}

    # Hard gate for ios-lite: forbid AKFC on offline songs
    if track == 'ios-lite':
        validate_ios_lite_gate(target_readers, target_catalogue_bytes['songs/songlist'])

    # Tail-Partition Reuse layout
    out_dir = ws / track / label
    out_dir.mkdir(parents=True, exist_ok=True)
    cdn_dir_url = f"{cdn_base_url.rstrip('/')}/{track}/{label}"

    reused_parts_count = 0
    final_parts_meta: list[dict] = []
    final_added_records: list[dict] = []
    pool_to_pack: list[str] = []

    if base_tree and not compact:
        base_parts = base_tree['parts']
        files_by_base_part: dict[int, list[str]] = {i: [] for i in range(len(base_parts))}
        dirty_parts: set[int] = set()
        for rel, info in base_tree['files'].items():
            p_idx = info['part_index']
            files_by_base_part[p_idx].append(rel)
            if rel in removed_set or rel in overlay_files:
                dirty_parts.add(p_idx)

        next_part_idx = 0
        for p_idx, bpart in enumerate(base_parts):
            part_files = files_by_base_part[p_idx]
            if p_idx not in dirty_parts and part_files:
                # 100% untouched base part -> REUSE verbatim!
                reused_parts_count += 1
                final_parts_meta.append({
                    'index': next_part_idx,
                    'local_cb_path': bpart['local_cb_path'],
                    'url': bpart['url'],
                    'size': bpart['size'],
                    'sha256': bpart['sha256'],
                })
                # Preserve exact byteOffset order
                ordered = sorted(part_files, key=lambda r: base_tree['files'][r]['byte_offset'])
                for rel in ordered:
                    info = base_tree['files'][rel]
                    final_added_records.append({
                        'path': rel,
                        'partIndex': next_part_idx,
                        'byteOffset': info['byte_offset'],
                        'length': info['length'],
                        'sha256HashBase64Encoded': info['sha256_b64'],
                    })
                next_part_idx += 1
            else:
                # Surviving files from dirty part move to tail pool
                for rel in part_files:
                    if rel in target_readers:
                        pool_to_pack.append(rel)

        # Add brand new overlay files (not already in pool)
        pool_set = set(pool_to_pack)
        for rel in sorted(overlay_files):
            if rel in target_readers and rel not in pool_set:
                pool_to_pack.append(rel)
                pool_set.add(rel)

        # Keep catalogue files last in tail pool so future builds always hit tail only
        non_cat = sorted(p for p in pool_to_pack if p not in CATALOGUE_PATHS)
        cat_in_pool = [p for p in CATALOGUE_PATHS if p in pool_set]
        ordered_pool = non_cat + cat_in_pool

        if ordered_pool:
            tail_parts, tail_added = _pack_entries_to_parts(
                entries=[(p, target_readers[p]) for p in ordered_pool],
                out_dir=out_dir,
                file_prefix='tail',
                start_part_index=next_part_idx,
                part_limit=part_limit,
                cdn_dir_url=cdn_dir_url,
            )
            final_parts_meta.extend(tail_parts)
            final_added_records.extend(tail_added)
    else:
        # Compact / fresh build: pack static files first, catalogue files in final tail part
        non_cat = sorted(p for p in target_readers if p not in CATALOGUE_PATHS)
        cat_list = list(CATALOGUE_PATHS)
        ordered_all = non_cat + cat_list
        final_parts_meta, final_added_records = _pack_entries_to_parts(
            entries=[(p, target_readers[p]) for p in ordered_all],
            out_dir=out_dir,
            file_prefix='part',
            start_part_index=0,
            part_limit=part_limit,
            cdn_dir_url=cdn_dir_url,
        )

    tags = compute_catalogue_tags(target_catalogue_bytes, hmac_key)
    root_manifest = {
        'applicationVersionNumber': '7.3.1',
        'versionNumber': target_wire,
        'previousVersionNumber': None,
        'uuid': hashlib.sha256(f'{track}:{label}:{target_wire}:{len(final_added_records)}'.encode()).hexdigest()[:8],
        'generatedUnixTimestamp': int(time.time()),
        'totalPartitions': len(final_parts_meta),
        'added': final_added_records,
        'removed': [],
        'pathToHash': dict(target_hashes),
        'pathToDetails': tags,
    }
    validate_manifest_no_1013(
        manifest=root_manifest,
        part_paths=[Path(pm['local_cb_path']) for pm in final_parts_meta],
        base_tree_hashes=None,
        target_tree_hashes=target_hashes,
        hmac_key=hmac_key,
        target_catalogue_bytes=target_catalogue_bytes,
    )
    root_manifest_path = out_dir / 'manifest.json'
    atomic_write_json(root_manifest_path, root_manifest)

    root_total_bytes = sum(pm['size'] for pm in final_parts_meta)

    # Build direct-jump deltas from anchors
    anchor_list = list(anchors) if anchors is not None else list((track_obj or {}).get('anchors', []))
    deltas_registry: dict[str, dict] = {}
    skipped_deltas: dict[str, dict] = {}
    for a_slug in dict.fromkeys(anchor_list):
        if a_slug == label:
            continue
        a_idx_path = ws / track / a_slug / 'tree_index.json'
        if not a_idx_path.is_file():
            raise FileNotFoundError(f'Anchor tree_index.json not found for {a_slug}: {a_idx_path}')
        a_tree = json.loads(a_idx_path.read_text(encoding='utf-8'))
        if parse_version(a_tree['wire_version']) >= parse_version(target_wire):
            continue
        delta_art, skip_info = _build_delta_artifact(
            from_tree=a_tree,
            target_files_readers=target_readers,
            target_hashes=target_hashes,
            target_catalogue_bytes=target_catalogue_bytes,
            target_wire=target_wire,
            out_dir=out_dir,
            cdn_dir_url=cdn_dir_url,
            hmac_key=hmac_key,
            part_limit=part_limit,
            delta_cutoff=delta_cutoff,
            root_total_bytes=root_total_bytes,
        )
        if skip_info is not None:
            skipped_deltas[a_tree['wire_version']] = skip_info
        elif delta_art is not None:
            deltas_registry[a_tree['wire_version']] = delta_art

    # Save tree_index.json
    files_index = {
        rec['path']: {
            'sha256_b64': rec['sha256HashBase64Encoded'],
            'length': rec['length'],
            'part_index': rec['partIndex'],
            'byte_offset': rec['byteOffset'],
        }
        for rec in final_added_records
    }
    tree_index = {
        'schema_version': 1,
        'track': track,
        'label': label,
        'wire_version': target_wire,
        'manifest_path': str(root_manifest_path),
        'parts': final_parts_meta,
        'files': files_index,
    }
    atomic_write_json(out_dir / 'tree_index.json', tree_index)

    # Register in bundle_registry.json
    root_json_url = f'{cdn_dir_url}/manifest.json'
    _ensure_host_allowed(reg, root_json_url)
    for pm in final_parts_meta:
        _ensure_host_allowed(reg, pm['url'])

    if track not in reg['tracks']:
        reg['tracks'][track] = {
            'channels': {'prod': label, 'alpha': None},
            'anchors': [],
            'releases': {},
        }
    track_entry = reg['tracks'][track]
    track_entry['releases'][label] = {
        'wire_version': target_wire,
        'equivalent_versions': [],
        'root': {
            'json_url': root_json_url,
            'json_size': root_manifest_path.stat().st_size,
            'manifest_sha256': _sha256_file_hex(root_manifest_path),
            'parts': [{'url': pm['url'], 'size': pm['size'], 'sha256': pm['sha256']} for pm in final_parts_meta],
        },
        'deltas': deltas_registry,
    }
    if set_channel in ('prod', 'alpha'):
        track_entry['channels'][set_channel] = label
    if add_anchor and label not in track_entry['anchors']:
        track_entry['anchors'].append(label)

    save_validated_registry(reg_path, reg, action=f'build-{track}-{label}')
    return {
        'track': track,
        'label': label,
        'wire_version': target_wire,
        'reused_parts': reused_parts_count,
        'total_parts': len(final_parts_meta),
        'root_bytes': root_total_bytes,
        'deltas_built': list(deltas_registry.keys()),
        'skipped_deltas': skipped_deltas,
        'registry_path': str(reg_path),
    }


def promote_channel(
    workspace: str | Path,
    track: str,
    from_channel: str,
    to_channel: str,
) -> dict:
    ws = Path(workspace)
    reg_path, reg = load_or_init_registry(ws)
    if track not in reg['tracks']:
        raise ValueError(f'Unknown track: {track}')
    channels = reg['tracks'][track]['channels']
    slug = channels.get(from_channel)
    if not slug:
        raise ValueError(f'Source channel {track}/{from_channel} is empty')
    if to_channel not in ('prod', 'alpha'):
        raise ValueError(f'Unsupported target channel: {to_channel}')
    previous = channels.get(to_channel)
    channels[to_channel] = slug
    save_validated_registry(reg_path, reg, action=f'promote-{track}-{from_channel}-to-{to_channel}')
    return {
        'track': track,
        'from_channel': from_channel,
        'to_channel': to_channel,
        'previous_label': previous,
        'active_label': slug,
        'wire_version': reg['tracks'][track]['releases'][slug]['wire_version'],
    }


def rollback_channel(
    workspace: str | Path,
    track: str,
    channel: str,
    to_label: str,
    hmac_key: bytes | None = None,
    evacuate: bool = False,
    cdn_base_url: str | None = None,
    part_limit: int = DEFAULT_PART_LIMIT,
) -> dict:
    ws = Path(workspace)
    reg_path, reg = load_or_init_registry(ws)
    if track not in reg['tracks']:
        raise ValueError(f'Unknown track: {track}')
    track_obj = reg['tracks'][track]
    if to_label not in track_obj['releases']:
        raise ValueError(f'Target release {to_label} does not exist on track {track}')
    if channel not in ('prod', 'alpha'):
        raise ValueError(f'Unsupported channel: {channel}')

    current_label = track_obj['channels'].get(channel)
    if not evacuate:
        track_obj['channels'][channel] = to_label
        save_validated_registry(reg_path, reg, action=f'rollback-soft-{track}-{channel}-{to_label}')
        return {
            'mode': 'soft',
            'track': track,
            'channel': channel,
            'previous_label': current_label,
            'active_label': to_label,
            'wire_version': track_obj['releases'][to_label]['wire_version'],
        }

    # Evacuate rollback: mint new wire version, reuse 100% of good .cb parts, emit reverse-delta!
    if hmac_key is None:
        raise ValueError('Evacuate rollback requires hmac_key to sign new manifests')
    if not current_label or current_label == to_label:
        raise ValueError(f'Evacuate rollback requires active channel {channel} ({current_label}) != target ({to_label})')

    good_rel = track_obj['releases'][to_label]
    good_wire = good_rel['wire_version']
    broken_rel = track_obj['releases'][current_label]
    broken_wire = broken_rel['wire_version']

    good_tree = json.loads((ws / track / to_label / 'tree_index.json').read_text(encoding='utf-8'))
    broken_tree = json.loads((ws / track / current_label / 'tree_index.json').read_text(encoding='utf-8'))

    existing_wires = [r['wire_version'] for r in track_obj['releases'].values()]
    rb_num = 1
    while f'{to_label}-rb{rb_num}' in track_obj['releases']:
        rb_num += 1
    evac_label = f'{to_label}-rb{rb_num}'
    evac_wire = allocate_wire_version(existing_wires, evac_label)

    if not cdn_base_url:
        # Derive CDN root from good_rel root manifest URL while preserving the operator's path prefix.
        sample_url = good_rel['root']['json_url']
        parsed = urlsplit(sample_url)
        track_suffix = f'/{track}/{to_label}/'
        if track_suffix in parsed.path:
            prefix = parsed.path[:parsed.path.rfind(track_suffix)]
        else:
            parent_parts = [part for part in parsed.path.split('/') if part]
            prefix = '/' + parent_parts[0] if len(parent_parts) >= 2 else '/bundle'
        cdn_base_url = f'{parsed.scheme}://{parsed.netloc}{prefix}'
    cdn_dir_url = f"{cdn_base_url.rstrip('/')}/{track}/{evac_label}"
    _ensure_host_allowed(reg, f'{cdn_dir_url}/manifest.json')

    out_dir = ws / track / evac_label
    out_dir.mkdir(parents=True, exist_ok=True)

    # Build good file readers & hashes (0 new root .cb files!)
    good_readers: dict[str, Callable[[], bytes]] = {}
    good_hashes: dict[str, str] = {}
    for rel, info in good_tree['files'].items():
        pp = Path(good_tree['parts'][info['part_index']]['local_cb_path'])
        off, ln = info['byte_offset'], info['length']
        good_readers[rel] = (lambda p=pp, o=off, l=ln: _read_slice_from_part(p, o, l))
        good_hashes[rel] = info['sha256_b64']
    good_cat_bytes = {cat: good_readers[cat]() for cat in CATALOGUE_PATHS}

    # 1. Emit new Full Root manifest reusing 100% of good_rel's .cb parts!
    good_root_manifest = json.loads(Path(good_tree['manifest_path']).read_text(encoding='utf-8'))
    evac_root_manifest = {
        **good_root_manifest,
        'versionNumber': evac_wire,
        'previousVersionNumber': None,
        'uuid': hashlib.sha256(f'evac:{evac_label}:{evac_wire}'.encode()).hexdigest()[:8],
        'generatedUnixTimestamp': int(time.time()),
        'pathToDetails': compute_catalogue_tags(good_cat_bytes, hmac_key),
    }
    validate_manifest_no_1013(
        manifest=evac_root_manifest,
        part_paths=[Path(pm['local_cb_path']) for pm in good_tree['parts']],
        base_tree_hashes=None,
        target_tree_hashes=good_hashes,
        hmac_key=hmac_key,
        target_catalogue_bytes=good_cat_bytes,
    )
    evac_root_path = out_dir / 'manifest.json'
    atomic_write_json(evac_root_path, evac_root_manifest)

    # 2. Emit Reverse-Delta: broken_wire -> evac_wire
    evac_deltas: dict[str, dict] = {}
    rev_art, _ = _build_delta_artifact(
        from_tree=broken_tree,
        target_files_readers=good_readers,
        target_hashes=good_hashes,
        target_catalogue_bytes=good_cat_bytes,
        target_wire=evac_wire,
        out_dir=out_dir,
        cdn_dir_url=cdn_dir_url,
        hmac_key=hmac_key,
        part_limit=part_limit,
        delta_cutoff=None,  # Always build evacuation reverse-delta!
        root_total_bytes=sum(p['size'] for p in good_rel['root']['parts']),
    )
    assert rev_art is not None
    evac_deltas[broken_wire] = rev_art

    # 3. Re-target existing anchor deltas from good_rel (reusing 100% of their .cb URLs!)
    equiv_versions = list(dict.fromkeys([good_wire, *good_rel.get('equivalent_versions', [])]))
    good_dir = ws / track / to_label
    for from_wire, old_delta in good_rel.get('deltas', {}).items():
        if from_wire == broken_wire or from_wire in equiv_versions:
            continue
        old_manifest_path = good_dir / f'delta_from_{from_wire}.json'
        if not old_manifest_path.is_file():
            continue
        old_m = json.loads(old_manifest_path.read_text(encoding='utf-8'))
        retargeted = {
            **old_m,
            'versionNumber': evac_wire,
            'uuid': hashlib.sha256(f'retarget:{from_wire}->{evac_wire}'.encode()).hexdigest()[:8],
            'generatedUnixTimestamp': int(time.time()),
        }
        new_m_path = out_dir / f'delta_from_{from_wire}.json'
        atomic_write_json(new_m_path, retargeted)
        evac_deltas[from_wire] = {
            'previous_version': from_wire,
            'json_url': f'{cdn_dir_url}/{new_m_path.name}',
            'json_size': new_m_path.stat().st_size,
            'manifest_sha256': _sha256_file_hex(new_m_path),
            'parts': list(old_delta['parts']),
        }

    # Save tree_index.json for evac release pointing to reused good .cb paths
    evac_tree = {
        **good_tree,
        'label': evac_label,
        'wire_version': evac_wire,
        'manifest_path': str(evac_root_path),
    }
    atomic_write_json(out_dir / 'tree_index.json', evac_tree)

    track_obj['releases'][evac_label] = {
        'wire_version': evac_wire,
        'equivalent_versions': equiv_versions,
        'root': {
            'json_url': f'{cdn_dir_url}/manifest.json',
            'json_size': evac_root_path.stat().st_size,
            'manifest_sha256': _sha256_file_hex(evac_root_path),
            'parts': list(good_rel['root']['parts']),
        },
        'deltas': evac_deltas,
    }
    track_obj['channels'][channel] = evac_label
    save_validated_registry(reg_path, reg, action=f'rollback-evacuate-{track}-{channel}-{evac_label}')
    return {
        'mode': 'evacuate',
        'track': track,
        'channel': channel,
        'previous_label': current_label,
        'restored_from': to_label,
        'active_label': evac_label,
        'wire_version': evac_wire,
        'equivalent_versions': equiv_versions,
        'deltas': list(evac_deltas.keys()),
    }


def update_alpha_devices(
    workspace: str | Path,
    add: Iterable[str] = (),
    remove: Iterable[str] = (),
) -> list[str]:
    ws = Path(workspace)
    reg_path, reg = load_or_init_registry(ws)
    devices = list(reg.get('alpha_devices', []))
    for d in add:
        if d and d not in devices:
            devices.append(d)
    rem_set = set(remove)
    devices = [d for d in devices if d not in rem_set]
    reg['alpha_devices'] = devices
    save_validated_registry(reg_path, reg, action='alpha-devices')
    return devices


def set_device_track(
    workspace: str | Path,
    device_id: str,
    track: str | None,
) -> dict[str, str]:
    ws = Path(workspace)
    reg_path, reg = load_or_init_registry(ws)
    overrides = dict(reg.get('device_track_overrides', {}))
    if track is None:
        overrides.pop(device_id, None)
    else:
        if track not in reg['tracks']:
            raise ValueError(f'Unknown track: {track}')
        overrides[device_id] = track
    reg['device_track_overrides'] = overrides
    save_validated_registry(reg_path, reg, action='device-track-override')
    return overrides


def run_matrix_test(
    registry_path: str | Path,
    track: str,
    release_label: str | None = None,
) -> list[dict]:
    reg_p = Path(registry_path)
    reg = json.loads(reg_p.read_text(encoding='utf-8'))
    if track not in reg['tracks']:
        raise ValueError(f'Unknown track: {track}')

    track_obj = reg['tracks'][track]
    if release_label is not None and release_label not in track_obj['releases']:
        raise ValueError(f'Unknown release {release_label} on track {track}')

    client_versions = ['0.0.0', '7.1.0.1']
    for rel in track_obj['releases'].values():
        w = rel['wire_version']
        if w not in client_versions:
            client_versions.append(w)

    alpha_dev = (reg.get('alpha_devices') or [None])[0]
    channels_to_test = [('prod', None, {'Akaine-Track': track})]
    if track_obj['channels'].get('alpha'):
        if alpha_dev:
            channels_to_test.append(('alpha', alpha_dev, {'Akaine-Track': track}))
        channels_to_test.append(('spoofed-alpha-header', 'unlisted-dev', {'Akaine-Track': track, 'Akaine-Channel': 'alpha'}))

    BundleMatrixRegistry.clear_cache()
    rows = []
    for chan_case, dev_id, hdrs in channels_to_test:
        for cver in client_versions:
            res = resolve_73_bundle_list(reg_p, '7.3.1', cver, device_id=dev_id, headers=hdrs)
            if len(res) > 1:
                raise AssertionError(f'Matrix invariant violated (>1 hop): {track}/{chan_case}/{cver}')
            if not res:
                rows.append({
                    'track': track,
                    'case': chan_case,
                    'client_version': cver,
                    'result_count': 0,
                    'action': 'NOOP (0 B)',
                    'target_version': '-',
                    'download_bytes': 0,
                    'json_url': '-',
                })
            else:
                item = res[0]
                is_delta = 'delta_from_' in item['jsonUrl']
                rows.append({
                    'track': track,
                    'case': chan_case,
                    'client_version': cver,
                    'result_count': 1,
                    'action': 'DELTA' if is_delta else 'FULL_ROOT',
                    'target_version': item['contentBundleVersion'],
                    'download_bytes': item['bundleSize'],
                    'json_url': item['jsonUrl'],
                })
    return rows
