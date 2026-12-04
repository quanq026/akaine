#!/usr/bin/env python3
"""akaine-bundle: CLI for 7.3.1 Bundle Matrix, Tail-Partition Builds, Direct-Jump Deltas & Instant Rollback."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from core.bundle_matrix import validate_registry_file
from tools.bundle_mgr import DEFAULT_DELTA_CUTOFF, DEFAULT_PART_LIMIT
from tools.bundle_mgr.builder import (
    build_release,
    import_existing_bundle,
    load_or_init_registry,
    promote_channel,
    rollback_channel,
    run_matrix_test,
    save_validated_registry,
    set_device_track,
    update_alpha_devices,
)
from tools.bundle_mgr.crypto_keys import resolve_hmac_key
from tools.bundle_mgr.publisher import (
    DEFAULT_REMOTE_DB_PATH,
    DEFAULT_REMOTE_REGISTRY_PATH,
    S3R2Client,
    load_operator_env,
    resolve_user_devices_sqlite,
    ssh_push_registry,
    ssh_resolve_user_devices,
    verify_cdn_urls,
)


def _fmt_bytes(num: int) -> str:
    if num >= 1024 * 1024 * 1024:
        return f'{num / (1024 ** 3):.2f} GiB'
    if num >= 1024 * 1024:
        return f'{num / (1024 ** 2):.2f} MiB'
    if num >= 1024:
        return f'{num / 1024:.1f} KiB'
    return f'{num} B'


def _add_key_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        '--hmac-key-file',
        '--catalogue-key',
        dest='hmac_key_file',
        help='Path to 64-byte raw/base64/hex/.dpapi catalogue HMAC key (matches catalogue.key from akaine_build)',
    )
    parser.add_argument('--apk-path', help='Path to 7.3.1 Android APK containing libcocos2dcpp.so')
    parser.add_argument('--ios-macho', help='Path to 7.3.1 stock iOS Mach-O binary')


def _add_ssh_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--ssh-host', help='Target server SSH host/IP (or set AKAINE_SSH_HOST)')
    parser.add_argument('--ssh-user', help='Target server SSH user (or set AKAINE_SSH_USER; default: ubuntu)')
    parser.add_argument('--ssh-key', help='Path to SSH private key (or set AKAINE_SSH_KEY)')
    parser.add_argument('--ssh-port', type=int, help='Target server SSH port (or set AKAINE_SSH_PORT; default: 22)')


def _ssh_config_from_args(args: argparse.Namespace) -> dict[str, str]:
    cfg: dict[str, str] = {}
    for attr, key in (
        ('ssh_host', 'host'),
        ('ssh_user', 'user'),
        ('ssh_key', 'key'),
        ('ssh_port', 'port'),
    ):
        val = getattr(args, attr, None)
        if val is not None and str(val).strip():
            cfg[key] = str(val).strip()
    return cfg


def _collect_release_uploads(workspace: Path, track: str, label: str, release: dict) -> list[tuple[Path, str, str, int]]:
    """Return list of (local_path, r2_object_key, content_type, size) for artifacts owned by this release."""
    rel_dir = workspace / track / label
    uploads: list[tuple[Path, str, str, int]] = []
    seen_keys: set[str] = set()

    def _add(local_p: Path, url: str, ctype: str, expected_size: int) -> None:
        if not local_p.is_file():
            return
        key = urlsplit(url).path.lstrip('/')
        if key in seen_keys:
            return
        seen_keys.add(key)
        uploads.append((local_p, key, ctype, expected_size))

    root = release['root']
    _add(rel_dir / Path(urlsplit(root['json_url']).path).name, root['json_url'], 'application/json', root['json_size'])
    for part in root['parts']:
        fname = Path(urlsplit(part['url']).path).name
        _add(rel_dir / fname, part['url'], 'application/octet-stream', part['size'])

    for delta in release.get('deltas', {}).values():
        d_json_name = Path(urlsplit(delta['json_url']).path).name
        _add(rel_dir / d_json_name, delta['json_url'], 'application/json', delta['json_size'])
        for part in delta['parts']:
            fname = Path(urlsplit(part['url']).path).name
            _add(rel_dir / fname, part['url'], 'application/octet-stream', part['size'])

    return uploads


def cmd_import_existing(args: argparse.Namespace) -> int:
    key = resolve_hmac_key(args.hmac_key_file, args.apk_path, args.ios_macho)
    res = import_existing_bundle(
        workspace=args.workspace,
        track=args.track,
        label=args.label,
        bundle_dir=args.bundle_dir,
        cdn_base_url=args.cdn_base_url,
        manifest_name=args.manifest_name,
        cb_prefix=args.cb_prefix,
        hmac_key=key,
        set_channel=args.channel,
        add_anchor=not args.no_anchor,
    )
    print(
        f"[OK] Imported {res['track']}/{res['label']} ({res['wire_version']}): "
        f"{res['file_count']} files, {res['part_count']} parts ({_fmt_bytes(res['total_bytes'])}), "
        f"HMAC verified={res['hmac_verified']}"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    reg_path = Path(args.workspace) / 'bundle_registry.json'
    if not reg_path.is_file():
        print(f'[INFO] No bundle_registry.json found in {args.workspace}')
        return 1
    reg = validate_registry_file(reg_path)
    print(f"Registry: {reg_path} (updated_at={reg.get('updated_at')})")
    print(f"Allowed CDN hosts: {', '.join(reg['allowed_cdn_hosts'])}")
    print(f"Alpha devices ({len(reg['alpha_devices'])}): {', '.join(reg['alpha_devices']) or '(none)'}")
    if reg.get('device_track_overrides'):
        print(f"Device track overrides: {reg['device_track_overrides']}")
    for track_name, track in reg['tracks'].items():
        ch = track['channels']
        print(
            f"\nTrack [{track_name}]  prod={ch.get('prod')}  alpha={ch.get('alpha') or '-'}  "
            f"anchors={track.get('anchors', [])}"
        )
        for slug, rel in track['releases'].items():
            root_sz = sum(p['size'] for p in rel['root']['parts'])
            delta_keys = ', '.join(sorted(rel.get('deltas', {}).keys())) or '-'
            equiv = ', '.join(rel.get('equivalent_versions', [])) or '-'
            print(
                f"  - {slug:12s} wire={rel['wire_version']:12s} parts={len(rel['root']['parts']):2d} "
                f"root={_fmt_bytes(root_sz):>10s} deltas=[{delta_keys}] equiv=[{equiv}]"
            )
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    key = resolve_hmac_key(args.hmac_key_file, args.apk_path, args.ios_macho)
    if key is None:
        raise ValueError(
            'HMAC key required for build (pass --catalogue-key/--hmac-key-file, --apk-path, or --ios-macho)'
        )
    anchors = [a.strip() for a in args.anchors.split(',') if a.strip()] if args.anchors else None
    offline_packs = [p.strip() for p in args.offline_packs.split(',') if p.strip()] if args.offline_packs else None
    removed = [r.strip() for r in args.remove.split(',') if r.strip()] if args.remove else None
    res = build_release(
        workspace=args.workspace,
        track=args.track,
        label=args.label,
        base_label=args.base,
        overlay_dir=args.overlay,
        cdn_base_url=args.cdn_base_url,
        hmac_key=key,
        anchors=anchors,
        delta_cutoff=args.delta_cutoff,
        part_limit=args.part_limit,
        wire_version=args.wire_version,
        removed_paths=removed,
        remote_dl_mode=args.remote_dl_mode,
        offline_packs=offline_packs,
        compact=args.compact,
        set_channel=args.channel,
        add_anchor=args.add_anchor,
    )
    print(
        f"[OK] Built {res['track']}/{res['label']} ({res['wire_version']}): "
        f"reused {res['reused_parts']}/{res['total_parts']} parts, root={_fmt_bytes(res['root_bytes'])}, "
        f"deltas={res['deltas_built']}"
    )
    if res['skipped_deltas']:
        print(f"     Skipped deltas (cutoff): {res['skipped_deltas']}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    reg_path = Path(args.workspace) / 'bundle_registry.json'
    reg = validate_registry_file(reg_path)
    print(f"[OK] bundle_registry.json valid ({len(reg['tracks'])} tracks)")
    return 0


def cmd_matrix_test(args: argparse.Namespace) -> int:
    reg_path = Path(args.workspace) / 'bundle_registry.json'
    rows = run_matrix_test(reg_path, track=args.track, release_label=args.release)
    print(f"Matrix simulation for track [{args.track}] ({len(rows)} cases, all <= 1 hop):")
    for r in rows:
        print(
            f"  {r['case']:20s} client={r['client_version']:12s} -> "
            f"{r['action']:10s} target={r['target_version']:12s} size={_fmt_bytes(r['download_bytes']):>10s}"
        )
    return 0


def _upload_and_verify_release(
    ws: Path,
    track: str,
    label: str,
    rel: dict,
    r2_endpoint: str | None = None,
    r2_bucket: str | None = None,
    skip_cdn_verify: bool = False,
    env_file: str | None = None,
) -> list[tuple[Path, str, str, int]]:
    uploads = _collect_release_uploads(ws, track, label, rel)
    env_map = load_operator_env(env_file)
    endpoint = (
        r2_endpoint
        or os.environ.get('AKAINE_R2_ENDPOINT')
        or os.environ.get('R2_ENDPOINT')
        or env_map.get('AKAINE_R2_ENDPOINT')
        or env_map.get('R2_ENDPOINT', '')
    )
    access_key = (
        os.environ.get('AKAINE_R2_ACCESS_KEY_ID')
        or os.environ.get('R2_ACCESS_KEY_ID')
        or env_map.get('AKAINE_R2_ACCESS_KEY_ID')
        or env_map.get('R2_ACCESS_KEY_ID', '')
    )
    secret_key = (
        os.environ.get('AKAINE_R2_SECRET_ACCESS_KEY')
        or os.environ.get('R2_SECRET_ACCESS_KEY')
        or env_map.get('AKAINE_R2_SECRET_ACCESS_KEY')
        or env_map.get('R2_SECRET_ACCESS_KEY', '')
    )
    bucket = (
        r2_bucket
        or os.environ.get('AKAINE_R2_BUCKET')
        or os.environ.get('R2_BUCKET')
        or env_map.get('AKAINE_R2_BUCKET')
        or env_map.get('R2_BUCKET', '')
    )
    if not all((endpoint, access_key, secret_key, bucket)):
        raise ValueError(
            'R2 credentials required before publishing/pushing evacuation artifacts: '
            'set AKAINE_R2_ENDPOINT, AKAINE_R2_ACCESS_KEY_ID, AKAINE_R2_SECRET_ACCESS_KEY, AKAINE_R2_BUCKET '
            '(or pass --r2-endpoint/--r2-bucket/--env-file)'
        )
    client = S3R2Client(endpoint=endpoint, access_key=access_key, secret_key=secret_key)
    for local_p, key, ctype, _sz in uploads:
        res = client.put_file(bucket, key, local_p, content_type=ctype)
        print(f"  [R2] {res['key']} -> {res['status']}")

    if not skip_cdn_verify:
        checks = [(rel['root']['json_url'], rel['root']['json_size'])]
        checks.extend((p['url'], p['size']) for p in rel['root']['parts'])
        for d in rel.get('deltas', {}).values():
            checks.append((d['json_url'], d['json_size']))
            checks.extend((p['url'], p['size']) for p in d['parts'])
        verify_cdn_urls(checks)
        print(f'[OK] Verified {len(checks)} CDN URLs (HTTP 200/206 + exact size)')
    return uploads


def cmd_publish(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    reg_path, reg = load_or_init_registry(ws)
    if args.track not in reg['tracks'] or args.release not in reg['tracks'][args.track]['releases']:
        raise ValueError(f'Release {args.track}/{args.release} not found in registry')
    rel = reg['tracks'][args.track]['releases'][args.release]
    uploads = _collect_release_uploads(ws, args.track, args.release, rel)
    total_upload_bytes = sum(u[3] for u in uploads)
    print(f"Publish plan for {args.track}/{args.release} ({len(uploads)} local objects, {_fmt_bytes(total_upload_bytes)}):")
    for local_p, key, _ctype, sz in uploads:
        print(f"  - {key} ({_fmt_bytes(sz)}) <- {local_p.name}")

    if args.dry_run:
        print('[DRY-RUN] Skipping R2 upload, CDN probe, and SSH push.')
        return 0

    _upload_and_verify_release(
        ws=ws,
        track=args.track,
        label=args.release,
        rel=rel,
        r2_endpoint=args.r2_endpoint,
        r2_bucket=args.r2_bucket,
        skip_cdn_verify=args.skip_cdn_verify,
        env_file=args.env_file,
    )

    if args.channel:
        reg['tracks'][args.track]['channels'][args.channel] = args.release
        save_validated_registry(reg_path, reg, action=f'publish-{args.track}-{args.release}-{args.channel}')

    if args.push_ssh:
        push_res = ssh_push_registry(
            reg_path,
            remote_registry_path=args.remote_registry_path,
            ssh_config=_ssh_config_from_args(args),
            env_file=args.env_file,
        )
        print(f"[OK] Atomic SSH push to {push_res['remote_path']} ({push_res['bytes']} B)")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    res = promote_channel(args.workspace, args.track, args.from_channel, args.to_channel)
    print(
        f"[OK] Promoted {res['track']}: {res['from_channel']} -> {res['to_channel']} "
        f"({res['previous_label']} -> {res['active_label']} / {res['wire_version']})"
    )
    if args.push_ssh:
        push_res = ssh_push_registry(
            Path(args.workspace) / 'bundle_registry.json',
            remote_registry_path=args.remote_registry_path,
            ssh_config=_ssh_config_from_args(args),
            env_file=args.env_file,
        )
        print(f"[OK] Atomic SSH push ({push_res['bytes']} B)")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    key = resolve_hmac_key(args.hmac_key_file, args.apk_path, args.ios_macho) if args.evacuate else None
    res = rollback_channel(
        workspace=ws,
        track=args.track,
        channel=args.channel,
        to_label=args.to,
        hmac_key=key,
        evacuate=args.evacuate,
        cdn_base_url=args.cdn_base_url,
    )
    print(
        f"[OK] Rollback ({res['mode']}) on {res['track']}/{res['channel']}: "
        f"{res['previous_label']} -> {res['active_label']} ({res['wire_version']})"
    )
    if args.evacuate:
        print(f"     equivalent_versions={res['equivalent_versions']} deltas={res['deltas']}")
        if args.push_ssh:
            _, reg = load_or_init_registry(ws)
            rel = reg['tracks'][args.track]['releases'][res['active_label']]
            _upload_and_verify_release(
                ws=ws,
                track=args.track,
                label=res['active_label'],
                rel=rel,
                r2_endpoint=args.r2_endpoint,
                r2_bucket=args.r2_bucket,
                skip_cdn_verify=args.skip_cdn_verify,
                env_file=args.env_file,
            )
        else:
            print(
                f"     Next: publish --track {args.track} --release {res['active_label']} "
                f"--channel {args.channel} --push-ssh"
            )
    if args.push_ssh:
        push_res = ssh_push_registry(
            ws / 'bundle_registry.json',
            remote_registry_path=args.remote_registry_path,
            ssh_config=_ssh_config_from_args(args),
            env_file=args.env_file,
        )
        print(f"[OK] Atomic SSH push ({push_res['bytes']} B)")
    return 0


def cmd_alpha(args: argparse.Namespace) -> int:
    if args.alpha_cmd == 'list':
        _, reg = load_or_init_registry(Path(args.workspace))
        for dev in reg.get('alpha_devices', []):
            print(dev)
        return 0
    if args.alpha_cmd == 'add-device':
        devices = update_alpha_devices(args.workspace, add=[args.device_id])
        print(f'[OK] Added device {args.device_id} (total alpha devices: {len(devices)})')
    elif args.alpha_cmd == 'remove-device':
        devices = update_alpha_devices(args.workspace, remove=[args.device_id])
        print(f'[OK] Removed device {args.device_id} (total alpha devices: {len(devices)})')
    elif args.alpha_cmd == 'add-user':
        if args.db:
            found = resolve_user_devices_sqlite(args.db, args.username)
        else:
            found = ssh_resolve_user_devices(
                args.username,
                remote_db_path=args.remote_db,
                ssh_config=_ssh_config_from_args(args),
                env_file=args.env_file,
            )
        if not found:
            raise ValueError(
                f"No logged-in device_id found for username '{args.username}'. "
                f"Ask the user to log in once or pass `alpha add-device --device-id <id>`."
            )
        devices = update_alpha_devices(args.workspace, add=found)
        print(f"[OK] Added {len(found)} device(s) for '{args.username}': {found} (total alpha devices: {len(devices)})")
    if getattr(args, 'push_ssh', False):
        push_res = ssh_push_registry(
            Path(args.workspace) / 'bundle_registry.json',
            remote_registry_path=args.remote_registry_path,
            ssh_config=_ssh_config_from_args(args),
            env_file=args.env_file,
        )
        print(f"[OK] Atomic SSH push ({push_res['bytes']} B)")
    return 0


def cmd_set_device_track(args: argparse.Namespace) -> int:
    track = None if args.clear else args.track
    overrides = set_device_track(args.workspace, args.device_id, track)
    print(f'[OK] Device track overrides updated ({len(overrides)} entries)')
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='akaine-bundle', description='Akaine 7.3.1 Content Bundle Matrix CLI')
    p.add_argument(
        '--workspace',
        default=os.environ.get('AKAINE_BUNDLE_WORKSPACE', str(Path.cwd() / 'bundle_workspace')),
        help='Local bundle matrix workspace directory containing bundle_registry.json',
    )
    p.add_argument(
        '--env-file',
        default=None,
        help='Optional KEY=VALUE operator env file for R2/SSH settings (or set AKAINE_ENV_FILE)',
    )
    sub = p.add_subparsers(dest='command', required=True)

    # import-existing
    sp = sub.add_parser('import-existing', help='Register an existing 7.3.1 Full Root bundle without rebuilding')
    sp.add_argument('--track', required=True, help='Track name (e.g. android-online, ios-lite)')
    sp.add_argument('--label', required=True, help='Human-friendly release label (e.g. v1, v2)')
    sp.add_argument('--bundle-dir', required=True, help='Directory containing manifest .json and _0.cb.._N.cb')
    sp.add_argument('--cdn-base-url', required=True, help='HTTPS CDN prefix serving those files')
    sp.add_argument('--manifest-name', help='Manifest JSON filename (auto-detected if single .json)')
    sp.add_argument('--cb-prefix', help='.cb filename prefix (auto-detected if single *_0.cb)')
    sp.add_argument('--channel', choices=['prod', 'alpha', 'none'], default='prod')
    sp.add_argument('--no-anchor', action='store_true')
    _add_key_args(sp)
    sp.set_defaults(func=cmd_import_existing)

    # status
    sp = sub.add_parser('status', help='Show tracks, channels, anchors, releases, and alpha testers')
    sp.set_defaults(func=cmd_status)

    # build
    sp = sub.add_parser('build', help='Build new release with Tail-Partition Reuse and Direct-Jump Deltas')
    sp.add_argument('--track', required=True)
    sp.add_argument('--label', required=True)
    sp.add_argument('--base', help='Base release label to reuse unmodified .cb partitions from')
    sp.add_argument('--overlay', help='Directory containing new/modified files using bundle-relative paths')
    sp.add_argument('--cdn-base-url', required=True, help='HTTPS CDN base URL (e.g. https://assets.example.com/bundle)')
    sp.add_argument('--anchors', help='Comma-separated anchor labels for direct-jump deltas (default: track anchors)')
    sp.add_argument('--delta-cutoff', type=float, default=DEFAULT_DELTA_CUTOFF)
    sp.add_argument('--part-limit', type=int, default=DEFAULT_PART_LIMIT)
    sp.add_argument('--wire-version', help='Explicit 7.3.1.<N> wire version (default: auto base-10 allocation)')
    sp.add_argument('--remove', help='Comma-separated bundle-relative paths to remove')
    sp.add_argument('--remote-dl-mode', choices=['keep', 'online', 'offline'], default='keep')
    sp.add_argument('--offline-packs', help='Comma-separated pack IDs (or "all") when --remote-dl-mode=offline')
    sp.add_argument('--compact', action='store_true', help='Repack all partitions cleanly instead of tail reuse')
    sp.add_argument('--channel', choices=['prod', 'alpha'])
    sp.add_argument('--add-anchor', action='store_true')
    _add_key_args(sp)
    sp.set_defaults(func=cmd_build)

    # verify
    sp = sub.add_parser('verify', help='Validate bundle_registry.json schema and invariants')
    sp.set_defaults(func=cmd_verify)

    # matrix-test
    sp = sub.add_parser('matrix-test', help='Simulate all client version/channel combinations through server router')
    sp.add_argument('--track', required=True)
    sp.add_argument('--release', help='Optional target release label')
    sp.set_defaults(func=cmd_matrix_test)

    # publish
    sp = sub.add_parser('publish', help='Upload new release objects to R2, verify CDN, and optionally push registry via SSH')
    sp.add_argument('--track', required=True)
    sp.add_argument('--release', required=True)
    sp.add_argument('--channel', choices=['prod', 'alpha'])
    sp.add_argument('--r2-endpoint')
    sp.add_argument('--r2-bucket')
    sp.add_argument('--skip-cdn-verify', action='store_true')
    sp.add_argument('--push-ssh', action='store_true')
    sp.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(sp)
    sp.add_argument('--dry-run', action='store_true')
    sp.set_defaults(func=cmd_publish)

    # promote
    sp = sub.add_parser('promote', help='Promote a channel pointer (e.g. alpha -> prod) in <1s')
    sp.add_argument('--track', required=True)
    sp.add_argument('--from', dest='from_channel', required=True, choices=['alpha', 'prod'])
    sp.add_argument('--to', dest='to_channel', required=True, choices=['prod', 'alpha'])
    sp.add_argument('--push-ssh', action='store_true')
    sp.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(sp)
    sp.set_defaults(func=cmd_promote)

    # rollback
    sp = sub.add_parser('rollback', help='Soft pointer rollback (<1s) or --evacuate rollback (<5s)')
    sp.add_argument('--track', required=True)
    sp.add_argument('--channel', required=True, choices=['prod', 'alpha'])
    sp.add_argument('--to', required=True, help='Target known-good release label')
    sp.add_argument('--evacuate', action='store_true', help='Mint next wire epoch + reverse-delta to rescue clients on broken version')
    sp.add_argument('--cdn-base-url', help='HTTPS CDN base URL for evacuation manifests & reverse-delta')
    sp.add_argument('--r2-endpoint')
    sp.add_argument('--r2-bucket')
    sp.add_argument('--skip-cdn-verify', action='store_true')
    sp.add_argument('--push-ssh', action='store_true')
    sp.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(sp)
    _add_key_args(sp)
    sp.set_defaults(func=cmd_rollback)

    # alpha
    sp = sub.add_parser('alpha', help='Manage alpha tester DeviceId whitelist')
    asub = sp.add_subparsers(dest='alpha_cmd', required=True)
    asub.add_parser('list', help='List alpha tester DeviceIds')
    a_add_dev = asub.add_parser('add-device', help='Add DeviceId to alpha whitelist')
    a_add_dev.add_argument('--device-id', required=True)
    a_add_dev.add_argument('--push-ssh', action='store_true')
    a_add_dev.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(a_add_dev)
    a_rem_dev = asub.add_parser('remove-device', help='Remove DeviceId from alpha whitelist')
    a_rem_dev.add_argument('--device-id', required=True)
    a_rem_dev.add_argument('--push-ssh', action='store_true')
    a_rem_dev.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(a_rem_dev)
    a_add_usr = asub.add_parser('add-user', help='Lookup user DeviceIds from SQLite DB (local or SSH) and add to alpha')
    a_add_usr.add_argument('--username', required=True)
    a_add_usr.add_argument('--db', help='Local SQLite database path (if omitted, queries remote DB over SSH)')
    a_add_usr.add_argument('--remote-db', default=DEFAULT_REMOTE_DB_PATH)
    a_add_usr.add_argument('--push-ssh', action='store_true')
    a_add_usr.add_argument('--remote-registry-path', default=DEFAULT_REMOTE_REGISTRY_PATH)
    _add_ssh_args(a_add_usr)
    sp.set_defaults(func=cmd_alpha)

    # set-device-track
    sp = sub.add_parser('set-device-track', help='Pin a specific DeviceId to a track (e.g. android-offline)')
    sp.add_argument('--device-id', required=True)
    sp.add_argument('--track', help='Target track name')
    sp.add_argument('--clear', action='store_true', help='Remove device track override')
    sp.set_defaults(func=cmd_set_device_track)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == 'import-existing' and args.channel == 'none':
        args.channel = None
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
