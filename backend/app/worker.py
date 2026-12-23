import logging
import time

from redis import Redis, RedisError

from app.core.config import get_settings
from app.db.session import get_engine
from app.security.crypto import Keyring
from app.services import alerts
from app.services.notifier import get_notifier

POLL_SECONDS = 5


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    log = logging.getLogger("worker")
    settings = get_settings()
    keyring = Keyring.from_json(settings.secret("kek_keyring"))
    notifier = get_notifier()
    redis = Redis(
        host=settings.redis_host, password=settings.secret("redis_password"), socket_timeout=POLL_SECONDS + 5
    )
    log.info("channels: %s", ", ".join(c.name for c in notifier.channels) or "none")
    while True:
        try:
            redis.brpop([alerts.QUEUE], timeout=POLL_SECONDS)
        except RedisError:
            log.error("queue unavailable, polling the database")
            time.sleep(POLL_SECONDS)
        try:
            alerts.process_due(get_engine(), keyring, notifier)
        except Exception as error:
            log.error("processing failed: %s", type(error).__name__)
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
