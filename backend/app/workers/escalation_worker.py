import logging
import time
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db.session import get_engine
from app.security.crypto import Keyring
from app.services import push, reminders

INTERVAL_SECONDS = 30


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    log = logging.getLogger("escalation")
    settings = get_settings()
    keyring = Keyring.from_json(settings.secret("kek_keyring"))
    pusher = push.WebPusher(settings.secret("vapid_private_key"), settings.vapid_subject)
    while True:
        try:
            now = datetime.now(UTC)
            reminders.plan_all(get_engine(), now)
            reminders.notify_due(get_engine(), keyring, pusher, now)
            reminders.notify_again(get_engine(), keyring, pusher, now)
            reminders.escalate_missed(get_engine(), keyring, now)
        except Exception as error:
            log.error("escalation run failed: %s", type(error).__name__)
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
