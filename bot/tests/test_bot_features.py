import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import Chat, Message
from app import config, database, tt_worker
from app.config import Settings
from app.keyboards import home_keyboard
from app.main import (
    ScreenReplacementMiddleware,
    decorate_bot_text,
    employee_dot,
    haversine_km,
)
from app.tt_parser import format_tt_notification, parse_tt_message


TT_SAMPLE_ONE = """@MD SOHEL RANA Bhai, Please send PGR team at following sites
CTG0755
CTG0080
CTG0329"""

TT_SAMPLE_TWO = """@MD SOHEL RANA Bhai, Please send PGR team at following sites
CTG0076
CTG1157
CTG0185"""


class BotFeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.previous_database_path = os.environ.get("DATABASE_PATH")
        os.environ["DATABASE_PATH"] = str(Path(self.temp_dir.name) / "test.sqlite3")
        database.initialize_database()

    def tearDown(self) -> None:
        if self.previous_database_path is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = self.previous_database_path
        self.temp_dir.cleanup()

    def parse_sample(self, text: str, message_id: str = "message-1"):
        return parse_tt_message(
            text,
            source_chat_id="group-jid",
            source_message_id=message_id,
            source_sender_id="sender-jid",
            sender_name="MD SOHEL RANA",
            source_group_name="PGR Operations",
            received_at="2025-06-30T12:30:00+00:00",
        )

    def test_dashboard_counts_and_employee_deactivation(self) -> None:
        self.assertEqual(database.dashboard_counts(), (0, 0, 0))
        database.add_employee("EMP001", "Test Employee")
        self.assertEqual(database.dashboard_counts(), (1, 0, 0))
        self.assertTrue(database.remove_employee("EMP001"))
        self.assertEqual(database.dashboard_counts(), (0, 0, 0))
        self.assertFalse(database.remove_employee("EMP001"))

    def test_dashboard_status_counts_active_duty_tt_and_gps_issues(self) -> None:
        database.add_employee("EMP001", "Test Employee")
        self.assertEqual(database.dashboard_status_counts(), (0, 0, 0))
        with database.connect() as connection:
            connection.execute(
                """
                UPDATE employees
                SET is_on_duty = 1, gps_on = 0, data_on = 1, updated_at = ?
                WHERE employee_id = ?
                """,
                (datetime.now(timezone.utc).isoformat(), "EMP001"),
            )
        self.assertEqual(database.dashboard_status_counts(), (1, 0, 1))

        database.ingest_tt_records(self.parse_sample("PGR CTG0555"))
        self.assertEqual(database.dashboard_status_counts(), (1, 1, 1))

    def test_authenticated_admin_chat_is_saved_for_tt_notifications(self) -> None:
        database.register_admin_notification_chat(12345, 67890)
        database.register_admin_notification_chat(12345, 67890)
        self.assertEqual(database.get_admin_notification_chats(), [67890])

    def test_bot_screens_edit_existing_message_and_add_helpful_icon(self) -> None:
        self.assertEqual(decorate_bot_text("আবার চেষ্টা করুন"), "ℹ️ আবার চেষ্টা করুন")
        self.assertEqual(decorate_bot_text("📍 Site"), "📍 Site")
        middleware = ScreenReplacementMiddleware()
        calls = []

        async def make_request(_bot, method):
            calls.append(method)
            return Message(
                message_id=15,
                date=datetime.now(timezone.utc),
                chat=Chat(id=67890, type="private"),
                text=getattr(method, "text", None),
            )

        first = asyncio.run(
            middleware(
                make_request,
                None,
                SendMessage(
                    chat_id=67890,
                    text="প্রথম Screen",
                    reply_markup=home_keyboard(),
                ),
            )
        )
        second = asyncio.run(
            middleware(
                make_request,
                None,
                SendMessage(
                    chat_id=67890,
                    text="পরের Screen",
                    reply_markup=home_keyboard(),
                ),
            )
        )

        self.assertEqual(first.message_id, second.message_id)
        self.assertIsInstance(calls[0], SendMessage)
        self.assertIsInstance(calls[1], EditMessageText)
        self.assertEqual(calls[1].text, "ℹ️ পরের Screen")

    def test_live_status_uses_duty_gps_and_update_age(self) -> None:
        database.add_employee("EMP001", "Test Employee")
        employee = database.get_live_employees()[0]
        self.assertEqual(employee_dot(employee), "⚫")

        with database.connect() as connection:
            connection.execute(
                """
                UPDATE employees
                SET is_on_duty = 1, gps_on = 1, data_on = 1, updated_at = ?
                WHERE employee_id = ?
                """,
                (datetime.now(timezone.utc).isoformat(), "EMP001"),
            )
        self.assertEqual(employee_dot(database.get_live_employees()[0]), "🟢")

        with database.connect() as connection:
            connection.execute(
                "UPDATE employees SET gps_on = 0 WHERE employee_id = ?",
                ("EMP001",),
            )
        self.assertEqual(employee_dot(database.get_live_employees()[0]), "🔴")

    def test_office_location_and_distance(self) -> None:
        database.set_office_location(22.3, 91.8)
        self.assertEqual(database.get_office_location(), (22.3, 91.8))
        self.assertEqual(haversine_km(22.3, 91.8, 22.3, 91.8), 0)

    def test_tt_assignment_populates_movement_and_employee_profile(self) -> None:
        database.add_employee("EMP001", "Test Employee")
        self.assertTrue(
            database.update_employee_profile(
                "EMP001",
                "Test address",
                "Technician",
                "+8801000000000",
            )
        )
        self.assertTrue(database.set_employee_photo("EMP001", b"test-image"))
        records = parse_tt_message(
            "PGR team for CTG0001",
            source_chat_id="group-jid",
            source_message_id="message-1",
            source_sender_id="sender-jid",
            sender_name="Test Sender",
            source_group_name="Test Group",
            received_at=datetime.now(timezone.utc).isoformat(),
        )
        self.assertEqual(database.ingest_tt_records(records), records)
        ticket = database.get_active_tts()[0]
        self.assertTrue(database.assign_tt(ticket["tt_id"], "EMP001", 25))
        self.assertEqual(database.get_active_tts()[0]["full_name"], "Test Employee")

        movement = database.get_live_employees()[0]
        self.assertEqual(movement["destination_site_code"], "CTG0001")
        self.assertEqual(movement["eta_minutes"], 25)
        profile = database.get_employee("EMP001")
        self.assertEqual(profile["home_address"], "Test address")
        self.assertEqual(profile["designation"], "Technician")
        self.assertEqual(profile["photo"], b"test-image")
        self.assertTrue(database.remove_employee("EMP001"))
        ticket = database.get_active_tts()[0]
        self.assertIsNone(ticket["assigned_employee_id"])
        self.assertEqual(ticket["status"], "open")

    def test_both_whatsapp_samples_extract_three_pg_running_sites(self) -> None:
        expected = [
            ["CTG0755", "CTG0080", "CTG0329"],
            ["CTG0076", "CTG1157", "CTG0185"],
        ]
        for sample, site_codes in zip((TT_SAMPLE_ONE, TT_SAMPLE_TWO), expected):
            with self.subTest(site_codes=site_codes):
                records = self.parse_sample(sample)
                self.assertEqual([record.site_code for record in records], site_codes)
                self.assertEqual({record.work_type for record in records}, {"PG Running"})
                self.assertTrue(
                    all(record.sender_name == "MD SOHEL RANA" for record in records)
                )
                self.assertTrue(
                    all(
                        record.source_group_name == "PGR Operations"
                        for record in records
                    )
                )
                self.assertTrue(
                    all(
                        record.received_at == "2025-06-30T12:30:00+00:00"
                        for record in records
                    )
                )

    def test_parser_ignores_non_pgr_or_messages_without_sites(self) -> None:
        self.assertEqual(self.parse_sample("Alarm report for CTG0755"), [])
        self.assertEqual(self.parse_sample("PGR team is on the way"), [])

    def test_parser_deduplicates_codes_and_database_deduplicates_message_sites(self) -> None:
        records = self.parse_sample("PGR CTG0755 CTG0080 CTG0755")
        self.assertEqual([record.site_code for record in records], ["CTG0755", "CTG0080"])
        inserted = database.ingest_tt_records(records)
        self.assertEqual([record.site_code for record in inserted], ["CTG0755", "CTG0080"])
        self.assertEqual(database.ingest_tt_records(records), [])
        with database.connect() as connection:
            rows = connection.execute(
                """
                SELECT site_code, source_sender_id, sender_name,
                       source_group_name, received_at
                FROM tt_records
                ORDER BY site_code
                """
            ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["source_sender_id"], "sender-jid")
        self.assertEqual(rows[0]["sender_name"], "MD SOHEL RANA")
        self.assertEqual(rows[0]["source_group_name"], "PGR Operations")
        self.assertEqual(rows[0]["received_at"], "2025-06-30T12:30:00+00:00")

    def test_tt_notification_contains_sites_and_source_metadata(self) -> None:
        records = self.parse_sample(TT_SAMPLE_ONE)
        notification = format_tt_notification(records)
        self.assertIn("CTG0755, CTG0080, CTG0329", notification)
        self.assertIn("PG Running", notification)
        self.assertIn("MD SOHEL RANA", notification)
        self.assertIn("PGR Operations", notification)

    def test_worker_parses_and_saves_without_live_telegram_send(self) -> None:
        payload = {
            "text": "PGR team at CTG0101 and CTG0102",
            "source_chat_id": "group-jid",
            "source_message_id": "worker-message",
            "source_sender_id": "sender-jid",
            "sender_name": "Worker Test",
            "source_group_name": "Operations",
            "received_at": "2025-06-30T12:30:00+00:00",
        }
        output = StringIO()
        with patch("sys.stdin", StringIO(json.dumps(payload))), redirect_stdout(output):
            exit_code = asyncio.run(tt_worker.main())

        self.assertEqual(exit_code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "saved_without_admin_recipient")
        self.assertEqual(result["site_codes"], ["CTG0101", "CTG0102"])
        self.assertEqual(len(database.get_active_tts()), 2)

    def test_legacy_message_unique_constraint_migrates_without_losing_tt(self) -> None:
        legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        with sqlite3.connect(legacy_path) as connection:
            connection.execute(
                """
                CREATE TABLE tt_records (
                    tt_id INTEGER PRIMARY KEY,
                    source_chat_id TEXT NOT NULL,
                    source_message_id TEXT NOT NULL,
                    site_code TEXT NOT NULL COLLATE NOCASE,
                    work_type TEXT NOT NULL,
                    scheduled_time TEXT,
                    received_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    assigned_employee_id TEXT,
                    eta_minutes INTEGER,
                    UNIQUE(source_chat_id, source_message_id)
                )
                """
            )
            connection.execute(
                """
                INSERT INTO tt_records (
                    source_chat_id, source_message_id, site_code, work_type,
                    received_at
                ) VALUES ('group-jid', 'legacy-message', 'CTG0001',
                          'PG Running', '2025-06-30T12:30:00+00:00')
                """
            )

        with patch.dict(os.environ, {"DATABASE_PATH": str(legacy_path)}):
            database.initialize_database()
            new_records = parse_tt_message(
                "PGR CTG0002",
                source_chat_id="group-jid",
                source_message_id="legacy-message",
                source_sender_id="sender-jid",
                sender_name="Sender",
                source_group_name="Group",
                received_at="2025-06-30T12:31:00+00:00",
            )
            self.assertEqual(database.ingest_tt_records(new_records), new_records)
            with database.connect() as connection:
                rows = connection.execute(
                    "SELECT site_code FROM tt_records ORDER BY site_code"
                ).fetchall()
            self.assertEqual([row["site_code"] for row in rows], ["CTG0001", "CTG0002"])

    def test_password_change_persists_with_private_file_permissions(self) -> None:
        env_path = Path(self.temp_dir.name) / ".env"
        settings = Settings(
            bot_token="test-token",
            admin_password="old-admin",
            employee_password="old-employee",
            master_admin_password="old-master",
            database_path="data/test.sqlite3",
        )
        with patch.object(config, "ENV_FILE", env_path):
            config.update_password(settings, "ADMIN_PASSWORD", "new-test-password")

        self.assertEqual(settings.admin_password, "new-test-password")
        self.assertEqual(env_path.stat().st_mode & 0o777, 0o600)
        self.assertIn("ADMIN_PASSWORD", env_path.read_text())


if __name__ == "__main__":
    unittest.main()
