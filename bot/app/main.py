import asyncio
import logging
import math
import re
import secrets
import sqlite3
import tempfile
import unicodedata
from io import BytesIO
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.methods import DeleteMessage, EditMessageText, SendMessage
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel

from app.config import Settings, load_settings, update_password
from app.database import (
    add_employee,
    assign_tt,
    dashboard_status_counts,
    get_active_tts,
    get_employee,
    get_live_employees,
    get_office_location,
    get_site,
    get_site_keys,
    get_today_tasks,
    initialize_database,
    remove_employee,
    register_admin_notification_chat,
    set_office_location,
    set_employee_photo,
    update_employee_profile,
)
from app.import_excel import import_keys, import_sites
from app.keyboards import (
    admin_keyboard,
    employee_list_keyboard,
    employee_management_keyboard,
    excel_type_keyboard,
    home_keyboard,
    master_admin_keyboard,
    normal_admin_keyboard,
    password_target_keyboard,
    tt_list_keyboard,
)


class LoginFlow(StatesGroup):
    waiting_for_role_password = State()
    waiting_for_master_password = State()


class SiteLookup(StatesGroup):
    waiting_for_site_code = State()


class MasterFlow(StatesGroup):
    waiting_for_password_target = State()
    waiting_for_new_password = State()
    waiting_for_excel_type = State()
    waiting_for_excel_file = State()
    waiting_for_office_location = State()


class EmployeeManagementFlow(StatesGroup):
    waiting_for_new_employee = State()
    waiting_for_employee_to_remove = State()
    waiting_for_profile_employee_id = State()
    waiting_for_profile_details = State()
    waiting_for_employee_photo = State()


class TTAssignmentFlow(StatesGroup):
    waiting_for_employee_id = State()
    waiting_for_eta = State()


def has_role(user_id: int, role: str, authenticated_roles: dict[int, set[str]]) -> bool:
    return role in authenticated_roles.get(user_id, set())


def employee_dot(employee: sqlite3.Row) -> str:
    if not employee["is_on_duty"]:
        return "⚫"
    updated_at = employee["updated_at"]
    if not updated_at:
        return "🔴"
    try:
        timestamp = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
    except ValueError:
        return "🔴"
    if (datetime.now(timezone.utc) - timestamp).total_seconds() > 1800:
        return "🔴"
    if employee["gps_on"] == 0 or employee["data_on"] == 0:
        return "🔴"
    return "🟢"


def haversine_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """দুই coordinates-এর সরলরেখার দূরত্ব কিলোমিটারে হিসাব করুন।"""
    lat_a, lat_b = math.radians(latitude_a), math.radians(latitude_b)
    delta_lat = lat_b - lat_a
    delta_lon = math.radians(longitude_b - longitude_a)
    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    )
    return 6371.0 * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def decorate_bot_text(text: str) -> str:
    first_character = text.lstrip()[:1]
    if first_character and unicodedata.category(first_character).startswith("S"):
        return text
    return f"ℹ️ {text}"


class ScreenReplacementMiddleware(BaseRequestMiddleware):
    """প্রতি chat-এ text screen আগের bot message edit করে দেখান।"""

    def __init__(self) -> None:
        self._screens: dict[tuple[int, int | None], tuple[Message, str | None, str]] = {}

    @staticmethod
    def _markup_details(markup: BaseModel | None) -> tuple[str | None, str]:
        if markup is None:
            return None, "none"
        signature = markup.model_dump_json(exclude_defaults=True)
        if isinstance(markup, InlineKeyboardMarkup):
            return signature, "inline"
        if isinstance(markup, ReplyKeyboardMarkup):
            return signature, "reply"
        if isinstance(markup, ReplyKeyboardRemove):
            return signature, "remove"
        return signature, "other"

    async def __call__(self, make_request, bot, method):
        if (
            not isinstance(method, SendMessage)
            or not isinstance(method.chat_id, int)
            or method.chat_id <= 0
        ):
            return await make_request(bot, method)

        chat_id = method.chat_id
        screen_key = (chat_id, method.message_thread_id)
        decorated_method = method.model_copy(
            update={"text": decorate_bot_text(method.text)}
        )
        new_signature, new_kind = self._markup_details(method.reply_markup)
        previous = self._screens.get(screen_key)
        if previous is not None:
            previous_message, previous_signature, previous_kind = previous
            keyboard_changed = (
                new_kind == "reply" and new_signature != previous_signature
            )
            must_send_new_message = new_kind in {"remove", "other"} or keyboard_changed
            if not must_send_new_message:
                edit_markup = method.reply_markup
                if new_kind != "inline":
                    edit_markup = (
                        InlineKeyboardMarkup(inline_keyboard=[])
                        if previous_kind == "inline"
                        else None
                    )
                try:
                    result = await make_request(
                        bot,
                        EditMessageText(
                            chat_id=chat_id,
                            message_id=previous_message.message_id,
                            text=decorated_method.text,
                            parse_mode=method.parse_mode,
                            entities=method.entities,
                            link_preview_options=method.link_preview_options,
                            reply_markup=edit_markup,
                        ),
                    )
                except TelegramBadRequest as error:
                    if "message is not modified" in str(error).lower():
                        return previous_message
                    try:
                        await make_request(
                            bot,
                            DeleteMessage(
                                chat_id=chat_id,
                                message_id=previous_message.message_id,
                            ),
                        )
                    except TelegramBadRequest:
                        logging.info("আগের Telegram screen মুছতে না পারলেও নতুনটি দেখানো হবে।")
                else:
                    if isinstance(result, Message):
                        self._screens[screen_key] = (
                            result,
                            new_signature or previous_signature,
                            new_kind if new_kind != "none" else previous_kind,
                        )
                    return result
            else:
                try:
                    await make_request(
                        bot,
                        DeleteMessage(
                            chat_id=chat_id,
                            message_id=previous_message.message_id,
                        ),
                    )
                except TelegramBadRequest:
                    logging.info("আগের Telegram screen মুছতে না পারলেও নতুনটি দেখানো হবে।")

        result = await make_request(bot, decorated_method)
        if isinstance(result, Message):
            self._screens[screen_key] = (result, new_signature, new_kind)
        return result


