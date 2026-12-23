import json
import uuid

import pytest

from app.security.crypto import DecryptionError, FieldCipher, Keyring, blind_index, new_data_key
from conftest import random_key


def test_roundtrip_uses_fresh_nonce():
    cipher = FieldCipher(new_data_key(), uuid.uuid4())
    row = uuid.uuid4()
    first = cipher.encrypt(b"140/90", "health_logs", row)
    second = cipher.encrypt(b"140/90", "health_logs", row)
    assert first != second
    assert b"140/90" not in first
    assert cipher.decrypt(first, "health_logs", row) == b"140/90"


@pytest.mark.parametrize("mutate", [lambda b: b[:-1] + bytes([b[-1] ^ 1]), lambda b: b[:5], lambda b: b"\x02" + b[1:]])
def test_tampering_is_detected(mutate):
    cipher = FieldCipher(new_data_key(), uuid.uuid4())
    row = uuid.uuid4()
    blob = cipher.encrypt(b"secret", "health_logs", row)
    with pytest.raises(DecryptionError):
        cipher.decrypt(mutate(blob), "health_logs", row)


def test_ciphertext_cannot_move_between_rows_tables_or_users():
    dek, user, row = new_data_key(), uuid.uuid4(), uuid.uuid4()
    blob = FieldCipher(dek, user).encrypt(b"secret", "health_logs", row)
    for cipher, table, target in [
        (FieldCipher(dek, user), "health_logs", uuid.uuid4()),
        (FieldCipher(dek, user), "medications", row),
        (FieldCipher(dek, uuid.uuid4()), "health_logs", row),
    ]:
        with pytest.raises(DecryptionError):
            cipher.decrypt(blob, table, target)


def test_wrapped_key_needs_the_right_kek(keyring):
    user, dek = uuid.uuid4(), new_data_key()
    kek_id, wrapped = keyring.wrap(dek, user)
    assert keyring.unwrap(kek_id, wrapped, user) == dek
    other = Keyring.from_json(json.dumps({"active": "k1", "keys": {"k1": random_key()}}))
    with pytest.raises(DecryptionError):
        other.unwrap(kek_id, wrapped, user)


def test_keyring_repr_hides_keys(keyring):
    assert "keys" not in repr(keyring)


def test_blind_index_is_keyed_and_normalized(index_key):
    assert blind_index(" Ayse@Example.de ", index_key) == blind_index("ayse@example.de", index_key)
    assert blind_index("ayse@example.de", index_key) != blind_index("ayse@example.de", random_key())
