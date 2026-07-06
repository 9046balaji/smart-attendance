"""
TC-01 to TC-05 — smartclass_common/crypto.py
Covers: encrypt/decrypt round-trip, tampered-ciphertext rejection,
        PBKDF2 key derivation determinism, load_key env-var path, save_key.
"""
import os
import pytest
from cryptography.exceptions import InvalidTag

from smartclass_common.crypto import (
    decrypt_bytes,
    derive_key_from_passphrase,
    encrypt_bytes,
    generate_key,
    load_key,
    save_key,
)


# ── TC-01 ─────────────────────────────────────────────────────────────────────

def test_tampered_ciphertext_raises_invalid_tag():
    """TC-01: Any modification to ciphertext or tag must raise InvalidTag."""
    key = generate_key()
    plaintext = b"sensitive attendance data"
    payload = encrypt_bytes(plaintext, key)

    # Flip the last byte of the authentication tag
    tampered = bytearray(payload)
    tampered[-1] ^= 0xFF
    with pytest.raises(InvalidTag):
        decrypt_bytes(bytes(tampered), key)


def test_tampered_nonce_raises_invalid_tag():
    """TC-01b: Corrupting the nonce also invalidates the tag."""
    key = generate_key()
    payload = encrypt_bytes(b"hello", key)
    tampered = bytearray(payload)
    tampered[0] ^= 0x01          # Corrupt nonce byte 0
    with pytest.raises(InvalidTag):
        decrypt_bytes(bytes(tampered), key)


def test_payload_too_short_raises_value_error():
    """TC-01c: Payload shorter than nonce size (12 bytes) raises ValueError."""
    key = generate_key()
    with pytest.raises(ValueError, match="too short"):
        decrypt_bytes(b"\x00" * 5, key)


# ── TC-02 ─────────────────────────────────────────────────────────────────────

def test_derive_key_same_passphrase_same_salt_is_deterministic():
    """TC-02a: Same passphrase + same salt → identical key."""
    import secrets
    salt = secrets.token_bytes(16)
    key1, _ = derive_key_from_passphrase("hunter2", salt=salt)
    key2, _ = derive_key_from_passphrase("hunter2", salt=salt)
    assert key1 == key2
    assert len(key1) == 32


def test_derive_key_different_salt_produces_different_key():
    """TC-02b: Different salt → different key even with same passphrase."""
    import secrets
    key1, _ = derive_key_from_passphrase("hunter2", salt=secrets.token_bytes(16))
    key2, _ = derive_key_from_passphrase("hunter2", salt=secrets.token_bytes(16))
    assert key1 != key2


def test_derive_key_auto_generates_salt_when_none():
    """TC-02c: When salt=None, a random salt is generated and returned."""
    key1, salt1 = derive_key_from_passphrase("pass")
    key2, salt2 = derive_key_from_passphrase("pass")
    # Two independent calls produce different salts (astronomically unlikely to collide)
    assert salt1 != salt2
    assert key1 != key2


# ── TC-03 ─────────────────────────────────────────────────────────────────────

def test_encrypt_decrypt_round_trip_identity():
    """TC-03: Encrypt then decrypt returns original plaintext."""
    key = generate_key()
    for plaintext in [b"", b"a", b"x" * 10_000]:
        assert decrypt_bytes(encrypt_bytes(plaintext, key), key) == plaintext


def test_encrypt_produces_unique_nonces():
    """TC-03b: Two encryptions of the same plaintext differ (random nonce)."""
    key = generate_key()
    ct1 = encrypt_bytes(b"hello", key)
    ct2 = encrypt_bytes(b"hello", key)
    assert ct1 != ct2


# ── TC-04 ─────────────────────────────────────────────────────────────────────

def test_load_key_from_env_hex(monkeypatch, tmp_path):
    """TC-04a: Valid 64-char hex string in env var → 32-byte key."""
    key = generate_key()
    monkeypatch.setenv("FAISS_ENCRYPTION_KEY", key.hex())
    # Ensure no default key files exist
    monkeypatch.chdir(tmp_path)
    loaded = load_key()
    assert loaded == key


def test_load_key_invalid_hex_raises(monkeypatch, tmp_path):
    """TC-04b: Non-hex string that is not 32 chars raises ValueError."""
    monkeypatch.setenv("FAISS_ENCRYPTION_KEY", "not-valid-hex!!")
    monkeypatch.chdir(tmp_path)
    with pytest.raises((ValueError, FileNotFoundError)):
        load_key()


def test_load_key_from_explicit_path(tmp_path):
    """TC-04c: load_key(explicit_path) reads from that file."""
    key = generate_key()
    key_file = tmp_path / "mykey.bin"
    key_file.write_bytes(key)
    assert load_key(str(key_file)) == key


# ── TC-05 ─────────────────────────────────────────────────────────────────────

def test_save_key_writes_correct_bytes(tmp_path):
    """TC-05a: save_key writes exactly 32 bytes to the specified path."""
    key = generate_key()
    path = str(tmp_path / "test.key")
    returned_path = save_key(key, path=path)
    assert returned_path == path
    assert open(path, "rb").read() == key


def test_save_key_creates_parent_directories(tmp_path):
    """TC-05b: save_key creates nested parent directories automatically."""
    key = generate_key()
    path = str(tmp_path / "a" / "b" / "c" / "nested.key")
    save_key(key, path=path)
    assert os.path.exists(path)
    assert open(path, "rb").read() == key
