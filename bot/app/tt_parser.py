import re
from dataclasses import dataclass
from typing import Sequence


PGR_PATTERN = re.compile(r"\bPGR\b", re.IGNORECASE)
SITE_CODE_PATTERN = re.compile(r"(?<![A-Z0-9])CTG\d+(?![A-Z0-9])", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedTT:
    source_chat_id: str
    source_message_id: str
    source_sender_id: str
    sender_name: str
    source_group_name: str
    site_code: str
    work_type: str
    received_at: str


def parse_tt_message(
    text: str,
    *,
    source_chat_id: str,
    source_message_id: str,
    source_sender_id: str,
    sender_name: str,
    source_group_name: str,
    received_at: str,
) -> list[ParsedTT]:
    """PGR WhatsApp message থেকে প্রতিটি CTG site-এর আলাদা TT তৈরি করুন।"""
    if not PGR_PATTERN.search(text):
        return []

    site_codes = list(
        dict.fromkeys(
            match.group(0).upper()
            for match in SITE_CODE_PATTERN.finditer(text)
        )
    )
    return [
        ParsedTT(
            source_chat_id=source_chat_id,
            source_message_id=source_message_id,
            source_sender_id=source_sender_id,
            sender_name=sender_name,
            source_group_name=source_group_name,
            site_code=site_code,
            work_type="PG Running",
            received_at=received_at,
        )
        for site_code in site_codes
    ]


def format_tt_notification(records: Sequence[ParsedTT]) -> str:
    """নতুন TT-গুলোর জন্য Admin-কে পাঠানোর Telegram বার্তা তৈরি করুন।"""
    if not records:
        raise ValueError("নোটিফিকেশনের জন্য অন্তত একটি নতুন TT প্রয়োজন।")
    first = records[0]
    sites = ", ".join(record.site_code for record in records)
    return (
        "🆕 নতুন TT এসেছে\n"
        f"সাইট: {sites}\n"
        f"কাজ: {first.work_type}\n"
        f"প্রেরক: {first.sender_name or first.source_sender_id}\n"
        f"গ্রুপ: {first.source_group_name or first.source_chat_id}\n"
        f"সময়: {first.received_at}"
    )
