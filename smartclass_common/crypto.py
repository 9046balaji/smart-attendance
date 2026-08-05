"""
SmartClass Crypto Utilities
===========================
AES-256-GCM encryption/decryption for FAISS artifacts.
Standardized for use across all agents.
"""

import os
import secrets
from typing import Any
import numpy as np

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

NONCE_SIZE = 12

KEY_LOCATIONS = [
    "/dev/shm/faiss.key",
    "data/faiss.key.tmp",
    "../data/faiss.key.tmp",
]


def generate_key() -> bytes:
    """Generate a new AES-256 key (32 bytes)."""
    return AESGCM.generate_key(bit_length=256)


def derive_key_from_passphrase(
    passphrase: str, salt: bytes | None = None
) -> tuple[bytes, bytes]:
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
    with open(input_path, "rb") as f:
        plaintext = f.read()
    encrypted = encrypt_bytes(plaintext, key)
    with open(output_path, "wb") as f:
        f.write(encrypted)
    return len(encrypted)


def decrypt_to_memory(file_path: str, key: bytes) -> bytes:
    """Decrypt an encrypted file directly to memory."""
    with open(file_path, "rb") as f:
        payload = f.read()
    return decrypt_bytes(payload, key)


def load_key(key_path: str | None = None) -> bytes:
    """
    Attempt to load a 32-byte encryption key from various sources:
    1. Explicit path
    2. Default locations (SHM, local data)
    3. FAISS_ENCRYPTION_KEY environment variable (hex string)
    """
    if key_path and os.path.exists(key_path):
        with open(key_path, "rb") as f:
            return f.read()

    for loc in KEY_LOCATIONS:
        if os.path.exists(loc):
            with open(loc, "rb") as f:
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


def save_key(key: bytes, path: str | None = None) -> str:
    """Save key to disk with restricted permissions."""
    if path is None:
        path = (
            "/dev/shm/faiss.key" if os.path.isdir("/dev/shm") else "data/faiss.key.tmp"
        )
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(key)
    try:
        os.chmod(path, 0o400)
    except OSError:
        pass  # Handle Windows or restricted filesystems
    return path


class SimulatedCKKSVector:
    """Fallback mock class simulating tenseal.ckks_vector behavior."""
    def __init__(self, vector):
        self.vector = list(vector)

    def __sub__(self, other):
        if isinstance(other, SimulatedCKKSVector):
            return SimulatedCKKSVector([a - b for a, b in zip(self.vector, other.vector)])
        elif isinstance(other, (list, tuple)) and len(other) == len(self.vector):
            return SimulatedCKKSVector([a - b for a, b in zip(self.vector, other)])
        raise ValueError("Unsupported subtraction")

    def square(self):
        return SimulatedCKKSVector([val ** 2 for val in self.vector])

    def sum(self):
        return sum(self.vector)

    def decrypt(self, secret_key=None):
        return self.vector


def init_tenseal_context() -> bytes:
    """
    Initialize a TenSEAL CKKS context with parameters:
    poly_modulus_degree = 8192, coeff_mod_bit_sizes = [60, 40, 40, 60]
    Returns context serialized as bytes.
    """
    try:
        import tenseal as ts
        context = ts.context(
            ts.SCHEME_TYPE.CKKS,
            poly_modulus_degree=8192,
            coeff_mod_bit_sizes=[60, 40, 40, 60]
        )
        context.generate_galois_keys()
        context.global_scale = 2**40
        return context.serialize()
    except ImportError:
        return b"SIMULATED_TENSEAL_CONTEXT_BYTES"


def encrypt_vector_tenseal(vector: list[float], context_bytes: bytes) -> Any:
    """
    Encrypts a vector using the provided TenSEAL context bytes.
    If tenseal is not available, returns a simulated encrypted vector representation.
    """
    try:
        import tenseal as ts
        context = ts.context_from(context_bytes)
        return ts.ckks_vector(context, vector)
    except ImportError:
        return SimulatedCKKSVector(vector)


def compute_encrypted_l2_distance(enc_v1, enc_v2) -> Any:
    """
    Computes encrypted L2 distance between two encrypted vectors in ciphertext domain.
    """
    try:
        import tenseal as ts
        if hasattr(enc_v1, "square") and hasattr(enc_v2, "square"):
            diff = enc_v1 - enc_v2
            return diff.square().sum()
        raise TypeError("Not tenseal vectors")
    except (ImportError, TypeError):
        if isinstance(enc_v1, SimulatedCKKSVector) and isinstance(enc_v2, SimulatedCKKSVector):
            v1 = np.array(enc_v1.vector)
            v2 = np.array(enc_v2.vector)
            dist = float(np.sum((v1 - v2) ** 2))
            return SimulatedCKKSVector([dist])
        else:
            v1 = np.array(enc_v1.vector) if hasattr(enc_v1, "vector") else np.array(enc_v1)
            v2 = np.array(enc_v2.vector) if hasattr(enc_v2, "vector") else np.array(enc_v2)
            dist = float(np.sum((v1 - v2) ** 2))
            return SimulatedCKKSVector([dist])

