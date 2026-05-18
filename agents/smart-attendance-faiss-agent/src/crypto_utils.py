"""
Crypto Utilities for FAISS Index Encryption
============================================
AES-256-GCM encryption/decryption for index files.
Ensures face embeddings are never stored in plaintext on disk.
"""

import os
import secrets
from pathlib import Path
from typing import Optional, Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes


KEY_LOCATIONS = [
    "/dev/shm/faiss.key",
    "data/faiss.key.tmp",
]


def generate_key() -> bytes:
    """Generate a new AES-256 key (32 bytes)."""
    return AESGCM.generate_key(bit_length=256)


def derive_key_from_passphrase(passphrase: str, salt: Optional[bytes] = None) -> Tuple[bytes, bytes]:
    if salt is None:
        salt = secrets.token_bytes(16)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480_000,
    )
    key = kdf.derive(passphrase.encode())
    return key, salt


def encrypt_bytes(plaintext: bytes, key: bytes) -> bytes:
    """Encrypt with AES-256-GCM. Returns: nonce(12B) + ciphertext + tag(16B)"""
    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(12)
    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)
    return nonce + ciphertext


def decrypt_bytes(blob: bytes, key: bytes) -> bytes:
    """Decrypt AES-256-GCM blob. Raises InvalidTag if tampered."""
    aesgcm = AESGCM(key)
    nonce = blob[:12]
    ciphertext = blob[12:]
    return aesgcm.decrypt(nonce, ciphertext, associated_data=None)


def encrypt_file(input_path: str, output_path: str, key: bytes) -> int:
    with open(input_path, 'rb') as f:
        plaintext = f.read()
    encrypted = encrypt_bytes(plaintext, key)
    with open(output_path, 'wb') as f:
        f.write(encrypted)
    return len(encrypted)


def decrypt_file(input_path: str, output_path: str, key: bytes) -> int:
    with open(input_path, 'rb') as f:
        blob = f.read()
    plaintext = decrypt_bytes(blob, key)
    with open(output_path, 'wb') as f:
        f.write(plaintext)
    return len(plaintext)


def decrypt_to_memory(file_path: str, key: bytes) -> bytes:
    """Decrypt directly into memory (no temp file). Preferred for FAISS loading."""
    with open(file_path, 'rb') as f:
        blob = f.read()
    return decrypt_bytes(blob, key)


def load_key(key_path: Optional[str] = None) -> bytes:
    if key_path and os.path.exists(key_path):
        with open(key_path, 'rb') as f:
            return f.read()
    for loc in KEY_LOCATIONS:
        if os.path.exists(loc):
            with open(loc, 'rb') as f:
                return f.read()
    env_key = os.environ.get("FAISS_ENCRYPTION_KEY")
    if env_key:
        return bytes.fromhex(env_key)
    raise FileNotFoundError(
        f"No encryption key found. Checked: {KEY_LOCATIONS} and FAISS_ENCRYPTION_KEY env var."
    )


def save_key(key: bytes, path: Optional[str] = None) -> str:
    if path is None:
        path = "/dev/shm/faiss.key" if os.path.isdir("/dev/shm") else "data/faiss.key.tmp"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, 'wb') as f:
        f.write(key)
    os.chmod(path, 0o400)
    return path
