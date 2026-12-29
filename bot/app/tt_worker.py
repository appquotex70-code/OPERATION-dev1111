import asyncio
import json
import logging
import sys
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from app.config import load_settings
from app.database import (
    get_admin_notification_chats,
    ingest_tt_records,
    initialize_database,
)
from app.tt_parser import format_tt_notification, parse_tt_message


logger = logging.getLogger("operation.tt_worker")


def _required_text(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} অবশ্যই non-empty text হতে হবে।")
    return value.strip()


async def _notify_admins(text: str, chat_ids: list[int], token: str) -> list[int]:
    failed_chat_ids: list[int] = []
    async with Bot(token=token) as bot:
        for chat_id in chat_ids:
            try:
                await bot.send_message(chat_id=chat_id, text=text)
            except TelegramAPIError:
                logger.exception("Telegram Admin notification failed for a chat.")
                failed_chat_ids.append(chat_id)
    return failed_chat_ids


async def main() -> int:
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        raise ValueError("Bridge input JSON object হতে হবে।")

    text = _required_text(payload, "text")
    records = parse_tt_message(
        text,
        source_chat_id=_required_text(payload, "source_chat_id"),
        source_message_id=_required_text(payload, "source_message_id"),
        source_sender_id=_required_text(payload, "source_sender_id"),
        sender_name=_required_text(payload, "sender_name"),
        source_group_name=_required_text(payload, "source_group_name"),
        received_at=_required_text(payload, "received_at"),
    )
    initialize_database()

    if not records:
        print(json.dumps({"status": "ignored", "inserted": 0}), flush=True)
        return 0

    inserted = ingest_tt_records(records)
    if not inserted:
        print(json.dumps({"status": "duplicate", "inserted": 0}), flush=True)
        return 0

    chat_ids = get_admin_notification_chats()
    if not chat_ids:
        logger.warning(
            "TT saved but no Admin notification chats are registered; "
            "log in to the Telegram bot as Admin."
        )
        print(
            json.dumps(
                {
                    "status": "saved_without_admin_recipient",
                    "inserted": len(inserted),
                    "site_codes": [record.site_code for record in inserted],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 0

    settings = load_settings()
    failures = await _notify_admins(
        format_tt_notification(inserted),
        chat_ids,
        settings.bot_token,
    )
    if failures:
        print(
            json.dumps(
                {
                    "status": "notification_failed",
                    "inserted": len(inserted),
                    "failed_recipients": len(failures),
                    "site_codes": [record.site_code for record in inserted],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 1

    print(
        json.dumps(
            {
                "status": "notified",
                "inserted": len(inserted),
                "site_codes": [record.site_code for record in inserted],
                "admins_notified": len(chat_ids),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    try:
        raise SystemExit(asyncio.run(main()))
    except json.JSONDecodeError as error:
        logger.error("Bridge input JSON is invalid: %s", error)
        raise SystemExit(2) from error
    except ValueError as error:
        logger.error("%s", error)
        raise SystemExit(2) from error
