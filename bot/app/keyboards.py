from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def keyboard(*rows: tuple[str, ...]) -> ReplyKeyboardMarkup:
    """বাংলা লেবেলসহ সাধারণ reply keyboard তৈরি করুন।"""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=label) for label in row]
            for row in rows
        ],
        resize_keyboard=True,
    )


def home_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("👑 Admin", "👷 Employee"),
        ("⬅️ Back", "🏠 Home"),
    )


def admin_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("🔐 Master Admin", "🛠 Normal Admin"),
        ("⬅️ Back", "🏠 Home"),
    )


def normal_admin_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("📍 সাইট", "🗝 চাবি"),
        ("👷 Employee Live", "📋 কাজের তথ্য"),
        ("📋 TT", "🧭 Movement"),
        ("⬅️ Back", "🏠 Home"),
    )


def master_admin_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("🔑 পাসওয়ার্ড পরিবর্তন", "📊 Excel আপলোড"),
        ("👷 Employee পরিচালনা", "🏢 অফিসের অবস্থান"),
        ("⬅️ Back", "🏠 Home"),
    )


def password_target_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("🔑 Admin password", "👷 Employee password"),
        ("🔐 Master Admin password",),
        ("⬅️ Back", "🏠 Home"),
    )


def excel_type_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("📍 Site Excel", "🗝 Key Excel"),
        ("⬅️ Back", "🏠 Home"),
    )


def employee_management_keyboard() -> ReplyKeyboardMarkup:
    return keyboard(
        ("➕ Employee যোগ", "➖ Employee বাদ"),
        ("🪪 Employee তথ্য/ছবি",),
        ("⬅️ Back", "🏠 Home"),
    )


def employee_list_keyboard(
    employees: list[tuple[str, str, str]],
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{status} {name}"[:60],
                    callback_data=f"employee:{employee_id}",
                )
            ]
            for employee_id, name, status in employees
        ]
    )


def tt_list_keyboard(
    tickets: list[tuple[int, str, str, str, int | None]],
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=(
                        f"{site_code} · {work_type} · "
                        f"{employee_name or 'Assign pending'}"
                        f"{f' · {eta}m' if eta is not None else ''}"
                    )[:64],
                    callback_data=f"tt:{tt_id}",
                )
            ]
            for tt_id, site_code, work_type, employee_name, eta in tickets
        ]
    )
