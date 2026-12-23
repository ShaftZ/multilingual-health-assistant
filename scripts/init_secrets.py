import base64
import json
import secrets
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "secrets"


def random_key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode()


def vapid_key() -> str:
    order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
    scalar = secrets.randbelow(order - 1) + 1
    return base64.urlsafe_b64encode(scalar.to_bytes(32, "big")).rstrip(b"=").decode()


def main() -> None:
    TARGET.mkdir(mode=0o700, exist_ok=True)
    values = {
        "postgres_password": secrets.token_urlsafe(32),
        "redis_password": secrets.token_urlsafe(32),
        "kek_keyring": json.dumps({"active": "k1", "keys": {"k1": random_key()}}),
        "blind_index_key": random_key(),
        "vapid_private_key": vapid_key(),
    }
    for name, value in values.items():
        path = TARGET / name
        if path.exists():
            print(f"kept     {name}")
            continue
        path.write_text(value, encoding="utf-8", newline="")
        path.chmod(0o644)
        print(f"created  {name}")


if __name__ == "__main__":
    main()
