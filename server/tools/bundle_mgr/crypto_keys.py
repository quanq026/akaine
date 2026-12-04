"""Catalogue HMAC-SHA256 key loaders and verification helpers (zero hardcoded secrets)."""
from __future__ import annotations

import base64
from collections.abc import Mapping
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import os
from pathlib import Path
import struct
import zipfile

from . import CATALOGUE_PATHS

ANDROID_SO_HMAC_VA = 0x17BB250
IOS_MACHO_HMAC_OFFSET = 0x13E0432
HMAC_KEY_LEN = 64


def decode_hmac_key(raw: bytes | str) -> bytes:
    if isinstance(raw, bytes) and len(raw) == HMAC_KEY_LEN:
        return raw
    text = raw.decode('ascii', errors='strict').strip() if isinstance(raw, bytes) else str(raw).strip()
    if len(text) == HMAC_KEY_LEN * 2:
        try:
            decoded = bytes.fromhex(text)
            if len(decoded) == HMAC_KEY_LEN:
                return decoded
        except ValueError:
            pass
    try:
        decoded = base64.b64decode(text, validate=True)
        if len(decoded) == HMAC_KEY_LEN:
            return decoded
    except Exception:
        pass
    raise ValueError(f'HMAC key must decode to exactly {HMAC_KEY_LEN} bytes')


def _dpapi_unprotect(blob: bytes) -> bytes:
    if os.name != 'nt':
        raise RuntimeError('Windows DPAPI key decryption is only supported on Windows')

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(blob, len(blob))
    in_blob = DATA_BLOB(len(blob), in_buf)
    out_blob = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        raise RuntimeError('DPAPI CryptUnprotectData failed')
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def load_key_from_file(path: str | Path) -> bytes:
    p = Path(path)
    raw = p.read_bytes()
    if p.suffix.lower() == '.dpapi':
        raw = _dpapi_unprotect(raw)
    return decode_hmac_key(raw)


def load_key_from_elf_so(so_bytes: bytes, va: int = ANDROID_SO_HMAC_VA) -> bytes:
    if len(so_bytes) < 64 or so_bytes[:4] != b'\x7fELF' or so_bytes[4] != 2 or so_bytes[5] != 1:
        raise ValueError('Expected 64-bit little-endian ELF binary')
    e_phoff = struct.unpack_from('<Q', so_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from('<HH', so_bytes, 54)
    for idx in range(e_phnum):
        off = e_phoff + idx * e_phentsize
        if off + 56 > len(so_bytes):
            break
        p_type, _p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, _p_align = struct.unpack_from(
            '<IIQQQQQQ', so_bytes, off
        )
        if p_type == 1 and p_vaddr <= va and va + HMAC_KEY_LEN <= p_vaddr + p_filesz:
            file_off = p_offset + (va - p_vaddr)
            return decode_hmac_key(so_bytes[file_off:file_off + HMAC_KEY_LEN])
    raise ValueError(f'Virtual address 0x{va:x} not mapped in ELF PT_LOAD segments')


def load_key_from_apk(apk_path: str | Path, va: int = ANDROID_SO_HMAC_VA) -> bytes:
    with zipfile.ZipFile(apk_path, 'r') as zf:
        for member in ('lib/arm64-v8a/libcocos2dcpp.so', 'lib/armeabi-v7a/libcocos2dcpp.so'):
            if member in zf.namelist():
                return load_key_from_elf_so(zf.read(member), va=va)
    raise ValueError(f'libcocos2dcpp.so not found in APK: {apk_path}')


def load_key_from_ios_macho(macho_path: str | Path, offset: int = IOS_MACHO_HMAC_OFFSET) -> bytes:
    p = Path(macho_path)
    with p.open('rb') as fh:
        fh.seek(offset)
        chunk = fh.read(128)
    nul = chunk.find(b'\x00')
    b64_bytes = chunk[:nul] if nul != -1 else chunk
    return decode_hmac_key(b64_bytes)


def resolve_hmac_key(
    hmac_key_file: str | Path | None = None,
    apk_path: str | Path | None = None,
    ios_macho_path: str | Path | None = None,
) -> bytes | None:
    key_file = hmac_key_file or os.environ.get('AKAINE_BUNDLE_HMAC_KEY_FILE')
    if key_file:
        return load_key_from_file(key_file)
    apk = apk_path or os.environ.get('AKAINE_ANDROID_APK')
    if apk:
        return load_key_from_apk(apk)
    macho = ios_macho_path or os.environ.get('AKAINE_IOS_MACHO')
    if macho:
        return load_key_from_ios_macho(macho)
    return None


def compute_catalogue_tags(catalogue_bytes: Mapping[str, bytes], hmac_key: bytes) -> dict[str, str]:
    key = decode_hmac_key(hmac_key)
    tags: dict[str, str] = {}
    for cat_path in CATALOGUE_PATHS:
        if cat_path not in catalogue_bytes:
            raise ValueError(f'Missing required catalogue file: {cat_path}')
        digest = hmac.new(key, catalogue_bytes[cat_path], hashlib.sha256).digest()
        tags[cat_path] = base64.b64encode(digest).decode('ascii')
    return tags


def verify_catalogue_tags(
    catalogue_bytes: Mapping[str, bytes],
    path_to_details: Mapping[str, str],
    hmac_key: bytes,
) -> bool:
    expected = compute_catalogue_tags(catalogue_bytes, hmac_key)
    if not isinstance(path_to_details, Mapping):
        return False
    for cat_path, exp_tag in expected.items():
        actual = path_to_details.get(cat_path)
        if not isinstance(actual, str) or not hmac.compare_digest(actual, exp_tag):
            return False
    return True
