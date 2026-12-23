import base64
import hashlib
import hmac
import json
import os
import uuid
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT_V1 = b"\x01"
NONCE_SIZE = 12
KEY_SIZE = 32


class DecryptionError(Exception):
    pass


def _seal(key: bytes, plaintext: bytes, aad: str) -> bytes:
    nonce = os.urandom(NONCE_SIZE)
    return FORMAT_V1 + nonce + AESGCM(key).encrypt(nonce, plaintext, aad.encode())


def _open(key: bytes, blob: bytes, aad: str) -> bytes:
    if blob[:1] != FORMAT_V1:
        raise DecryptionError("unknown ciphertext format")
    nonce, ciphertext = blob[1 : 1 + NONCE_SIZE], blob[1 + NONCE_SIZE :]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad.encode())
    except (InvalidTag, ValueError) as error:
        raise DecryptionError("authentication failed") from error


def _decode_key(encoded: str) -> bytes:
    key = base64.b64decode(encoded, validate=True)
    if len(key) != KEY_SIZE:
        raise ValueError("key must be 32 bytes")
    return key


@dataclass(frozen=True)
class Keyring:
    active_id: str
    keys: dict[str, bytes] = field(repr=False)

    @classmethod
    def from_json(cls, raw: str) -> "Keyring":
        data = json.loads(raw)
        keys = {key_id: _decode_key(value) for key_id, value in data["keys"].items()}
        if data["active"] not in keys:
            raise ValueError("active key is missing from the keyring")
        return cls(data["active"], keys)

    def wrap(self, dek: bytes, user_id: uuid.UUID) -> tuple[str, bytes]:
        return self.active_id, _seal(self.keys[self.active_id], dek, f"dek|{user_id}")

    def unwrap(self, kek_id: str, wrapped: bytes, user_id: uuid.UUID) -> bytes:
        if kek_id not in self.keys:
            raise DecryptionError(f"unknown key id {kek_id}")
        return _open(self.keys[kek_id], wrapped, f"dek|{user_id}")


def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


class FieldCipher:
    def __init__(self, dek: bytes, user_id: uuid.UUID):
        self._dek = dek
        self.user_id = user_id

    def _aad(self, table: str, row_id: uuid.UUID) -> str:
        return f"{table}|{self.user_id}|{row_id}"

    def encrypt(self, plaintext: bytes, table: str, row_id: uuid.UUID) -> bytes:
        return _seal(self._dek, plaintext, self._aad(table, row_id))

    def decrypt(self, blob: bytes, table: str, row_id: uuid.UUID) -> bytes:
        return _open(self._dek, blob, self._aad(table, row_id))


def blind_index(value: str, encoded_key: str) -> bytes:
    normalized = value.strip().casefold().encode()
    return hmac.new(_decode_key(encoded_key), normalized, hashlib.sha256).digest()
