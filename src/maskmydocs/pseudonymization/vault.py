"""Optional encrypted pseudonymization vault.

Reversible pseudonymization is opt-in and explicitly separate from the default
irreversible redaction workflow. The vault never stores the documents, only the
value-to-label mapping, and requires a passphrase.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from maskmydocs.errors import VaultError
from maskmydocs.pseudonymization.engine import Pseudonymizer


def _fernet(passphrase: str, salt: bytes):
    try:
        from cryptography.fernet import Fernet
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise VaultError(
            'Encrypted vaults need the cryptography package: pip install "maskmydocs[vault]"'
        ) from exc
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=390_000)
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


class PseudonymVault:
    """Encrypt/decrypt a pseudonym mapping with a passphrase."""

    FORMAT_VERSION = 1

    @staticmethod
    def save(pseudonymizer: Pseudonymizer, path: str | Path, passphrase: str) -> Path:
        if not passphrase:
            raise VaultError("A passphrase is required to encrypt the vault")
        destination = Path(path)
        salt = os.urandom(16)
        payload = json.dumps(pseudonymizer.export()).encode("utf-8")
        token = _fernet(passphrase, salt).encrypt(payload)
        document = {
            "version": PseudonymVault.FORMAT_VERSION,
            "kdf": "pbkdf2-sha256",
            "iterations": 390_000,
            "salt": base64.b64encode(salt).decode("ascii"),
            "token": token.decode("ascii"),
        }
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(document, indent=2), encoding="utf-8")
        try:
            os.chmod(destination, 0o600)
        except OSError:
            pass
        return destination

    @staticmethod
    def load(path: str | Path, passphrase: str) -> Pseudonymizer:
        source = Path(path)
        if not source.exists():
            raise VaultError(f"Vault file not found: {source}")
        try:
            document = json.loads(source.read_text(encoding="utf-8"))
            salt = base64.b64decode(document["salt"])
            token = document["token"].encode("ascii")
            payload = _fernet(passphrase, salt).decrypt(token)
            return Pseudonymizer.from_export(json.loads(payload.decode("utf-8")))
        except VaultError:
            raise
        except Exception as exc:
            raise VaultError(
                "Could not open the vault. The passphrase may be wrong or the file corrupted."
            ) from exc
