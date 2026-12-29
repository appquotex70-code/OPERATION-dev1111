import os
import sqlite3
from pathlib import Path
from typing import Sequence

from dotenv import load_dotenv
from app.tt_parser import ParsedTT

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def connect() -> sqlite3.Connection:
    """SQLite ডাটাবেসে সংযোগ তৈরি করুন।"""
    configured_path = os.getenv("DATABASE_PATH", "").strip() or "data/operation.db"
    database_path = Path(configured_path)
    if not database_path.is_absolute():
        database_path = Path(__file__).resolve().parent.parent / database_path
    database_path.parent.mkdir(parents=True, exist_ok=True)
    if database_path.parent == Path(__file__).resolve().parent.parent / "data":
        database_path.parent.chmod(0o700)
    connection = sqlite3.connect(database_path)
    database_path.chmod(0o600)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    """সাইট ও চাবির জন্য প্রয়োজনীয় টেবিল তৈরি করুন।"""
    with connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sites (
                site_code TEXT PRIMARY KEY COLLATE NOCASE,
                site_name TEXT,
                address TEXT,
                latitude REAL,
                longitude REAL,
                office TEXT,
                source_sheet TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS site_keys (
                id INTEGER PRIMARY KEY,
                site_code TEXT NOT NULL COLLATE NOCASE,
                key_details TEXT NOT NULL,
                board_location TEXT,
                source_sheet TEXT NOT NULL,
                UNIQUE(site_code, key_details, source_sheet)
            );

            CREATE INDEX IF NOT EXISTS idx_site_keys_code
                ON site_keys(site_code);

            CREATE TABLE IF NOT EXISTS employees (
                employee_id TEXT PRIMARY KEY COLLATE NOCASE,
                full_name TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                is_on_duty INTEGER NOT NULL DEFAULT 0,
                latitude REAL,
                longitude REAL,
                battery_percent INTEGER,
                network_type TEXT,
                data_on INTEGER,
                gps_on INTEGER,
                site_code TEXT,
                work_type TEXT,
                updated_at TEXT,
                photo BLOB,
                home_address TEXT,
                designation TEXT,
                mobile TEXT
            );

            CREATE TABLE IF NOT EXISTS tasks (
                task_id INTEGER PRIMARY KEY,
                employee_id TEXT,
                task_type TEXT,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );

            CREATE INDEX IF NOT EXISTS idx_tasks_created_at
                ON tasks(created_at);

            CREATE TABLE IF NOT EXISTS settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS admin_notification_chats (
                telegram_user_id INTEGER PRIMARY KEY,
                chat_id INTEGER NOT NULL UNIQUE,
                registered_at TEXT NOT NULL DEFAULT (
                    strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                )
            );

            CREATE TABLE IF NOT EXISTS tt_records (
                tt_id INTEGER PRIMARY KEY,
                source_chat_id TEXT NOT NULL,
                source_message_id TEXT NOT NULL,
                source_sender_id TEXT NOT NULL DEFAULT '',
                sender_name TEXT NOT NULL DEFAULT '',
                source_group_name TEXT NOT NULL DEFAULT '',
                site_code TEXT NOT NULL COLLATE NOCASE,
                work_type TEXT NOT NULL,
                scheduled_time TEXT,
                received_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                assigned_employee_id TEXT,
                eta_minutes INTEGER,
                UNIQUE(source_chat_id, source_message_id, site_code)
            );

            CREATE INDEX IF NOT EXISTS idx_tt_status_received
                ON tt_records(status, received_at);
            """
        )
        employee_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(employees)")
        }
        for column, column_type in (
            ("photo", "BLOB"),
            ("home_address", "TEXT"),
            ("designation", "TEXT"),
            ("mobile", "TEXT"),
        ):
            if column not in employee_columns:
                connection.execute(f"ALTER TABLE employees ADD COLUMN {column} {column_type}")

        legacy_message_index = False
        for index in connection.execute("PRAGMA index_list(tt_records)"):
            if not index["unique"]:
                continue
            indexed_columns = [
                row["name"]
                for row in connection.execute(
                    f"PRAGMA index_info({index['name']})"
                )
            ]
            if indexed_columns == ["source_chat_id", "source_message_id"]:
                legacy_message_index = True
                break

        if legacy_message_index:
            connection.execute("DROP TABLE IF EXISTS tt_records_v2")
            connection.execute(
                """
                CREATE TABLE tt_records_v2 (
                    tt_id INTEGER PRIMARY KEY,
                    source_chat_id TEXT NOT NULL,
                    source_message_id TEXT NOT NULL,
                    source_sender_id TEXT NOT NULL DEFAULT '',
                    sender_name TEXT NOT NULL DEFAULT '',
                    source_group_name TEXT NOT NULL DEFAULT '',
                    site_code TEXT NOT NULL COLLATE NOCASE,
                    work_type TEXT NOT NULL,
                    scheduled_time TEXT,
                    received_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    assigned_employee_id TEXT,
                    eta_minutes INTEGER,
                    UNIQUE(source_chat_id, source_message_id, site_code)
                )
                """
            )
            connection.execute(
                """
                INSERT INTO tt_records_v2 (
                    tt_id, source_chat_id, source_message_id, source_sender_id,
                    sender_name, source_group_name, site_code, work_type,
                    scheduled_time, received_at, status, assigned_employee_id,
                    eta_minutes
                )
                SELECT tt_id, source_chat_id, source_message_id, '', '', '',
                       site_code, work_type, scheduled_time, received_at, status,
                       assigned_employee_id, eta_minutes
                FROM tt_records
                """
            )
            connection.execute("DROP TABLE tt_records")
            connection.execute("ALTER TABLE tt_records_v2 RENAME TO tt_records")
        else:
            tt_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(tt_records)")
            }
            for column in ("source_sender_id", "sender_name", "source_group_name"):
                if column not in tt_columns:
                    connection.execute(
                        f"ALTER TABLE tt_records ADD COLUMN {column} "
                        "TEXT NOT NULL DEFAULT ''"
                    )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tt_status_received "
            "ON tt_records(status, received_at)"
        )


def get_site(site_code: str) -> sqlite3.Row | None:
    with connect() as connection:
        return connection.execute(
            "SELECT * FROM sites WHERE site_code = ? COLLATE NOCASE",
            (site_code.strip(),),
        ).fetchone()


def get_site_keys(site_code: str) -> list[sqlite3.Row]:
    with connect() as connection:
        return connection.execute(
            """
            SELECT key_details, board_location, source_sheet
            FROM site_keys
            WHERE site_code = ? COLLATE NOCASE
            ORDER BY source_sheet, key_details
            """,
            (site_code.strip(),),
        ).fetchall()


def dashboard_counts() -> tuple[int, int, int]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM employees WHERE active = 1),
                (SELECT COUNT(*) FROM employees WHERE active = 1 AND is_on_duty = 1),
                (SELECT COUNT(*) FROM tt_records
                 WHERE date(received_at, 'localtime') = date('now', 'localtime'))
            """
        ).fetchone()
    return int(row[0]), int(row[1]), int(row[2])


