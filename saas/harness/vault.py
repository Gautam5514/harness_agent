"""Encrypting coach API keys and bot tokens.

AES-256-GCM with a master key from HARNESS_MASTER_KEYS. Each ciphertext is bound
to its owner and purpose (associated data), so a ciphertext copied into another
coach's row will not decrypt. Key versions allow rotation: add a new key with a
higher version; old rows still decrypt with their version until re-encrypted.

Phase 2: replace the env master key with a cloud KMS (envelope encryption).
"""

import base64
import os
import secrets as _secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class SecretError(RuntimeError):
    pass


def _keys():
    """HARNESS_MASTER_KEYS='1:<base64 32 bytes>,2:<base64 32 bytes>'"""
    raw = os.environ.get("HARNESS_MASTER_KEYS", "")
    keys = {}
    for part in filter(None, (p.strip() for p in raw.split(","))):
        version, _, value = part.partition(":")
        key = base64.b64decode(value)
        if len(key) != 32:
            raise SecretError(f"Master key {version} must be 32 bytes.")
        keys[int(version)] = key
    if not keys:
        raise SecretError("HARNESS_MASTER_KEYS is not set.")
    return keys


def new_master_key():
    return base64.b64encode(_secrets.token_bytes(32)).decode()


def encrypt(plaintext, *, owner, purpose):
    """-> (ciphertext bytes, key version)"""
    keys = _keys()
    version = max(keys)
    nonce = _secrets.token_bytes(12)
    aad = f"{owner}|{purpose}".encode()
    return nonce + AESGCM(keys[version]).encrypt(nonce, plaintext.encode(), aad), version


def decrypt(blob, version, *, owner, purpose):
    keys = _keys()
    if version not in keys:
        raise SecretError(f"Master key version {version} is missing.")
    blob = bytes(blob)
    try:
        return AESGCM(keys[version]).decrypt(blob[:12], blob[12:],
                                             f"{owner}|{purpose}".encode()).decode()
    except Exception:
        raise SecretError("Could not decrypt (wrong owner, purpose or master key).") from None