async def main() -> None:
    settings = load_settings()
    initialize_database()
    logging.info("OPERATION Telegram bot database ready; starting polling.")
    bot = Bot(token=settings.bot_token)
    bot.session.middleware(ScreenReplacementMiddleware())
    dispatcher = Dispatcher()
    authenticated_roles: dict[int, set[str]] = {}

    @dispatcher.message(CommandStart())
    async def start(message: Message, state: FSMContext) -> None:
        await state.clear()
        on_duty, open_tts, problem_employees = dashboard_status_counts()
        await message.answer(
            "🟢 OPERATION · SYSTEM STATUS\n"
            f"🟢 অন ডিউটি: {on_duty}\n"
            f"📋 চালু TT: {open_tts}\n"
            f"🔴 সমস্যা আছে: {problem_employees}\n\n"
            "প্রবেশের ধরন নির্বাচন করুন:",
            reply_markup=home_keyboard(),
        )

    @dispatcher.message(F.text == "🏠 Home")
    async def go_home(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("OPERATION — Home", reply_markup=home_keyboard())

    @dispatcher.message(F.text == "⬅️ Back")
    async def go_back(message: Message, state: FSMContext) -> None:
        await state.clear()
        if has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin menu", reply_markup=master_admin_keyboard())
        elif has_role(message.from_user.id, "admin", authenticated_roles):
            await message.answer("Admin menu", reply_markup=admin_keyboard())
        else:
            await message.answer("OPERATION — Home", reply_markup=home_keyboard())

    @dispatcher.message(F.text.in_({"👑 Admin", "👷 Employee"}))
    async def request_role_password(message: Message, state: FSMContext) -> None:
        role = "admin" if message.text == "👑 Admin" else "employee"
        await state.update_data(role=role)
        await state.set_state(LoginFlow.waiting_for_role_password)
        await message.answer("পাসওয়ার্ড লিখুন:")

    @dispatcher.message(LoginFlow.waiting_for_role_password)
    async def verify_role_password(message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        role = data.get("role")
        expected = (
            settings.admin_password
            if role == "admin"
            else settings.employee_password
            if role == "employee"
            else ""
        )
        supplied = message.text or ""

        if not secrets.compare_digest(supplied, expected):
            await message.answer(
                "পাসওয়ার্ডটি মেলেনি। অনুগ্রহ করে আরেকবার চেষ্টা করুন:",
                reply_markup=home_keyboard(),
            )
            return

        await state.clear()
        if role == "admin":
            authenticated_roles.setdefault(message.from_user.id, set()).add("admin")
            if message.chat.type == "private":
                register_admin_notification_chat(
                    message.from_user.id,
                    message.chat.id,
                )
            await message.answer("Admin প্রবেশ সফল।", reply_markup=admin_keyboard())
        else:
            authenticated_roles.setdefault(message.from_user.id, set()).add("employee")
            await message.answer(
                "Employee প্রবেশ সফল। Employee স্ক্রিন সার্ভার সংযোগের পর চালু হবে।",
                reply_markup=home_keyboard(),
            )

    @dispatcher.message(F.text == "🔐 Master Admin")
    async def request_master_password(message: Message, state: FSMContext) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await state.set_state(LoginFlow.waiting_for_master_password)
        await message.answer("Master Admin পাসওয়ার্ড লিখুন:")

    @dispatcher.message(LoginFlow.waiting_for_master_password)
    async def verify_master_password(message: Message, state: FSMContext) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await state.clear()
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        supplied = message.text or ""
        if not secrets.compare_digest(supplied, settings.master_admin_password):
            await message.answer(
                "Master Admin পাসওয়ার্ডটি মেলেনি। আবার চেষ্টা করুন:",
                reply_markup=admin_keyboard(),
            )
            return

        await state.clear()
        authenticated_roles.setdefault(message.from_user.id, set()).add("master_admin")
        await message.answer(
            "Master Admin",
            reply_markup=master_admin_keyboard(),
        )

    @dispatcher.message(F.text == "🛠 Normal Admin")
    async def show_normal_admin(message: Message) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await message.answer("Normal Admin", reply_markup=normal_admin_keyboard())

    @dispatcher.message(F.text == "📍 সাইট")
    async def request_site_code(message: Message, state: FSMContext) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await state.set_state(SiteLookup.waiting_for_site_code)
        await state.update_data(lookup_type="site")
        await message.answer("সাইট কোড লিখুন, যেমন CTG0715:")

    @dispatcher.message(SiteLookup.waiting_for_site_code)
    async def show_site_details(message: Message, state: FSMContext) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await state.clear()
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return

        flow_data = await state.get_data()
        site_code = (message.text or "").strip()
        if not site_code or len(site_code) > 40:
            await message.answer(
                "সাইট কোডটি ঠিক মনে হচ্ছে না। অনুগ্রহ করে আবার লিখুন, যেমন CTG0715:",
                reply_markup=normal_admin_keyboard(),
            )
            return

        await message.answer("⏳ সাইটের তথ্য খোঁজা হচ্ছে...")
        if flow_data.get("lookup_type") == "keys":
            keys = get_site_keys(site_code)
            if not keys:
                await message.answer(
                    f"'{site_code}' কোডের চাবির তথ্য পাওয়া যায়নি। কোডটি যাচাই করে আবার দিন:",
                    reply_markup=normal_admin_keyboard(),
                )
                return

            await state.clear()
            key_lines = [
                f"🗝 সাইট কোড: {site_code}",
                *[
                    f"\n• {item['key_details']}"
                    + (
                        f"\n  অবস্থান/এলাকা: {item['board_location']}"
                        if item["board_location"]
                        else ""
                    )
                    + f"\n  উৎস: {item['source_sheet']}"
                    for item in keys
                ],
            ]
            await message.answer(
                "\n".join(key_lines),
                reply_markup=normal_admin_keyboard(),
            )
            return

        site = get_site(site_code)
        if site is None:
            await message.answer(
                f"'{site_code}' সাইট কোডটি পাওয়া যায়নি। কোডটি যাচাই করে আবার দিন:",
                reply_markup=normal_admin_keyboard(),
            )
            return

        await state.clear()
        map_link = (
            f"https://www.google.com/maps/search/?api=1&query="
            f"{site['latitude']},{site['longitude']}"
        )
        office_location = get_office_location()
        office_distance = (
            f"\nঅফিস থেকে দূরত্ব: "
            f"{haversine_km(*office_location, site['latitude'], site['longitude']):.1f} km"
            if office_location
            else ""
        )
        await message.answer(
            f"📍 সাইট: {site['site_code']}\n"
            f"নাম/ID: {site['site_name'] or 'তথ্য নেই'}\n"
            f"ঠিকানা: {site['address'] or 'তথ্য নেই'}\n"
            f"Lat/Long: {site['latitude']}, {site['longitude']}\n"
            f"অফিস: {site['office'] or 'তথ্য নেই'}\n"
            f"ম্যাপ: {map_link}"
            f"{office_distance}",
            reply_markup=normal_admin_keyboard(),
        )

    @dispatcher.message(F.text == "🗝 চাবি")
    async def request_key_site_code(message: Message, state: FSMContext) -> None:
        if "admin" not in authenticated_roles.get(message.from_user.id, set()):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await state.set_state(SiteLookup.waiting_for_site_code)
        await state.update_data(lookup_type="keys")
        await message.answer("যে সাইটের চাবি দেখতে চান, সেই সাইট কোড লিখুন:")

    @dispatcher.message(F.text == "👷 Employee Live")
    async def show_employee_live(message: Message) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await message.answer("⏳ Employee status লোড হচ্ছে...")
        employees = get_live_employees()
        if not employees:
            await message.answer(
                "Employee তালিকা খালি। Master Admin থেকে Employee যোগ করুন।",
                reply_markup=normal_admin_keyboard(),
            )
            return

        buttons = [
            (
                employee["employee_id"],
                employee["full_name"],
                employee_dot(employee),
            )
            for employee in employees[:100]
        ]
        await message.answer(
            f"👷 Employee Live ({len(employees)} জন)\n"
            "নামের বাটনে চাপলে বিস্তারিত দেখা যাবে:",
            reply_markup=employee_list_keyboard(buttons),
        )

    @dispatcher.message(F.text == "🧭 Movement")
    async def show_employee_movement(message: Message) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await message.answer("⏳ Movement data লোড হচ্ছে...")
        employees = get_live_employees()
        if not employees:
            await message.answer("Employee তালিকা খালি।", reply_markup=normal_admin_keyboard())
            return

        visible_employees = employees[:30]
        movement_lines = [
            "🧭 Employee Movement:",
            "নামের বাটনে চাপলে Employee profile দেখা যাবে।",
        ]
        for employee in visible_employees:
            destination = employee["destination_site_code"] or "গন্তব্য নেই"
            origin = (
                f"{employee['latitude']}, {employee['longitude']}"
                if employee["latitude"] is not None
                and employee["longitude"] is not None
                else "লোকেশন পাওয়া যায়নি"
            )
            eta = (
                f"{employee['eta_minutes']} মিনিট"
                if employee["eta_minutes"] is not None
                else "ETA নেই"
            )
            movement_lines.append(
                f"\n{employee_dot(employee)} {employee['full_name']} "
                f"({employee['employee_id']})\n  {origin} → {destination} · {eta}"
            )

        buttons = [
            (
                employee["employee_id"],
                f"{employee['full_name']} → "
                f"{employee['destination_site_code'] or 'গন্তব্য নেই'}",
                employee_dot(employee),
            )
            for employee in employees[:100]
        ]
        await message.answer(
            "\n".join(movement_lines),
            reply_markup=employee_list_keyboard(buttons),
        )

    @dispatcher.callback_query(F.data.startswith("employee:"))
    async def show_employee_details(query: CallbackQuery) -> None:
        if not has_role(query.from_user.id, "admin", authenticated_roles):
            await query.answer("Admin প্রবেশ প্রয়োজন।", show_alert=True)
            return
        employee_id = query.data.partition(":")[2]
        await query.answer("⏳ Employee details লোড হচ্ছে...")
        employee = get_employee(employee_id)
        if employee is None:
            await query.bot.send_message(
                chat_id=query.from_user.id,
                text="Employee পাওয়া যায়নি। তালিকা refresh করে আবার চেষ্টা করুন।",
                reply_markup=normal_admin_keyboard(),
            )
            return

        dot = employee_dot(employee)
        if dot == "⚫":
            status = "অফ ডিউটি"
        elif dot == "🔴":
            status = "GPS/ডাটা অফ অথবা ৩০ মিনিটের বেশি পুরোনো update"
        else:
            status = "অন ডিউটি"

        details = [
            f"{dot} {employee['full_name']} ({employee['employee_id']})",
            f"স্ট্যাটাস: {status}",
        ]
        if employee["latitude"] is not None and employee["longitude"] is not None:
            details.extend(
                [
                    f"লোকেশন: {employee['latitude']}, {employee['longitude']}",
                    "ম্যাপ: https://www.google.com/maps/search/?api=1&query="
                    f"{employee['latitude']},{employee['longitude']}",
                ]
            )
        if employee["destination_site_code"]:
            details.append(f"গন্তব্য সাইট: {employee['destination_site_code']}")
        if employee["eta_minutes"] is not None:
            details.append(f"ETA: {employee['eta_minutes']} মিনিট")
        if employee["work_type"]:
            details.append(f"কাজ: {employee['work_type']}")
        if employee["home_address"]:
            details.append(f"বাসার ঠিকানা: {employee['home_address']}")
        if employee["designation"]:
            details.append(f"পদবি: {employee['designation']}")
        if employee["mobile"]:
            details.append(f"মোবাইল: {employee['mobile']}")
        if employee["battery_percent"] is not None:
            details.append(f"ব্যাটারি: {employee['battery_percent']}%")
        if employee["network_type"]:
            details.append(f"নেটওয়ার্ক: {employee['network_type']}")
        details.append(
            f"Data: {'ON' if employee['data_on'] else 'OFF/অজানা'} | "
            f"GPS: {'ON' if employee['gps_on'] else 'OFF/অজানা'}"
        )

        if employee["updated_at"]:
            try:
                updated_at = datetime.fromisoformat(
                    employee["updated_at"].replace("Z", "+00:00")
                )
                if updated_at.tzinfo is None:
                    updated_at = updated_at.replace(tzinfo=timezone.utc)
                seconds_ago = max(
                    0,
                    int((datetime.now(timezone.utc) - updated_at).total_seconds()),
                )
                details.append(f"শেষ update: {seconds_ago} সেকেন্ড আগে")
            except ValueError:
                details.append("শেষ update-এর সময় সঠিক নয়")
        else:
            details.append("এখনও কোনো live location update পাওয়া যায়নি")

        if employee["photo"]:
            await query.bot.send_photo(
                chat_id=query.from_user.id,
                photo=BufferedInputFile(
                    employee["photo"],
                    filename=f"{employee['employee_id']}-photo.jpg",
                ),
                caption=f"{employee['full_name']} ({employee['employee_id']})",
            )
        await query.bot.send_message(
            chat_id=query.from_user.id,
            text="\n".join(details),
            reply_markup=normal_admin_keyboard(),
        )

    @dispatcher.message(F.text == "📋 কাজের তথ্য")
    async def show_today_tasks(message: Message) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await message.answer("⏳ আজকের কাজের তথ্য লোড হচ্ছে...")
        tasks = get_today_tasks()
        if not tasks:
            await message.answer("আজকের TT/কাজের তথ্য নেই।", reply_markup=normal_admin_keyboard())
            return

        lines = ["📋 আজকের TT/কাজের তথ্য:"]
        for task in tasks:
            lines.append(
                f"\n• {task['task_type'] or 'TT'} — "
                f"{task['full_name'] or task['employee_id'] or 'Employee নেই'}"
                f"\n  {task['description'] or 'বিবরণ নেই'}"
                f"\n  অবস্থা: {task['status']}"
            )
        await message.answer("\n".join(lines), reply_markup=normal_admin_keyboard())

    @dispatcher.message(F.text == "📋 TT")
    async def show_active_tts(message: Message) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await message.answer("আগে Admin হিসেবে প্রবেশ করুন।", reply_markup=home_keyboard())
            return
        await message.answer("⏳ চালু TT লোড হচ্ছে...")
        tickets = get_active_tts()
        if not tickets:
            await message.answer(
                "এখন কোনো চালু TT নেই। WhatsApp listener চালু আছে এবং "
                "WHATSAPP_GROUP_ID সঠিক কি না যাচাই করুন।",
                reply_markup=normal_admin_keyboard(),
            )
            return

        buttons = [
            (
                ticket["tt_id"],
                ticket["site_code"],
                ticket["work_type"],
                ticket["full_name"],
                ticket["eta_minutes"],
            )
            for ticket in tickets
        ]
        lines = [
            "📋 চালু TT:",
            "কর্মী assign/ETA দিতে TT বাটনে চাপুন।",
        ]
        for ticket in tickets[:30]:
            assignee = ticket["full_name"] or "কর্মী assign হয়নি"
            eta = (
                f"{ticket['eta_minutes']} মিনিট"
                if ticket["eta_minutes"] is not None
                else "ETA নেই"
            )
            lines.append(
                f"\n• {ticket['site_code']} — {ticket['work_type']}\n"
                f"  যাচ্ছে: {assignee} · {eta}"
                + (
                    f"\n  সময়: {ticket['scheduled_time']}"
                    if ticket["scheduled_time"]
                    else f"\n  পাওয়া: {ticket['received_at']}"
                )
                + (
                    f"\n  প্রেরক: {ticket['sender_name']}"
                    if ticket["sender_name"]
                    else ""
                )
            )
        await message.answer(
            "\n".join(lines),
            reply_markup=tt_list_keyboard(buttons),
        )

    @dispatcher.callback_query(F.data.startswith("tt:"))
    async def request_tt_assignment(
        query: CallbackQuery,
        state: FSMContext,
    ) -> None:
        if not has_role(query.from_user.id, "admin", authenticated_roles):
            await query.answer("Admin প্রবেশ প্রয়োজন।", show_alert=True)
            return
        try:
            tt_id = int(query.data.partition(":")[2])
        except ValueError:
            await query.answer("TT ID সঠিক নয়।", show_alert=True)
            return
        ticket = next(
            (item for item in get_active_tts() if item["tt_id"] == tt_id),
            None,
        )
        if ticket is None:
            await query.answer("চালু TT পাওয়া যায়নি।", show_alert=True)
            return
        await query.answer()
        await state.update_data(tt_id=tt_id)
        await state.set_state(TTAssignmentFlow.waiting_for_employee_id)
        await query.bot.send_message(
            chat_id=query.from_user.id,
            text=f"{ticket['site_code']} TT-র জন্য Employee ID দিন:",
        )

    @dispatcher.message(TTAssignmentFlow.waiting_for_employee_id)
    async def receive_tt_employee(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await state.clear()
            await message.answer("Admin প্রবেশ প্রয়োজন।")
            return
        employee_id = (message.text or "").strip()
        employee = get_employee(employee_id)
        if employee is None:
            await message.answer("সক্রিয় Employee ID পাওয়া যায়নি। আবার ID লিখুন:")
            return
        await state.update_data(employee_id=employee_id)
        await state.set_state(TTAssignmentFlow.waiting_for_eta)
        await message.answer("ETA মিনিটে লিখুন (০ থেকে ৬০০):")

    @dispatcher.message(TTAssignmentFlow.waiting_for_eta)
    async def receive_tt_eta(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "admin", authenticated_roles):
            await state.clear()
            await message.answer("Admin প্রবেশ প্রয়োজন।")
            return
        eta_text = (message.text or "").strip()
        if not eta_text.isdecimal():
            await message.answer("ETA পূর্ণ মিনিটে লিখুন, যেমন 25:")
            return
        eta_minutes = int(eta_text)
        if not 0 <= eta_minutes <= 600:
            await message.answer("ETA ০ থেকে ৬০০ মিনিটের মধ্যে দিন:")
            return
        flow_data = await state.get_data()
        assigned = assign_tt(
            flow_data["tt_id"],
            flow_data["employee_id"],
            eta_minutes,
        )
        await state.clear()
        await message.answer(
            "TT-তে Employee ও ETA assign হয়েছে।"
            if assigned
            else "TT আর চালু নেই; তালিকা refresh করুন।",
            reply_markup=normal_admin_keyboard(),
        )

    @dispatcher.message(F.text == "🔑 পাসওয়ার্ড পরিবর্তন")
    async def request_password_target(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await state.set_state(MasterFlow.waiting_for_password_target)
        await message.answer(
            "কোন পাসওয়ার্ড পরিবর্তন করবেন?",
            reply_markup=password_target_keyboard(),
        )

    @dispatcher.message(MasterFlow.waiting_for_password_target)
    async def choose_password_target(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        targets = {
            "🔑 Admin password": "ADMIN_PASSWORD",
            "👷 Employee password": "EMPLOYEE_PASSWORD",
            "🔐 Master Admin password": "MASTER_ADMIN_PASSWORD",
        }
        env_name = targets.get(message.text or "")
        if env_name is None:
            await message.answer(
                "তালিকা থেকে একটি পাসওয়ার্ড নির্বাচন করুন।",
                reply_markup=password_target_keyboard(),
            )
            return
        await state.update_data(password_env_name=env_name)
        await state.set_state(MasterFlow.waiting_for_new_password)
        await message.answer("নতুন পাসওয়ার্ড লিখুন (কমপক্ষে ৮ অক্ষর):")

    @dispatcher.message(MasterFlow.waiting_for_new_password)
    async def save_new_password(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        data = await state.get_data()
        new_password = message.text or ""
        try:
            update_password(settings, data.get("password_env_name", ""), new_password)
        except ValueError as error:
            await message.answer(str(error) + " আবার লিখুন:")
            return
        await state.clear()
        await message.answer(
            "পাসওয়ার্ড পরিবর্তন হয়েছে। .env ফাইলও আপডেট করা হয়েছে।",
            reply_markup=master_admin_keyboard(),
        )

    @dispatcher.message(F.text == "📊 Excel আপলোড")
    async def request_excel_type(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await state.set_state(MasterFlow.waiting_for_excel_type)
        await message.answer(
            "কোন ধরনের Excel আপলোড করবেন?",
            reply_markup=excel_type_keyboard(),
        )

    @dispatcher.message(MasterFlow.waiting_for_excel_type)
    async def choose_excel_type(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        import_type = {
            "📍 Site Excel": "sites",
            "🗝 Key Excel": "keys",
        }.get(message.text or "")
        if import_type is None:
            await message.answer(
                "Site Excel অথবা Key Excel নির্বাচন করুন।",
                reply_markup=excel_type_keyboard(),
            )
            return
        await state.update_data(import_type=import_type)
        await state.set_state(MasterFlow.waiting_for_excel_file)
        await message.answer("এখন .xlsx ফাইলটি পাঠান:")

    @dispatcher.message(MasterFlow.waiting_for_excel_file, F.document)
    async def import_uploaded_excel(message: Message, state: FSMContext, bot: Bot) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        document = message.document
        if document is None or not (document.file_name or "").lower().endswith(
            (".xlsx", ".xlsm")
        ):
            await message.answer("শুধু .xlsx বা .xlsm Excel ফাইল দিন।")
            return

        flow_data = await state.get_data()
        import_type = flow_data.get("import_type")
        if import_type not in {"sites", "keys"}:
            await state.clear()
            await message.answer("Excel ধরন নির্বাচন হয়নি। আবার Excel Upload চাপুন।")
            return

        await message.answer("⏳ Excel ফাইল যাচাই ও import হচ্ছে...")
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                excel_path = Path(temp_dir) / "upload.xlsx"
                await bot.download(document.file_id, destination=excel_path)
                initialize_database()
                importer = import_sites if import_type == "sites" else import_keys
                count = await asyncio.to_thread(importer, excel_path)
        except (
            BadZipFile,
            InvalidFileException,
            KeyError,
            OSError,
            TelegramAPIError,
            ValueError,
        ) as error:
            logging.exception("Excel import failed")
            await message.answer(f"Excel ফাইল পড়া যায়নি: {error}")
            return

        await state.clear()
        await message.answer(
            f"Excel ডাটা আমদানি সম্পন্ন। প্রক্রিয়াকৃত রেকর্ড: {count}",
            reply_markup=master_admin_keyboard(),
        )

    @dispatcher.message(MasterFlow.waiting_for_excel_file)
    async def excel_file_required(message: Message) -> None:
        await message.answer("অনুগ্রহ করে .xlsx বা .xlsm ফাইল পাঠান।")

    @dispatcher.message(F.text == "👷 Employee পরিচালনা")
    async def show_employee_management(message: Message) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await message.answer(
            "Employee পরিচালনা:",
            reply_markup=employee_management_keyboard(),
        )

    @dispatcher.message(F.text == "➕ Employee যোগ")
    async def request_new_employee(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await state.set_state(EmployeeManagementFlow.waiting_for_new_employee)
        await message.answer("Employee ID | নাম লিখুন। উদাহরণ: EMP001 | Rahim")

    @dispatcher.message(EmployeeManagementFlow.waiting_for_new_employee)
    async def save_new_employee(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        employee_id, separator, full_name = (message.text or "").partition("|")
        employee_id, full_name = employee_id.strip(), full_name.strip()
        if (
            not separator
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", employee_id)
            or not full_name
            or len(full_name) > 100
        ):
            await message.answer("ফরম্যাট ঠিক নয়। লিখুন: EmployeeID | নাম")
            return
        try:
            add_employee(employee_id, full_name)
        except sqlite3.IntegrityError:
            await message.answer("এই Employee ID আগে থেকেই আছে।")
            return
        await state.clear()
        await message.answer(
            f"Employee যোগ হয়েছে: {employee_id}",
            reply_markup=employee_management_keyboard(),
        )

    @dispatcher.message(F.text == "➖ Employee বাদ")
    async def request_employee_to_remove(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await state.set_state(EmployeeManagementFlow.waiting_for_employee_to_remove)
        await message.answer("যে Employee বাদ দেবেন, তার ID লিখুন:")

    @dispatcher.message(EmployeeManagementFlow.waiting_for_employee_to_remove)
    async def deactivate_employee(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        employee_id = (message.text or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", employee_id):
            await message.answer("সঠিক Employee ID লিখুন:")
            return
        removed = remove_employee(employee_id)
        await state.clear()
        await message.answer(
            "Employee বাদ দেওয়া হয়েছে।"
            if removed
            else "সক্রিয় Employee ID পাওয়া যায়নি।",
            reply_markup=employee_management_keyboard(),
        )

    @dispatcher.message(F.text == "🪪 Employee তথ্য/ছবি")
    async def request_employee_profile(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        await state.set_state(EmployeeManagementFlow.waiting_for_profile_employee_id)
        await message.answer("যে সক্রিয় Employee-র তথ্য দেবেন, তার ID লিখুন:")

    @dispatcher.message(EmployeeManagementFlow.waiting_for_profile_employee_id)
    async def choose_employee_profile(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        employee_id = (message.text or "").strip()
        if get_employee(employee_id) is None:
            await message.answer("সক্রিয় Employee ID পাওয়া যায়নি। আবার ID লিখুন:")
            return
        await state.update_data(employee_id=employee_id)
        await state.set_state(EmployeeManagementFlow.waiting_for_profile_details)
        await message.answer(
            "বাসার ঠিকানা | পদবি | মোবাইল লিখুন।\n"
            "উদাহরণ: Agrabad, Chattogram | Technician | +8801XXXXXXXXX"
        )

    @dispatcher.message(EmployeeManagementFlow.waiting_for_profile_details)
    async def save_employee_profile_details(
        message: Message,
        state: FSMContext,
    ) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        address, separator, remaining = (message.text or "").partition("|")
        designation, second_separator, mobile = remaining.partition("|")
        address, designation, mobile = (
            address.strip(),
            designation.strip(),
            mobile.strip(),
        )
        if (
            not separator
            or not second_separator
            or not address
            or len(address) > 500
            or not designation
            or len(designation) > 100
            or not re.fullmatch(r"[+0-9()\-\s]{6,24}", mobile)
        ):
            await message.answer(
                "তথ্য সঠিক নয়। ঠিকানা | পদবি | মোবাইল ফরম্যাটে আবার লিখুন:"
            )
            return
        data = await state.get_data()
        if not update_employee_profile(
            data["employee_id"],
            address,
            designation,
            mobile,
        ):
            await state.clear()
            await message.answer("Employee আর সক্রিয় নেই।")
            return
        await state.set_state(EmployeeManagementFlow.waiting_for_employee_photo)
        await message.answer("এখন Employee-র ছবি পাঠান, অথবা বাদ দিতে /skip লিখুন:")

    @dispatcher.message(EmployeeManagementFlow.waiting_for_employee_photo, F.photo)
    async def save_employee_photo(
        message: Message,
        state: FSMContext,
        bot: Bot,
    ) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        photo = message.photo[-1] if message.photo else None
        if photo is None or (photo.file_size or 0) > 5 * 1024 * 1024:
            await message.answer("ছবিটি ৫ MB-এর মধ্যে হতে হবে। আবার ছবি দিন বা /skip লিখুন:")
            return
        photo_buffer = BytesIO()
        try:
            await bot.download(photo.file_id, destination=photo_buffer)
        except (OSError, TelegramAPIError) as error:
            logging.exception("Employee photo download failed")
            await message.answer(f"ছবি ডাউনলোড করা যায়নি: {error}")
            return
        photo_data = photo_buffer.getvalue()
        if len(photo_data) > 5 * 1024 * 1024:
            await message.answer("ছবিটি ৫ MB-এর মধ্যে হতে হবে। অন্য ছবি দিন বা /skip লিখুন:")
            return
        data = await state.get_data()
        if not set_employee_photo(data["employee_id"], photo_data):
            await state.clear()
            await message.answer("Employee আর সক্রিয় নেই।")
            return
        await state.clear()
        await message.answer(
            "Employee-র তথ্য ও ছবি সংরক্ষিত হয়েছে।",
            reply_markup=employee_management_keyboard(),
        )

    @dispatcher.message(EmployeeManagementFlow.waiting_for_employee_photo)
    async def employee_photo_or_skip(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        if (message.text or "").strip().lower() == "/skip":
            await state.clear()
            await message.answer(
                "ব্যক্তিগত তথ্য সংরক্ষিত হয়েছে; ছবি বাদ দেওয়া হয়েছে।",
                reply_markup=employee_management_keyboard(),
            )
            return
        await message.answer("ছবি পাঠান অথবা /skip লিখুন।")

    @dispatcher.message(F.text == "🏢 অফিসের অবস্থান")
    async def request_office_location(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        current_location = get_office_location()
        current_text = (
            f"\nবর্তমান Lat/Long: {current_location[0]}, {current_location[1]}"
            if current_location
            else ""
        )
        await state.set_state(MasterFlow.waiting_for_office_location)
        await message.answer(
            "অফিসের latitude, longitude লিখুন। উদাহরণ: 22.3569, 91.7832"
            + current_text
        )

    @dispatcher.message(MasterFlow.waiting_for_office_location)
    async def save_office_location(message: Message, state: FSMContext) -> None:
        if not has_role(message.from_user.id, "master_admin", authenticated_roles):
            await state.clear()
            await message.answer("Master Admin প্রবেশ প্রয়োজন।")
            return
        values = (message.text or "").split(",")
        try:
            if len(values) != 2:
                raise ValueError
            latitude, longitude = map(float, values)
            if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                raise ValueError
        except ValueError:
            await message.answer("Lat, Long সঠিকভাবে লিখুন, যেমন: 22.3569, 91.7832")
            return
        set_office_location(latitude, longitude)
        await state.clear()
        await message.answer(
            f"অফিসের অবস্থান সংরক্ষিত: {latitude}, {longitude}",
            reply_markup=master_admin_keyboard(),
        )

    logging.info("✅ OPERATION Telegram bot is ready and polling.")
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