def dashboard_status_counts() -> tuple[int, int, int]:
    """অন-ডিউটি, চালু TT এবং GPS/data-সমস্যার সংক্ষিপ্ত count দিন।"""
    with connect() as connection:
        row = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM employees
                 WHERE active = 1 AND is_on_duty = 1),
                (SELECT COUNT(*) FROM tt_records
                 WHERE status IN ('open', 'assigned', 'in_progress')),
                (SELECT COUNT(*) FROM employees
                 WHERE active = 1 AND is_on_duty = 1
                   AND (
                       COALESCE(gps_on, 0) = 0
                       OR COALESCE(data_on, 0) = 0
                       OR updated_at IS NULL
                       OR datetime(updated_at) < datetime('now', '-30 minutes')
                   ))
            """
        ).fetchone()
    return int(row[0]), int(row[1]), int(row[2])


def register_admin_notification_chat(telegram_user_id: int, chat_id: int) -> None:
    """সফল Admin private login-এর chat-এ TT notification পাঠানোর অনুমতি রাখুন।"""
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO admin_notification_chats (telegram_user_id, chat_id)
            VALUES (?, ?)
            ON CONFLICT(telegram_user_id) DO UPDATE SET
                chat_id = excluded.chat_id,
                registered_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            """,
            (telegram_user_id, chat_id),
        )


