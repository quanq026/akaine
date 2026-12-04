"""Salted scrypt password hashing with transparent legacy SHA-256 verification."""

import hashlib
import hmac
import os
import re

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_SALT_BYTES = 16
LEGACY_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted scrypt."""
    if not isinstance(password, str) or password == '':
        raise ValueError('Password must be a non-empty string.')
    salt = os.urandom(SCRYPT_SALT_BYTES)
    dk = hashlib.scrypt(
        password.encode('utf-8'),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f'scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${dk.hex()}'


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """Verify a password against a scrypt or legacy SHA-256 digest.

    Returns (valid, needs_rehash). Never raises on malformed stored hashes.
    """
    if not isinstance(password, str) or password == '' or not isinstance(stored_hash, str) or not stored_hash:
        return False, False

    if stored_hash.startswith('scrypt$'):
        parts = stored_hash.split('$')
        if len(parts) != 6:
            return False, False
        _, n_str, r_str, p_str, salt_hex, dk_hex = parts
        try:
            n = int(n_str)
            r = int(r_str)
            p = int(p_str)
            if not (1024 <= n <= 1048576 and 1 <= r <= 32 and 1 <= p <= 16):
                return False, False
            salt = bytes.fromhex(salt_hex)
            expected_dk = bytes.fromhex(dk_hex)
            if not salt or not expected_dk:
                return False, False
            maxmem = 128 * n * r + 1024 * 1024
            derived = hashlib.scrypt(
                password.encode('utf-8'),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected_dk),
                maxmem=maxmem,
            )
        except (ValueError, OverflowError):
            return False, False
        return hmac.compare_digest(derived.hex(), expected_dk.hex()), False

    if LEGACY_SHA256_RE.fullmatch(stored_hash):
        candidate = hashlib.sha256(password.encode('utf-8')).hexdigest()
        matched = hmac.compare_digest(candidate, stored_hash)
        return matched, matched

    return False, False
