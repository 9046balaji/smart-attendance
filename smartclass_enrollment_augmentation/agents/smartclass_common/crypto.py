"""
SmartClass Crypto Utilities
===========================
AES-256-GCM encryption/decryption for FAISS artifacts.
Standardized for use across all agents.
"""

import os
import secrets
from typing import Optional, Tuple
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

NONCE_SIZE = 12

KEY_LOCATIONS = [
    "/dev/shm/faiss.key",
    "data/faiss.key.tmp",
    "../data/faiss.key.tmp",
]

def generate_key() -> bytes:
    """Generate a new AES-256 key (32 bytes)."""
    return AESGCM.generate_key(bit_length=256)

def derive_key_from_passphrase(passphrase: str, salt: Optional[bytes] = None) -> Tuple[bytes, bytes]:
    """Derive a 32-byte key from a passphrase using PBKDF2."""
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
    """Encrypt bytes with AES-256-GCM. Returns: nonce(12B) + ciphertext."""
    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(NONCE_SIZE)
    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)
    return nonce + ciphertext

def decrypt_bytes(payload: bytes, key: bytes) -> bytes:
    """Decrypt nonce-prefixed AES-256-GCM payload."""
    if len(payload) < NONCE_SIZE:
        raise ValueError("Encrypted payload too short")
    nonce = payload[:NONCE_SIZE]
    ciphertext = payload[NONCE_SIZE:]
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, associated_data=None)

def encrypt_file(input_path: str, output_path: str, key: bytes) -> int:
    """Encrypt a file and write to output_path."""
    with open(input_path, 'rb') as f:
        plaintext = f.read()
    encrypted = encrypt_bytes(plaintext, key)
    with open(output_path, 'wb') as f:
        f.write(encrypted)
    return len(encrypted)

def decrypt_to_memory(file_path: str, key: bytes) -> bytes:
    """Decrypt an encrypted file directly to memory."""
    with open(file_path, 'rb') as f:
        payload = f.read()
    return decrypt_bytes(payload, key)

def load_key(key_path: Optional[str] = None) -> bytes:
    """
    Attempt to load a 32-byte encryption key from various sources:
    1. Explicit path
    2. Default locations (SHM, local data)
    3. FAISS_ENCRYPTION_KEY environment variable (hex string)
    """
    if key_path and os.path.exists(key_path):
        with open(key_path, 'rb') as f:
            return f.read()
            
    for loc in KEY_LOCATIONS:
        if os.path.exists(loc):
            with open(loc, 'rb') as f:
                return f.read()
                
    env_key = os.environ.get("FAISS_ENCRYPTION_KEY")
    if env_key:
        try:
            return bytes.fromhex(env_key)
        except ValueError:
            # Fallback for raw string if not hex
            if len(env_key) == 32:
                return env_key.encode()
            raise
            
    raise FileNotFoundError(
        f"No encryption key found. Searched: {KEY_LOCATIONS} and FAISS_ENCRYPTION_KEY."
    )

def save_key(key: bytes, path: Optional[str] = None) -> str:
    """Save key to disk with restricted permissions."""
    if path is None:
        path = "/dev/shm/faiss.key" if os.path.isdir("/dev/shm") else "data/faiss.key.tmp"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, 'wb') as f:
        f.write(key)
    try:
        os.chmod(path, 0o400)
    except OSError:
        pass # Handle Windows or restricted filesystems
    return path