def get_admin_notification_chats() -> list[int]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT chat_id FROM admin_notification_chats ORDER BY telegram_user_id"
        ).fetchall()
    return [row["chat_id"] for row in rows]


def add_employee(employee_id: str, full_name: str) -> None:
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO employees (employee_id, full_name)
            VALUES (?, ?)
            """,
            (employee_id.strip(), full_name.strip()),
        )


def update_employee_profile(
    employee_id: str,
    home_address: str,
    designation: str,
    mobile: str,
) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            """
            UPDATE employees
            SET home_address = ?, designation = ?, mobile = ?
            WHERE employee_id = ? COLLATE NOCASE AND active = 1
            """,
            (
                home_address.strip(),
                designation.strip(),
                mobile.strip(),
                employee_id.strip(),
            ),
        )
    return cursor.rowcount > 0


def set_employee_photo(employee_id: str, photo: bytes) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            """
            UPDATE employees SET photo = ?
            WHERE employee_id = ? COLLATE NOCASE AND active = 1
            """,
            (photo, employee_id.strip()),
        )
    return cursor.rowcount > 0


def remove_employee(employee_id: str) -> bool:
    with connect() as connection:
        cursor = connection.execute(
            """
            UPDATE employees
            SET active = 0, is_on_duty = 0
            WHERE employee_id = ? COLLATE NOCASE AND active = 1
            """,
            (employee_id.strip(),),
        )
        if cursor.rowcount > 0:
            connection.execute(
                """
                UPDATE tt_records
                SET status = 'open', assigned_employee_id = NULL, eta_minutes = NULL
                WHERE assigned_employee_id = ? COLLATE NOCASE
                  AND status IN ('assigned', 'in_progress')
                """,
                (employee_id.strip(),),
            )
    return cursor.rowcount > 0


def get_live_employees() -> list[sqlite3.Row]:
    with connect() as connection:
        return connection.execute(
            """
            SELECT employee_id, full_name, is_on_duty, latitude, longitude,
                   battery_percent, network_type, data_on, gps_on, site_code,
                   work_type, updated_at,
                   COALESCE(
                       (SELECT tt.site_code FROM tt_records tt
                        WHERE tt.assigned_employee_id = employees.employee_id
                          AND tt.status IN ('assigned', 'in_progress')
                        ORDER BY tt.received_at DESC LIMIT 1),
                       site_code
                   ) AS destination_site_code,
                   (SELECT tt.eta_minutes FROM tt_records tt
                    WHERE tt.assigned_employee_id = employees.employee_id
                      AND tt.status IN ('assigned', 'in_progress')
                    ORDER BY tt.received_at DESC LIMIT 1) AS eta_minutes
            FROM employees
            WHERE active = 1
            ORDER BY full_name COLLATE NOCASE
            """
        ).fetchall()


def get_employee(employee_id: str) -> sqlite3.Row | None:
    with connect() as connection:
        return connection.execute(
            """
            SELECT employee_id, full_name, is_on_duty, latitude, longitude,
                   battery_percent, network_type, data_on, gps_on, site_code,
                   work_type, updated_at, photo, home_address, designation, mobile,
                   COALESCE(
                       (SELECT tt.site_code FROM tt_records tt
                        WHERE tt.assigned_employee_id = employees.employee_id
                          AND tt.status IN ('assigned', 'in_progress')
                        ORDER BY tt.received_at DESC LIMIT 1),
                       site_code
                   ) AS destination_site_code,
                   (SELECT tt.eta_minutes FROM tt_records tt
                    WHERE tt.assigned_employee_id = employees.employee_id
                      AND tt.status IN ('assigned', 'in_progress')
                    ORDER BY tt.received_at DESC LIMIT 1) AS eta_minutes
            FROM employees
            WHERE employee_id = ? COLLATE NOCASE AND active = 1
            """,
            (employee_id.strip(),),
        ).fetchone()


def get_today_tasks() -> list[sqlite3.Row]:
    with connect() as connection:
        return connection.execute(
            """
            SELECT tasks.employee_id, tasks.task_type, tasks.description, tasks.status,
                   tasks.created_at, employees.full_name
            FROM tasks
            LEFT JOIN employees ON employees.employee_id = tasks.employee_id
            WHERE date(tasks.created_at, 'localtime') = date('now', 'localtime')
            ORDER BY tasks.created_at DESC
            LIMIT 50
            """
        ).fetchall()


def ingest_tt_records(records: Sequence[ParsedTT]) -> list[ParsedTT]:
    """একটি WhatsApp message-এর সব site TT একসাথে সংরক্ষণ ও dedupe করুন।"""
    inserted: list[ParsedTT] = []
    with connect() as connection:
        for record in records:
            cursor = connection.execute(
                """
                INSERT INTO tt_records (
                    source_chat_id, source_message_id, source_sender_id,
                    sender_name, source_group_name, site_code, work_type,
                    received_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_chat_id, source_message_id, site_code) DO NOTHING
                """,
                (
                    record.source_chat_id,
                    record.source_message_id,
                    record.source_sender_id,
                    record.sender_name,
                    record.source_group_name,
                    record.site_code,
                    record.work_type,
                    record.received_at,
                ),
            )
            if cursor.rowcount == 1:
                inserted.append(record)
    return inserted


def get_active_tts() -> list[sqlite3.Row]:
    with connect() as connection:
        return connection.execute(
            """
            SELECT tt.tt_id, tt.site_code, tt.work_type, tt.scheduled_time,
                   tt.received_at, tt.status, tt.assigned_employee_id,
                   tt.eta_minutes, tt.sender_name, tt.source_group_name,
                   tt.source_sender_id, employees.full_name
            FROM tt_records tt
            LEFT JOIN employees
                ON employees.employee_id = tt.assigned_employee_id
            WHERE tt.status IN ('open', 'assigned', 'in_progress')
            ORDER BY tt.received_at DESC
            LIMIT 100
            """
        ).fetchall()


def assign_tt(tt_id: int, employee_id: str, eta_minutes: int) -> bool:
    with connect() as connection:
        employee = connection.execute(
            "SELECT 1 FROM employees WHERE employee_id = ? COLLATE NOCASE AND active = 1",
            (employee_id.strip(),),
        ).fetchone()
        if employee is None:
            return False
        cursor = connection.execute(
            """
            UPDATE tt_records
            SET assigned_employee_id = ?, eta_minutes = ?, status = 'assigned'
            WHERE tt_id = ? AND status IN ('open', 'assigned', 'in_progress')
            """,
            (employee_id.strip(), eta_minutes, tt_id),
        )
    return cursor.rowcount > 0


def set_office_location(latitude: float, longitude: float) -> None:
    with connect() as connection:
        connection.executemany(
            """
            INSERT INTO settings (setting_key, setting_value)
            VALUES (?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
            """,
            (
                ("office_latitude", str(latitude)),
                ("office_longitude", str(longitude)),
            ),
        )


def get_office_location() -> tuple[float, float] | None:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT setting_key, setting_value
            FROM settings
            WHERE setting_key IN ('office_latitude', 'office_longitude')
            """
        ).fetchall()
    values = {row["setting_key"]: row["setting_value"] for row in rows}
    if "office_latitude" not in values or "office_longitude" not in values:
        return None
    return float(values["office_latitude"]), float(values["office_longitude"])
