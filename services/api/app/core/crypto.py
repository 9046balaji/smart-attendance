"""AES-256-GCM utilities for FAISS artifact protection."""

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12


def encrypt_bytes(plaintext: bytes, key: bytes) -> bytes:
    """Encrypt bytes with AES-256-GCM and prepend nonce."""
    aesgcm = AESGCM(key)
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = aesgcm.encrypt(nonce, plaintext, None)
    return nonce + ciphertext


def decrypt_bytes(payload: bytes, key: bytes) -> bytes:
    """Decrypt nonce-prefixed AES-256-GCM payload."""
    if len(payload) < NONCE_SIZE:
        raise ValueError("Encrypted payload too short")
    nonce = payload[:NONCE_SIZE]
    ciphertext = payload[NONCE_SIZE:]
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, None)


def encrypt_file(input_path: str, output_path: str, key: bytes) -> None:
    """Encrypt a file and write nonce-prefixed ciphertext."""
    with open(input_path, "rb") as f:
        data = f.read()
    encrypted = encrypt_bytes(data, key)
    with open(output_path, "wb") as f:
        f.write(encrypted)


def decrypt_to_memory(file_path: str, key: bytes) -> bytes:
    """Decrypt an encrypted file directly to a bytes buffer in memory."""
    with open(file_path, "rb") as f:
        payload = f.read()
    return decrypt_bytes(payload, key)
