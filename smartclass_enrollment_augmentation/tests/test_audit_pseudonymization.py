"""
Tests for keyed pseudonymization in the DPDP audit logger.

Institutional roll numbers are a small, highly structured space, so an unkeyed
SHA-256 digest can be reversed by enumeration and provides no real protection.
These tests pin the HMAC behaviour and the unkeyed fallback.
"""

import hashlib
import hmac
import json
import os
import tempfile

from utils.audit_logger import AuditLogger

_STUDENT = "221FA18101"


def _log_one(logger: AuditLogger) -> dict:
    logger.log_enrollment_start(_STUDENT, source_image_hash="deadbeef")
    logger.close()
    with open(logger.log_path, encoding="utf-8") as f:
        return json.loads(f.readline())


def _tmp_log() -> str:
    return os.path.join(tempfile.mkdtemp(), "audit.jsonl")


class TestKeyedPseudonymization:
    def test_hmac_used_when_key_supplied(self) -> None:
        path = _tmp_log()
        entry = _log_one(AuditLogger(path, pseudonym_key="s3cret"))
        expected = hmac.new(b"s3cret", _STUDENT.encode(), hashlib.sha256).hexdigest()
        assert entry["student_id_hash"] == expected

    def test_keyed_hash_differs_from_plain_sha256(self) -> None:
        """The whole point: the digest must not be enumerable offline."""
        path = _tmp_log()
        entry = _log_one(AuditLogger(path, pseudonym_key="s3cret"))
        plain = hashlib.sha256(_STUDENT.encode()).hexdigest()
        assert entry["student_id_hash"] != plain

    def test_different_keys_produce_different_hashes(self) -> None:
        a = _log_one(AuditLogger(_tmp_log(), pseudonym_key="key-a"))
        b = _log_one(AuditLogger(_tmp_log(), pseudonym_key="key-b"))
        assert a["student_id_hash"] != b["student_id_hash"]

    def test_same_key_is_stable_across_loggers(self) -> None:
        """Stable pseudonyms are required to correlate a student's events."""
        a = _log_one(AuditLogger(_tmp_log(), pseudonym_key="same"))
        b = _log_one(AuditLogger(_tmp_log(), pseudonym_key="same"))
        assert a["student_id_hash"] == b["student_id_hash"]

    def test_key_read_from_environment(self, monkeypatch) -> None:
        monkeypatch.setenv("EAP_AUDIT_PSEUDONYM_KEY", "env-key")
        entry = _log_one(AuditLogger(_tmp_log()))
        expected = hmac.new(b"env-key", _STUDENT.encode(), hashlib.sha256).hexdigest()
        assert entry["student_id_hash"] == expected


class TestUnkeyedFallback:
    def test_falls_back_to_sha256_without_key(self, monkeypatch) -> None:
        monkeypatch.delenv("EAP_AUDIT_PSEUDONYM_KEY", raising=False)
        entry = _log_one(AuditLogger(_tmp_log()))
        assert entry["student_id_hash"] == hashlib.sha256(_STUDENT.encode()).hexdigest()

    def test_raw_id_never_appears_in_log(self, monkeypatch) -> None:
        """No PII in the audit trail, keyed or not."""
        monkeypatch.delenv("EAP_AUDIT_PSEUDONYM_KEY", raising=False)
        path = _tmp_log()
        _log_one(AuditLogger(path))
        with open(path, encoding="utf-8") as f:
            assert _STUDENT not in f.read()
