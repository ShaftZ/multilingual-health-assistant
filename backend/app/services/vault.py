import uuid
from typing import Any

from pydantic import BaseModel, TypeAdapter
from sqlalchemy.orm import Session

from app.models import UserKey
from app.security.crypto import FieldCipher, Keyring, new_data_key


class UserVault:
    def __init__(self, cipher: FieldCipher):
        self._cipher = cipher
        self.user_id = cipher.user_id

    @classmethod
    def create(cls, keyring: Keyring, user_id: uuid.UUID) -> tuple["UserVault", UserKey]:
        dek = new_data_key()
        kek_id, wrapped = keyring.wrap(dek, user_id)
        key = UserKey(user_id=user_id, kek_id=kek_id, wrapped_dek=wrapped)
        return cls(FieldCipher(dek, user_id)), key

    @classmethod
    def open(cls, session: Session, keyring: Keyring, user_id: uuid.UUID) -> "UserVault":
        key = session.get_one(UserKey, user_id)
        dek = keyring.unwrap(key.kek_id, key.wrapped_dek, user_id)
        return cls(FieldCipher(dek, user_id))

    def seal(self, value: BaseModel, table: str, row_id: uuid.UUID) -> bytes:
        return self._cipher.encrypt(value.model_dump_json().encode(), table, row_id)

    def unseal(self, blob: bytes, schema: Any, table: str, row_id: uuid.UUID) -> Any:
        return TypeAdapter(schema).validate_json(self._cipher.decrypt(blob, table, row_id))
