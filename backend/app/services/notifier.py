import argparse
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import requests
from pydantic_settings import BaseSettings, SettingsConfigDict

TIMEOUT = 10

log = logging.getLogger("notifier")


@dataclass(frozen=True)
class Recipient:
    phone: str
    email: str = ""
    telegram_chat_id: str = ""


@dataclass(frozen=True)
class Message:
    subject: str
    body: str
    short: str


class Channel(Protocol):
    name: str
    simulated: bool

    def reaches(self, recipient: Recipient) -> bool: ...

    def send(self, recipient: Recipient, message: Message) -> None: ...


class DeliveryFailed(Exception):
    pass


class TelegramChannel:
    name = "telegram"
    simulated = False

    def __init__(self, token: str, session: requests.Session | None = None):
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self._session = session or requests.Session()

    def reaches(self, recipient: Recipient) -> bool:
        return bool(recipient.telegram_chat_id)

    def send(self, recipient: Recipient, message: Message) -> None:
        try:
            response = self._session.post(
                self._url,
                json={"chat_id": recipient.telegram_chat_id, "text": message.body},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except requests.RequestException as error:
            raise DeliveryFailed(type(error).__name__) from None
        if response.status_code != 200:
            raise DeliveryFailed(f"status {response.status_code}")


class EmailChannel:
    name = "email"
    simulated = False

    def __init__(self, host: str, port: int, sender: str, user: str, password: str, starttls: bool):
        self._host, self._port, self._sender = host, port, sender
        self._user, self._password, self._starttls = user, password, starttls

    def reaches(self, recipient: Recipient) -> bool:
        return bool(recipient.email)

    def send(self, recipient: Recipient, message: Message) -> None:
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = self._sender, recipient.email, message.subject
        mail.set_content(message.body)
        context = ssl.create_default_context()
        if self._port == 465:
            server = smtplib.SMTP_SSL(self._host, self._port, timeout=TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(self._host, self._port, timeout=TIMEOUT)
        with server:
            if self._starttls and self._port != 465:
                server.starttls(context=context)
            if self._user:
                server.login(self._user, self._password)
            server.send_message(mail)


class SmsGatewayChannel:
    name = "sms"
    simulated = False

    def __init__(self, url: str, token: str, session: requests.Session | None = None):
        if not url.startswith("https://"):
            raise ValueError("SMS_GATEWAY_URL must use https")
        self._url, self._token = url, token
        self._session = session or requests.Session()

    def reaches(self, recipient: Recipient) -> bool:
        return bool(recipient.phone)

    def send(self, recipient: Recipient, message: Message) -> None:
        try:
            response = self._session.post(
                self._url,
                json={"to": recipient.phone, "text": message.short},
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except requests.RequestException as error:
            raise DeliveryFailed(type(error).__name__) from None
        if not 200 <= response.status_code < 300:
            raise DeliveryFailed(f"status {response.status_code}")


class ConsoleChannel:
    name = "console"
    simulated = True

    def reaches(self, recipient: Recipient) -> bool:
        return True

    def send(self, recipient: Recipient, message: Message) -> None:
        print(
            f"--- TEST ONLY, nothing was sent ---\n[email] {message.subject}\n{message.body}\n"
            f"[sms {len(message.short)} characters] {message.short}",
            flush=True,
        )


class Notifier:
    def __init__(self, channels: list[Channel]):
        self.channels = channels

    def send(self, recipient: Recipient, message: Message) -> str:
        usable = [channel for channel in self.channels if channel.reaches(recipient)]
        if not usable:
            log.error("no configured channel reaches this contact, nothing was sent")
            return "failed"
        delivered = []
        for channel in usable:
            try:
                channel.send(recipient, message)
                delivered.append(channel)
            except Exception as error:
                log.error("channel %s failed: %s", channel.name, type(error).__name__)
        if not delivered:
            raise DeliveryFailed("every channel failed")
        return "simulated" if all(channel.simulated for channel in delivered) else "sent"


class NotifierSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore")

    notifier_channels: str = ""
    telegram_bot_token: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_from: str = ""
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    sms_gateway_url: str = ""
    sms_gateway_token: str = ""


def build(settings: NotifierSettings) -> Notifier:
    channels: list[Channel] = []
    for name in filter(None, (part.strip() for part in settings.notifier_channels.split(","))):
        if name == "console":
            channels.append(ConsoleChannel())
        elif name == "telegram" and settings.telegram_bot_token:
            channels.append(TelegramChannel(settings.telegram_bot_token))
        elif name == "email" and settings.smtp_host and settings.smtp_from:
            channels.append(
                EmailChannel(
                    settings.smtp_host, settings.smtp_port, settings.smtp_from,
                    settings.smtp_user, settings.smtp_password, settings.smtp_starttls,
                )
            )
        elif name == "sms" and settings.sms_gateway_url:
            channels.append(SmsGatewayChannel(settings.sms_gateway_url, settings.sms_gateway_token))
        else:
            raise ValueError(f"notification channel is unknown or not fully configured: {name}")
    return Notifier(channels)


@lru_cache
def get_notifier() -> Notifier:
    return build(NotifierSettings())


def main() -> None:
    parser = argparse.ArgumentParser(description="send one test message through the channels in .env")
    parser.add_argument("--telegram", default="", help="chat id")
    parser.add_argument("--email", default="")
    parser.add_argument("--phone", default="")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    notifier = build(NotifierSettings())
    print("channels:", ", ".join(channel.name for channel in notifier.channels) or "none")
    message = Message("Test: Sağlık Asistanı", "Bu bir deneme mesajıdır. Test message.", "Deneme / Test")
    print("result:", notifier.send(Recipient(args.phone, args.email, args.telegram), message))


if __name__ == "__main__":
    main()
