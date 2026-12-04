"""Fail public CI if a tracked checkout contains obvious private material."""

from __future__ import annotations

import ast
import base64
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 95 * 1024 * 1024
FORBIDDEN_SUFFIXES = {
    ".apk", ".apks", ".xapk", ".ipa", ".cb", ".aff", ".ogg", ".wav",
    ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".dpapi",
    ".db", ".sqlite", ".sqlite3", ".so", ".dex", ".class", ".jar", ".a", ".o", ".elf",
}
PRIVATE_KEY = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
AWS_ACCESS_KEY = re.compile(rb"AKIA[0-9A-Z]{16}")
R2_ACCESS_KEY = re.compile(
    rb"(?i)(?:ACCESS_KEY_ID|SECRET_ACCESS_KEY)\s*=\s*['\"][0-9a-f]{32,64}['\"]"
)
# Build forbidden private-infra markers from segments so this file never self-matches.
FORBIDDEN_PRIVATE_MARKERS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        b"akai" + rb"\.id\.vn",
        b"akaine" + b"elysia",
        b"100\\.105\\." + b"90\\.58",
        b"13\\.228\\." + b"197\\.56",
        b"aws_" + b"lightsail",
        b"fb6640340" + b"82680649",
        b"1209" + b"852",
    )
)
SENSITIVE_NAME = re.compile(r"(?i)(?:secret|token|password|access_key|api_key|hash_key|hmac_key)")
PLACEHOLDERS = ("<set_", "your_", "example", "test-only")


def _decoded_secret_bytes(node: ast.AST) -> int:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return 0
    if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
        return 0
    raw = node.args[0].value
    if node.func.attr == "fromhex":
        try:
            return len(bytes.fromhex(raw))
        except ValueError:
            return 0
    if node.func.attr == "b64decode":
        try:
            return len(base64.b64decode(raw, validate=True))
        except Exception:
            return 0
    return 0


def hardcoded_python_secret(path: Path, data: bytes) -> bool:
    if path.suffix.lower() != ".py":
        return False
    try:
        tree = ast.parse(data.decode("utf-8-sig"))
    except (SyntaxError, UnicodeDecodeError):
        return False
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        value = node.value
        if value is None:
            continue
        names = [target.id for target in targets if isinstance(target, ast.Name)]
        if not any(SENSITIVE_NAME.search(name) for name in names):
            continue
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            lowered = value.value.lower()
            if len(value.value) >= 8 and not any(marker in lowered for marker in PLACEHOLDERS):
                return True
        elif _decoded_secret_bytes(value) >= 32:
            return True
    return False


def tracked_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True
    )
    return [ROOT / raw.decode("utf-8") for raw in result.stdout.split(b"\0") if raw]


def main() -> int:
    failures: list[str] = []
    for path in tracked_files():
        relative = path.relative_to(ROOT)
        lowered = relative.as_posix().lower()
        if (
            path.name in {"config.py", "embedded_key.h"}
            or (path.name.startswith(".env") and path.name != ".env.example")
            or "/backups/" in lowered
            or re.search(r"^scripts/.*_20[0-9]{6,}", lowered)
        ):
            failures.append(f"private-path:{relative}")
            continue
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            failures.append(f"forbidden-artifact:{relative}")
            continue
        if not path.exists():
            continue
        if path.stat().st_size > MAX_BYTES:
            failures.append(f"oversized-file:{relative}")
            continue
        data = path.read_bytes()
        if (
            PRIVATE_KEY.search(data)
            or AWS_ACCESS_KEY.search(data)
            or R2_ACCESS_KEY.search(data)
            or hardcoded_python_secret(path, data)
        ):
            failures.append(f"secret-pattern:{relative}")
            continue
        if (
            lowered != "scripts/ci_public_repo_check.py"
            and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".ico"}
        ):
            for marker in FORBIDDEN_PRIVATE_MARKERS:
                if marker.search(data):
                    failures.append(f"private-marker:{relative}:{marker.pattern.decode('ascii', 'ignore')}")
                    break
    if failures:
        print("Public repository check failed:", *failures, sep="\n", file=sys.stderr)
        return 1
    print(f"Public repository check passed for {len(tracked_files())} tracked files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
