
from __future__ import annotations

import re
import math

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    Contact,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Location,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from config import BOT_TOKEN, KING_ADMIN_ID, WEBAPP_URL
from app.database import (
    add_product,
    add_review,
    add_to_cart,
    approve_seller,
    block_user,
    can_customer_review_order,
    cart_total,
    create_shop_category,
    clear_cart,
    create_or_update_shop,
    create_order,
    create_seller_request,
    add_offline_sale,
    delete_product,
    format_order_items,
    get_cart,
    get_order,
    get_order_items,
    get_orders_count,
    get_active_user_ids,
    get_approved_seller_ids,
    find_nearby_shops,
    get_product,
    get_sellers_count,
    get_shop_by_code,
    get_shop_by_id,
    list_shops_all,
    get_shop_by_owner,
    get_shop_review_summary,
    get_user,
    get_users_count,
    init_db,
    is_king_admin,
    is_seller,
    list_customer_orders,
    list_low_rated_shops,
    list_products,
    list_products_filtered,
    list_shop_categories,
    list_shop_orders,
    list_shops,
    nearest_shop,
    normalize_qty_for_unit,
    calculate_qty_by_amount,
    pending_seller_requests,
    remove_cart_item,
    save_customer_location,
    save_customer_phone,
    set_shop_image,
    set_shop_open_status,
    set_shop_type,
    seller_order_stats,
    offline_sales_total,
    offline_sales_count,
    seller_products_count,
    set_preferred_shop,
    set_shop_location,
    unblock_user,
    grant_seller_access,
    upsert_user,
    update_cart_item_qty,
    update_order_status,
)

bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)

seller_temp: dict[int, dict] = {}
customer_temp: dict[int, dict] = {}
review_temp: dict[int, dict] = {}
order_status_msg_ids: dict[int, int] = {}
cart_flow_temp: dict[int, dict] = {}


# =========================
# KEYBOARDS
# =========================

def main_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    user = get_user(user_id)
    rows = [
        [KeyboardButton(text="🛒 Xarid"), KeyboardButton(text="🧺 Savatcha")],
        [KeyboardButton(text="📦 Buyurtmalarim"), KeyboardButton(text="📍 Lokatsiya yuborish", request_location=True)],
        [KeyboardButton(text="🏬 Do'konlar"), KeyboardButton(text="🌐 Web App", web_app=WebAppInfo(url=WEBAPP_URL))],
    ]
    if user and user["role"] == "seller" and user["seller_status"] == "approved":
        rows.append([KeyboardButton(text="🏪 Seller panel")])
    elif not user or user["seller_status"] != "approved":
        rows.append([KeyboardButton(text="📝 Seller bo‘lish")])

    if user_id == KING_ADMIN_ID or (user and user["role"] == "king"):
        rows.append([KeyboardButton(text="👑 King panel")])

    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def seller_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Mahsulot qo‘shish"), KeyboardButton(text="📋 Mahsulotlarim")],
            [KeyboardButton(text="🗂 Bo‘lim qo‘shish"), KeyboardButton(text="💸 Offline savdo")],
            [KeyboardButton(text="📥 Buyurtmalar"), KeyboardButton(text="📊 Seller statistika")],
            [KeyboardButton(text="🟢 Do‘konni ochish"), KeyboardButton(text="🔴 Do‘konni yopish")],
            [KeyboardButton(text="🏪 Do‘kon sozlash"), KeyboardButton(text="⬅️ Asosiy menu")],
        ],
        resize_keyboard=True,
    )


def king_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🕓 So‘rovlar"), KeyboardButton(text="📊 Statistika")],
            [KeyboardButton(text="📣 Sellerlarga e’lon"), KeyboardButton(text="🌍 Hammaga e’lon")],
            [KeyboardButton(text="⛔ Foydalanuvchini bloklash"), KeyboardButton(text="✅ Foydalanuvchini ochish")],
            [KeyboardButton(text="⬅️ Asosiy menu")],
        ],
        resize_keyboard=True,
    )


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Telegram raqamim", request_contact=True)],
            [KeyboardButton(text="⬅️ Bekor qilish")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def location_request_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📍 Lokatsiya yuborish", request_location=True)],
            [KeyboardButton(text="⬅️ Bekor qilish")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


# =========================
# INLINE HELPERS
# =========================

def product_qty_buttons(product_id: int, unit: str) -> InlineKeyboardMarkup:
    unit_lower = (unit or "").lower()

    if "kg" in unit_lower:
        opts = [("0.5 kg", 0.5), ("1 kg", 1), ("2 kg", 2)]
    elif "g" in unit_lower and "kg" not in unit_lower:
        opts = [("250 g", 250), ("500 g", 500), ("1000 g", 1000)]
    elif "dona" in unit_lower or "ta" in unit_lower:
        opts = [("1 dona", 1), ("2 dona", 2), ("5 dona", 5)]
    else:
        opts = [("1", 1), ("2", 2), ("3", 3)]

    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"cartadd:{product_id}:{qty}") for label, qty in opts],
        [
            InlineKeyboardButton(text=f"⚖️ Boshqa {short_unit(unit)}", callback_data=f"customqty:{product_id}"),
            InlineKeyboardButton(text="💵 Summaga ko‘ra", callback_data=f"customsum:{product_id}"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cart_item_buttons(product_id: int, qty: float) -> InlineKeyboardMarkup:
    decrease = max(float(qty) - 1, 0)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➖", callback_data=f"cartset:{product_id}:{decrease}"),
                InlineKeyboardButton(text="➕", callback_data=f"cartset:{product_id}:{float(qty) + 1}"),
                InlineKeyboardButton(text="❌ Olib tashlash", callback_data=f"cartdel:{product_id}"),
            ]
        ]
    )


def cart_footer_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Buyurtma berish", callback_data="checkout:start")],
            [InlineKeyboardButton(text="🗑 Savatchani tozalash", callback_data="cart:clear")],
        ]
    )


def seller_order_buttons(order_id: int, status: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    if status == "new":
        rows.append([InlineKeyboardButton(text="✅ Qabul qildim", callback_data=f"order:{order_id}:accepted")])
    if status in {"accepted"}:
        rows.append([InlineKeyboardButton(text="📦 Tayyor bo‘ldi", callback_data=f"order:{order_id}:packed")])
    if status in {"packed"}:
        rows.append([InlineKeyboardButton(text="🚚 Kuryer oldi", callback_data=f"order:{order_id}:on_the_way")])
    if status in {"on_the_way"}:
        rows.append([InlineKeyboardButton(text="✅ Yetkazildi", callback_data=f"order:{order_id}:delivered")])

    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"order:{order_id}:cancelled")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def receive_buttons(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="✅ Oldim", callback_data=f"receive:{order_id}")]]
    )


def rating_buttons(kind: str, order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{i} ⭐", callback_data=f"rate:{kind}:{order_id}:{i}") for i in range(1, 6)]
        ]
    )


def delete_product_button(product_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"delprod:{product_id}")]]
    )


# =========================
# HELPERS
# =========================

def is_active_user(user_id: int) -> bool:
    user = get_user(user_id)
    if not user:
        return True
    return bool(user["is_active"])


async def send_announcement(target_ids: list[int], text: str) -> tuple[int, int]:
    sent = 0
    failed = 0
    unique_ids = []
    seen = set()
    for uid in target_ids:
        if uid in seen or uid == KING_ADMIN_ID:
            continue
        seen.add(uid)
        unique_ids.append(uid)

    for target_id in unique_ids:
        try:
            await bot.send_message(target_id, f"📢 <b>E’lon</b>\n\n{text}")
            sent += 1
        except Exception:
            failed += 1
    return sent, failed


def money(v: float) -> str:
    return f"{int(round(float(v))):,}".replace(",", " ")


def short_unit(unit: str) -> str:
    unit_lower = (unit or "").lower()

    if "kg" in unit_lower:
        return "kg"
    if "g" in unit_lower and "kg" not in unit_lower:
        return "gram"
    if "dona" in unit_lower or "ta" in unit_lower:
        return "dona"

    return unit or "birlik"

SHOP_TYPE_LABELS = {
    "grocery": "🛒 Oziq-ovqat",
    "cafe": "☕ Kafe",
    "restaurant": "🍽 Restoran",
    "burger": "🍔 Burger",
    "household": "🏠 Xo‘jalik mollari",
    "pharmacy": "💊 Dorixona",
    "general": "🏬 Boshqa",
}


def shop_type_name(code: str) -> str:
    return SHOP_TYPE_LABELS.get(code, code)


def distance_text(km: float) -> str:
    meters = km * 1000
    if meters < 1000:
        return f"{int(round(meters))} m"
    return f"{km:.1f} km"


def shop_types_keyboard() -> InlineKeyboardMarkup:
    rows = []
    items = list(SHOP_TYPE_LABELS.items())
    for i in range(0, len(items), 2):
        row = []
        for code, label in items[i:i+2]:
            row.append(InlineKeyboardButton(text=label, callback_data=f"stype:{code}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔎 Do‘kon qidirish", callback_data="shops:search")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def shop_categories_keyboard(shop_id: int) -> InlineKeyboardMarkup:
    rows = []
    categories = list_shop_categories(shop_id)
    for i in range(0, len(categories), 2):
        row = []
        for cat in categories[i:i+2]:
            row.append(InlineKeyboardButton(text=cat, callback_data=f"shopcat:{shop_id}:{cat}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🛍 Hamma mahsulot", callback_data=f"shopcat:{shop_id}:all")])
    rows.append([InlineKeyboardButton(text="🔎 Mahsulot qidirish", callback_data=f"prodsearch:{shop_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def product_grid_keyboard(products: list, page: int = 0, page_size: int = 8) -> InlineKeyboardMarkup:
    start = page * page_size
    chunk = products[start:start+page_size]
    rows=[]
    for i in range(0, len(chunk), 2):
        row=[]
        for product in chunk[i:i+2]:
            row.append(InlineKeyboardButton(text=product['name'][:28], callback_data=f"pview:{product['id']}"))
        rows.append(row)
    nav=[]
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"plist:{page-1}"))
    if start + page_size < len(products):
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"plist:{page+1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows or [[InlineKeyboardButton(text="Bo‘sh", callback_data="noop")]])


async def show_product_detail(target: Message | CallbackQuery, product_id: int) -> None:
    product = get_product(product_id)
    if not product:
        if isinstance(target, CallbackQuery):
            await target.answer("Mahsulot topilmadi", show_alert=True)
        return
    caption = (
        f"<b>{product['name']}</b>\n"
        f"Bo‘lim: {product['category']}\n"
        f"Narx: <b>{money(product['price'])} so‘m</b> / {product['unit']}\n"
        f"Qoldiq: {product['stock_qty']}"
    )
    markup = product_qty_buttons(int(product['id']), product['unit'])
    msg = target.message if isinstance(target, CallbackQuery) else target
    image_value = (product['image_url'] or '').strip()
    if image_value:
        try:
            await msg.answer_photo(image_value, caption=caption, reply_markup=markup)
            return
        except Exception:
            pass
    await msg.answer(caption, reply_markup=markup)


async def show_shop_categories(message: Message, shop_id: int) -> None:
    shop = get_shop_by_id(shop_id)
    if not shop:
        await message.answer("Do‘kon topilmadi.")
        return
    set_preferred_shop(message.from_user.id, shop_id)
    cats = list_shop_categories(shop_id)
    text = f"<b>{shop['name']}</b>\n{shop_type_name(shop['shop_type'] or 'general')}\nManzil: {shop['address']}"
    if not int(shop['is_open']):
        text += "\n🔴 Hozir yopiq"
    if cats:
        text += "\n\nBo‘limni tanlang:"
        await message.answer(text, reply_markup=main_keyboard(message.from_user.id))
        await message.answer("🗂 Bo‘limlar", reply_markup=shop_categories_keyboard(shop_id))
    else:
        products = list_products_filtered(shop_id)
        await message.answer(text)
        if not products:
            await message.answer("Bu do‘konda hali mahsulot yo‘q.")
            return
        customer_temp[message.from_user.id] = {"products": [int(p['id']) for p in products], "shop_id": shop_id}
        await message.answer("Mahsulotlar", reply_markup=product_grid_keyboard(products, 0))


async def send_product_card(message: Message, product) -> None:
    caption = (
        f"<b>{product['name']}</b>\n"
        f"Kategoriya: {product['category']}\n"
        f"Narx: {money(product['price'])} so‘m / {short_unit(product['unit'])}\n"
        f"Mavjud: {product['stock_qty']} {product['unit']}"
    )
    image_value = (product["image_url"] or "").strip() if "image_url" in product.keys() else ""
    markup = product_qty_buttons(int(product["id"]), product["unit"])
    if image_value:
        try:
            await message.answer_photo(photo=image_value, caption=caption, reply_markup=markup)
            return
        except Exception:
            pass
    await message.answer(caption, reply_markup=markup)


async def _safe_add_to_cart(user_id: int, product_id: int, qty: float) -> tuple[bool, str]:
    if qty <= 0:
        return False, "Miqdor 0 dan katta bo‘lishi kerak."

    product = get_product(product_id)
    if not product or not product["is_active"]:
        return False, "Mahsulot topilmadi."

    user = get_user(user_id)
    pref_shop = int(user["preferred_shop_id"]) if user and user["preferred_shop_id"] else None
    if pref_shop and int(product["shop_id"]) != pref_shop:
        return False, "Bu mahsulot boshqa do‘konga tegishli. Avval do‘konni almashtiring yoki savatchani tozalang."

    cart = get_cart(user_id)
    if cart and int(cart[0]["shop_id"]) != int(product["shop_id"]):
        return False, "Savatchada boshqa do‘kon mahsulotlari bor. Avval savatchani tozalang."

    add_to_cart(user_id, product_id, qty)
    return True, f"✅ Savatchaga qo‘shildi: {product['name']} × {qty}"


def order_status_text(status: str) -> str:
    mapping = {
        "new": "🆕 Yangi buyurtma",
        "accepted": "✅ Buyurtma qabul qilindi",
        "packed": "📦 Buyurtma tayyor bo‘ldi",
        "on_the_way": "🚚 Kuryer buyurtmani olib yo‘lga chiqdi",
        "delivered": "✅ Buyurtma yetkazildi",
        "cancelled": "❌ Buyurtma bekor qilindi",
    }
    return mapping.get(status, status)


async def notify_customer_order_status(order_id: int, status: str) -> None:
    order = get_order(order_id)
    if not order:
        return
    customer_id = int(order["customer_id"])

    old_msg_id = order_status_msg_ids.get(order_id)
    if old_msg_id:
        try:
            await bot.delete_message(customer_id, old_msg_id)
        except Exception:
            pass

    text = f"{order_status_text(status)}\nOrder #{order_id}"
    markup = receive_buttons(order_id) if status == "delivered" else None

    try:
        msg = await bot.send_message(customer_id, text, reply_markup=markup)
        order_status_msg_ids[order_id] = msg.message_id
    except Exception:
        pass


# =========================
# START / MAIN
# =========================

async def finalize_customer_order(message: Message, user_id: int, name: str, phone: str, note: str = "") -> None:
    user = get_user(user_id)
    if not user or user["lat"] is None or user["lon"] is None:
        customer_temp[user_id] = {"step": "awaiting_checkout_location", "name": name, "phone": phone, "note": note}
        await message.answer(
            "📍 Buyurtmani yakunlash uchun avval lokatsiya yuboring.",
            reply_markup=location_request_keyboard(),
        )
        return

    save_customer_phone(user_id, phone)
    order_id = create_order(
        user_id,
        name,
        phone,
        "Lokatsiya bo‘yicha yetkazish",
        float(user["lat"]),
        float(user["lon"]),
        note,
    )
    customer_temp.pop(user_id, None)

    if not order_id:
        await message.answer("Buyurtma yaratilmadi.", reply_markup=main_keyboard(user_id))
        return

    order = get_order(order_id)
    await message.answer(
        "✅ Buyurtmangiz qabul qilindi. Tez orada sotuvchi buyurtmani ko‘rib chiqadi.",
        reply_markup=main_keyboard(user_id),
    )
    shop = get_shop_by_id(int(order["shop_id"])) if order else None
    if shop:
        seller_text = (
            f"🆕 <b>Yangi buyurtma #{order_id}</b>\n"
            f"Mijoz: {order['customer_name']}\n"
            f"Telefon: {order['customer_phone']}\n"
            f"Manzil: {order['address_text']}\n\n"
            f"{format_order_items(order_id)}\n\n"
            f"Jami: <b>{money(order['total_amount'])} so‘m</b>"
        )
        try:
            await bot.send_message(
                int(shop["owner_id"]),
                seller_text,
                reply_markup=seller_order_buttons(order_id, order["status"]),
            )
        except Exception:
            pass


@router.message(Command("start"))
async def start_handler(message: Message) -> None:
    init_db()
    full_name = message.from_user.full_name if message.from_user else "User"
    upsert_user(message.from_user.id, full_name)

    if not is_active_user(message.from_user.id):
        await message.answer("⛔ Siz bloklangansiz.")
        return

    user = get_user(message.from_user.id)
    if not user or user["lat"] is None or user["lon"] is None:
        await message.answer(
            "📍 Iltimos lokatsiyangizni yuboring.",
            reply_markup=location_request_keyboard(),
        )
        return

    text = (
        "<b>OLBER MARKET</b>\n\n"
        "🛍 Xaridorlar tugmalar orqali mahsulot tanlaydi\n"
        "🏪 Seller mahsulot qo‘shadi va buyurtmalarni boshqaradi\n"
        "👑 King admin sifat va xizmatni nazorat qiladi"
    )
    await message.answer(text, reply_markup=main_keyboard(message.from_user.id))

@router.message(F.text == "🌐 Web App")
async def web_app_info(message: Message) -> None:
    await message.answer("🌐 Web App tugmasini bosib oching.", reply_markup=main_keyboard(message.from_user.id))


@router.message(F.location)
async def location_handler(message: Message) -> None:
    location: Location = message.location
    user_id = message.from_user.id

    if user_id in seller_temp and seller_temp[user_id].get("step") == "shop_location":
        set_shop_location(user_id, location.latitude, location.longitude)
        seller_temp.pop(user_id, None)
        await message.answer("✅ Do‘kon lokatsiyasi saqlandi.", reply_markup=seller_keyboard())
        return

    if user_id in customer_temp and customer_temp[user_id].get("step") == "address_location":
        state = customer_temp[user_id]
        state["lat"] = location.latitude
        state["lon"] = location.longitude
        address_text = state.get("address_text", "Lokatsiya yuborildi")
        order_id = create_order(
            user_id,
            state["name"],
            state["phone"],
            address_text,
            location.latitude,
            location.longitude,
            state.get("note", ""),
        )
        customer_temp.pop(user_id, None)
        if not order_id:
            await message.answer("Buyurtma yaratilmadi.", reply_markup=main_keyboard(user_id))
            return

        order = get_order(order_id)
        await message.answer(
            "✅ Buyurtmangiz qabul qilindi. Tez orada sotuvchi buyurtmani ko‘rib chiqadi.",
            reply_markup=main_keyboard(user_id),
        )
        shop = get_shop_by_id(int(order["shop_id"]))
        if shop:
            seller_text = (
                f"🆕 <b>Yangi buyurtma #{order_id}</b>\n"
                f"Mijoz: {order['customer_name']}\n"
                f"Telefon: {order['customer_phone']}\n"
                f"Manzil: {order['address_text']}\n\n"
                f"{format_order_items(order_id)}\n\n"
                f"Jami: <b>{money(order['total_amount'])} so‘m</b>"
            )
            try:
                await bot.send_message(
                    int(shop["owner_id"]),
                    seller_text,
                    reply_markup=seller_order_buttons(order_id, order["status"]),
                )
            except Exception:
                pass
        return

    save_customer_location(user_id, location.latitude, location.longitude)
    await message.answer("📍 Lokatsiya saqlandi.", reply_markup=main_keyboard(user_id))

    pending_step = customer_temp.get(user_id, {}).get("step")
    if pending_step in {"awaiting_buy_location", "choose_shop_type"}:
        customer_temp[user_id] = {"step": "choose_shop_type"}
        await message.answer("Kerakli bo‘limni tanlang:", reply_markup=shop_types_keyboard())


@router.message(F.contact)
async def contact_handler(message: Message) -> None:
    user_id = message.from_user.id
    contact: Contact = message.contact

    if user_id in customer_temp and customer_temp[user_id].get("step") == "phone":
        customer_temp[user_id]["phone"] = contact.phone_number
        await finalize_customer_order(
            message,
            user_id,
            customer_temp[user_id]["name"],
            contact.phone_number,
            customer_temp[user_id].get("note", ""),
        )
        return


# =========================
# KING PANEL
# =========================

@router.message(F.text == "👑 King panel")
async def king_panel(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    await message.answer("👑 King panel", reply_markup=king_keyboard())


@router.message(F.text == "🕓 So‘rovlar")
async def king_requests(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    rows = pending_seller_requests()
    if not rows:
        await message.answer("So‘rov yo‘q.")
        return

    text = "<b>Pending seller requests</b>\n\n"
    for row in rows[:20]:
        text += (
            f"ID: <code>{row['telegram_id']}</code>\n"
            f"Ism: {row['full_name']}\n"
            f"Telefon: {row['phone']}\n"
            f"Do‘kon: {row['shop_name']}\n"
            f"Tasdiqlash: /approve_{row['telegram_id']}\n\n"
        )
    await message.answer(text)


@router.message(Command(re.compile(r"approve_(\d+)")))
async def approve_command(message: Message, command: CommandObject) -> None:
    if not is_king_admin(message.from_user.id):
        return
    target_id = int(command.command.split("_")[1])
    approve_seller(target_id)
    await message.answer(f"✅ Seller tasdiqlandi: {target_id}")
    try:
        await bot.send_message(target_id, "✅ Siz seller sifatida tasdiqlandingiz. Endi Seller panel ochiladi.")
    except Exception:
        pass


@router.message(F.text == "⛔ Foydalanuvchini bloklash")
async def king_block_prompt(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "block_user"}
    await message.answer("Blok qilinadigan Telegram ID ni yuboring.")


@router.message(F.text == "✅ Foydalanuvchini ochish")
async def king_unblock_prompt(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "unblock_user"}
    await message.answer("Ochiladigan Telegram ID ni yuboring.")


@router.message(F.text == "📊 Statistika")
async def king_stats(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return

    low_rated = list_low_rated_shops(limit=5, threshold=3.5)
    text = (
        f"👥 Foydalanuvchilar: {get_users_count()}\n"
        f"🛍 Sellerlar: {get_sellers_count()}\n"
        f"🏪 Do‘konlar: {len(list_shops())}\n"
        f"📦 Buyurtmalar: {get_orders_count()}\n\n"
    )

    if low_rated:
        text += "<b>⚠️ Sifati pasaygan do‘konlar</b>\n"
        for row in low_rated:
            text += (
                f"- {row['name']} | Mahsulot: {row['product_avg']} | "
                f"Kuryer: {row['courier_avg']} | Tezlik: {row['speed_avg']}\n"
            )
    else:
        text += "Hozircha past reytingli do‘kon topilmadi."

    await message.answer(text)


@router.message(F.text == "📣 Sellerlarga e’lon")
async def seller_announcement_prompt(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "announce_sellers"}
    await message.answer("📣 Sellerlarga yuboriladigan e’lon matnini yuboring.")


@router.message(F.text == "🌍 Hammaga e’lon")
async def all_announcement_prompt(message: Message) -> None:
    if not is_king_admin(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "announce_all"}
    await message.answer("🌍 Barcha foydalanuvchilarga yuboriladigan e’lon matnini yuboring.")


# =========================
# SELLER PANEL
# =========================

@router.message(F.text == "🏪 Seller panel")
async def seller_panel(message: Message) -> None:
    if not is_seller(message.from_user.id):
        await message.answer("Seller panel sizga ochiq emas.")
        return
    await message.answer("🏪 Seller panel", reply_markup=seller_keyboard())


@router.message(F.text == "🏪 Do‘kon sozlash")
async def setup_shop(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "shop_name"}
    await message.answer("Do‘kon nomini yuboring.")


@router.message(F.text == "➕ Mahsulot qo‘shish")
async def add_product_start(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Avval do‘kon sozlang.")
        return
    seller_temp[message.from_user.id] = {"step": "product_name"}
    await message.answer("Mahsulot nomini yuboring.")


@router.message(F.text == "📋 Mahsulotlarim")
async def my_products(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Do‘kon topilmadi.")
        return

    rows = list_products(int(shop["id"]))
    if not rows:
        await message.answer("Mahsulot yo‘q.")
        return

    await message.answer(f"<b>{shop['name']} mahsulotlari</b>")
    for product in rows[:30]:
        caption = (
            f"<b>{product['name']}</b>\n"
            f"{product['category']}\n"
            f"{money(product['price'])} so‘m / {product['unit']}\n"
            f"Stock: {product['stock_qty']}"
        )
        image_value = (product["image_url"] or "").strip()
        markup = delete_product_button(int(product["id"]))
        if image_value:
            try:
                await message.answer_photo(image_value, caption=caption, reply_markup=markup)
                continue
            except Exception:
                pass
        await message.answer(caption, reply_markup=markup)


@router.callback_query(F.data.startswith("delprod:"))
async def delete_product_cb(callback: CallbackQuery) -> None:
    if not is_seller(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return
    shop = get_shop_by_owner(callback.from_user.id)
    if not shop:
        await callback.answer("Do‘kon topilmadi", show_alert=True)
        return
    product_id = int(callback.data.split(":")[1])
    delete_product(product_id, int(shop["id"]))
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_caption(caption="🗑 Mahsulot o‘chirildi", reply_markup=None)
    await callback.answer("O‘chirildi")




@router.message(F.text == "🗂 Bo‘lim qo‘shish")
async def add_shop_category_prompt(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    seller_temp[message.from_user.id] = {"step": "shop_category"}
    await message.answer("Yangi bo‘lim nomini yozing. Masalan: Mevalar")


@router.message(F.text == "💸 Offline savdo")
async def add_offline_sale_prompt(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Avval do‘kon sozlang.")
        return
    seller_temp[message.from_user.id] = {"step": "offline_sale_amount"}
    await message.answer("Offline savdo summasini yozing. Masalan: 125000")


@router.message(F.text == "🟢 Do‘konni ochish")
async def open_shop_handler(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Avval do‘kon sozlang.")
        return
    set_shop_open_status(int(shop['id']), 1)
    await message.answer("🟢 Do‘kon ochiq holatga o‘tdi.", reply_markup=seller_keyboard())


@router.message(F.text == "🔴 Do‘konni yopish")
async def close_shop_handler(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Avval do‘kon sozlang.")
        return
    set_shop_open_status(int(shop['id']), 0)
    await message.answer("🔴 Do‘kon yopiq holatga o‘tdi.", reply_markup=seller_keyboard())


@router.message(F.text == "📥 Buyurtmalar")
async def seller_orders(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Do‘kon topilmadi.")
        return

    rows = list_shop_orders(int(shop["id"]))
    if not rows:
        await message.answer("Buyurtma yo‘q.")
        return

    for order in rows[:20]:
        text = (
            f"<b>Order #{order['id']}</b>\n"
            f"Status: {order_status_text(order['status'])}\n"
            f"Mijoz: {order['customer_name']}\n"
            f"Telefon: {order['customer_phone']}\n"
            f"Manzil: {order['address_text']}\n\n"
            f"{format_order_items(order['id'])}\n\n"
            f"Jami: <b>{money(order['total_amount'])} so‘m</b>"
        )
        await message.answer(text, reply_markup=seller_order_buttons(int(order["id"]), order["status"]))


@router.callback_query(F.data.startswith("order:"))
async def seller_order_action(callback: CallbackQuery) -> None:
    if not is_seller(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return
    _, order_id_str, status = callback.data.split(":")
    order_id = int(order_id_str)
    order = get_order(order_id)
    shop = get_shop_by_owner(callback.from_user.id)
    if not order or not shop or int(order["shop_id"]) != int(shop["id"]):
        await callback.answer("Buyurtma topilmadi", show_alert=True)
        return

    update_order_status(order_id, status)
    order = get_order(order_id)

    text = (
        f"<b>Order #{order['id']}</b>\n"
        f"Status: {order_status_text(order['status'])}\n"
        f"Mijoz: {order['customer_name']}\n"
        f"Telefon: {order['customer_phone']}\n"
        f"Manzil: {order['address_text']}\n\n"
        f"{format_order_items(order['id'])}\n\n"
        f"Jami: <b>{money(order['total_amount'])} so‘m</b>"
    )
    await callback.message.edit_text(text, reply_markup=seller_order_buttons(order_id, status))
    await notify_customer_order_status(order_id, status)
    await callback.answer("Yangilandi")


@router.message(F.text == "📊 Seller statistika")
async def seller_stats_view(message: Message) -> None:
    if not is_seller(message.from_user.id):
        return
    shop = get_shop_by_owner(message.from_user.id)
    if not shop:
        await message.answer("Do‘kon topilmadi.")
        return

    stats = seller_order_stats(int(shop["id"]))
    products_count = seller_products_count(int(shop["id"]))
    review = get_shop_review_summary(int(shop["id"]))
    text = (
        f"🏪 <b>{shop['name']}</b>\n"
        f"📦 Mahsulotlar: {products_count}\n"
        f"🆕 Yangi: {stats.get('new', 0)}\n"
        f"✅ Qabul qilingan: {stats.get('accepted', 0)}\n"
        f"📦 Tayyor: {stats.get('packed', 0)}\n"
        f"🚚 Yo‘lda: {stats.get('on_the_way', 0)}\n"
        f"✅ Yetkazilgan: {stats.get('delivered', 0)}\n"
        f"❌ Bekor qilingan: {stats.get('cancelled', 0)}\n\n"
        f"⭐ Mahsulot sifati: {review['product_avg']}\n"
        f"🚚 Kuryer xizmati: {review['courier_avg']}\n"
        f"⚡ Yetkazish tezligi: {review['speed_avg']}\n"
        f"📝 Sharhlar soni: {review['total_reviews']}"
    )
    await message.answer(text)


@router.message(F.photo)
async def seller_photo_handler(message: Message) -> None:
    user_id = message.from_user.id
    if user_id not in seller_temp:
        return

    state = seller_temp[user_id]
    if state.get("step") != "product_image":
        return

    shop = get_shop_by_owner(user_id)
    if not shop:
        seller_temp.pop(user_id, None)
        await message.answer("Do‘kon topilmadi.", reply_markup=seller_keyboard())
        return

    file_id = message.photo[-1].file_id
    add_product(
        int(shop["id"]),
        state["product_name"],
        state["category"],
        state["unit"],
        state["price"],
        state["stock_qty"],
        file_id,
    )
    seller_temp.pop(user_id, None)
    await message.answer("✅ Mahsulot qo‘shildi.", reply_markup=seller_keyboard())


# =========================
# CUSTOMER
# =========================

@router.message(F.text == "📝 Seller bo‘lish")
async def become_seller(message: Message) -> None:
    seller_temp[message.from_user.id] = {"step": "phone"}
    await message.answer("Telefon raqamingizni yuboring.", reply_markup=ReplyKeyboardRemove())


@router.message(F.text == "🛒 Xarid")
async def customer_shop(message: Message) -> None:
    user = get_user(message.from_user.id)
    if not user or user["lat"] is None or user["lon"] is None:
        customer_temp[message.from_user.id] = {"step": "awaiting_buy_location"}
        await message.answer(
            "📍 Xarid qilish uchun avval lokatsiya yuboring.",
            reply_markup=location_request_keyboard(),
        )
        return

    customer_temp[message.from_user.id] = {"step": "choose_shop_type"}
    await message.answer(
        "Kerakli bo‘limni tanlang:",
        reply_markup=main_keyboard(message.from_user.id),
    )
    await message.answer("🗂 Bo‘limlar", reply_markup=shop_types_keyboard())


@router.callback_query(F.data.startswith("cartadd:"))
async def cart_add_callback(callback: CallbackQuery) -> None:
    _, product_id_str, qty_str = callback.data.split(":")
    ok, msg = await _safe_add_to_cart(callback.from_user.id, int(product_id_str), float(qty_str))
    await callback.answer(msg, show_alert=not ok)


@router.callback_query(F.data.startswith("customqty:"))
async def custom_qty_callback(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[1])
    product = get_product(product_id)
    if not product:
        await callback.answer("Mahsulot topilmadi", show_alert=True)
        return

    cart_flow_temp[callback.from_user.id] = {"mode": "qty", "product_id": product_id}
    await callback.message.answer(
        f"Necha {short_unit(product['unit'])} kerak?\nMasalan: 100, 50, 0.2, 200",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="⬅️ Bekor qilish")]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("customsum:"))
async def custom_sum_callback(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[1])
    product = get_product(product_id)
    if not product:
        await callback.answer("Mahsulot topilmadi", show_alert=True)
        return

    cart_flow_temp[callback.from_user.id] = {"mode": "sum", "product_id": product_id}
    await callback.message.answer(
        "Necha so‘mlik olmoqchisiz?\nMasalan: 20000",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="⬅️ Bekor qilish")]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )
    await callback.answer()


@router.message(F.text == "🏬 Do'konlar")
@router.message(F.text == "🏬 Do‘konlar")
async def stores_list(message: Message) -> None:
    shops = list_shops()
    if not shops:
        await message.answer("Do‘kon yo‘q.")
        return

    text = "<b>Do‘konlar ro‘yxati</b>\n\n"
    for shop in shops[:50]:
        text += f"{shop['id']}. {shop['name']} | Kod: {shop['code']} | Reyting: {shop['rating']}\nTanlash: /shop_{shop['id']}\n\n"
    text += "Yoki do‘kon kodi yuboring. Masalan: M8098"
    await message.answer(text)


@router.message(F.text == "🧺 Savatcha")
async def cart_view(message: Message) -> None:
    cart = get_cart(message.from_user.id)
    if not cart:
        await message.answer("Savatcha bo‘sh.")
        return

    for item in cart:
        text = (
            f"<b>{item['name']}</b>\n"
            f"Miqdor: {item['qty']} {item['unit']}\n"
            f"Narx: {money(item['price'])} so‘m\n"
            f"Jami: <b>{money(item['amount'])} so‘m</b>"
        )
        await message.answer(text, reply_markup=cart_item_buttons(int(item["product_id"]), float(item["qty"])))

    await message.answer(
        f"Obshiy summa: <b>{money(cart_total(message.from_user.id))} so‘m</b>",
        reply_markup=cart_footer_buttons(),
    )


@router.callback_query(F.data.startswith("cartset:"))
async def cart_set_callback(callback: CallbackQuery) -> None:
    _, product_id_str, qty_str = callback.data.split(":")
    product_id = int(product_id_str)
    qty = float(qty_str)

    if qty <= 0:
        remove_cart_item(callback.from_user.id, product_id)
        try:
            await callback.message.delete()
        except Exception:
            await callback.message.edit_text("Savatchadan olib tashlandi.")
        await callback.answer("O‘chirildi")
        return

    update_cart_item_qty(callback.from_user.id, product_id, qty)
    product = get_product(product_id)
    qty = normalize_qty_for_unit(qty, product["unit"])
    amount = qty * float(product["price"])
    text = (
        f"<b>{product['name']}</b>\n"
        f"Miqdor: {qty} {product['unit']}\n"
        f"Narx: {money(product['price'])} so‘m\n"
        f"Jami: <b>{money(amount)} so‘m</b>"
    )
    await callback.message.edit_text(text, reply_markup=cart_item_buttons(product_id, qty))
    await callback.answer("Yangilandi")


@router.callback_query(F.data.startswith("cartdel:"))
async def cart_del_callback(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":")[1])
    remove_cart_item(callback.from_user.id, product_id)
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_text("Savatchadan olib tashlandi.")
    await callback.answer("O‘chirildi")


@router.callback_query(F.data == "cart:clear")
async def cart_clear_callback(callback: CallbackQuery) -> None:
    clear_cart(callback.from_user.id)
    await callback.message.edit_text("Savatcha tozalandi.")
    await callback.answer("Tozalandi")


@router.callback_query(F.data == "checkout:start")
async def checkout_callback(callback: CallbackQuery) -> None:
    cart = get_cart(callback.from_user.id)
    if not cart:
        await callback.answer("Savatcha bo‘sh", show_alert=True)
        return

    user = get_user(callback.from_user.id)
    if not user or user["lat"] is None or user["lon"] is None:
        customer_temp[callback.from_user.id] = {"step": "awaiting_checkout_location"}
        await callback.message.answer(
            "📍 Buyurtma berishdan oldin lokatsiya yuboring.",
            reply_markup=location_request_keyboard(),
        )
        await callback.answer()
        return

    customer_temp[callback.from_user.id] = {"step": "name"}
    await callback.message.answer("Ism-familyangizni yuboring.", reply_markup=ReplyKeyboardRemove())
    await callback.answer()


@router.message(F.text == "📦 Buyurtmalarim")
async def orders_mine(message: Message) -> None:
    rows = list_customer_orders(message.from_user.id)
    if not rows:
        await message.answer("Buyurtmalar yo‘q.")
        return

    text = "<b>Buyurtmalarim</b>\n\n"
    for row in rows[:20]:
        text += f"#{row['id']} | {order_status_text(row['status'])} | {money(row['total_amount'])} so‘m\n\n"
    await message.answer(text)


@router.message(F.text == "⬅️ Asosiy menu")
async def back_menu(message: Message) -> None:
    seller_temp.pop(message.from_user.id, None)
    customer_temp.pop(message.from_user.id, None)
    review_temp.pop(message.from_user.id, None)
    await message.answer("Asosiy menu", reply_markup=main_keyboard(message.from_user.id))


@router.message(Command(re.compile(r"shop_(\d+)")))
async def choose_shop_cmd(message: Message, command: CommandObject) -> None:
    shop_id = int(command.command.split("_")[1])
    shop = get_shop_by_id(shop_id)
    if not shop:
        return
    set_preferred_shop(message.from_user.id, shop_id)
    await message.answer(f"✅ Endi siz {shop['name']} do‘konidan xarid qilasiz.", reply_markup=main_keyboard(message.from_user.id))


# =========================
# RATING FLOW
# =========================

@router.callback_query(F.data.startswith("receive:"))
async def receive_order_callback(callback: CallbackQuery) -> None:
    order_id = int(callback.data.split(":")[1])
    if not can_customer_review_order(order_id, callback.from_user.id):
        await callback.answer("Bu buyurtma uchun baho berib bo‘lmaydi.", show_alert=True)
        return

    review_temp[callback.from_user.id] = {"order_id": order_id}
    await callback.message.edit_text(
        "⭐ Mahsulot sifatiga baho bering:",
        reply_markup=rating_buttons("product", order_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rate:product:"))
async def rate_product_callback(callback: CallbackQuery) -> None:
    _, _, order_id_str, score_str = callback.data.split(":")
    review_temp[callback.from_user.id] = {
        **review_temp.get(callback.from_user.id, {}),
        "order_id": int(order_id_str),
        "product_score": int(score_str),
    }
    await callback.message.edit_text(
        "🚚 Kuryer muomalasiga baho bering:",
        reply_markup=rating_buttons("courier", int(order_id_str)),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rate:courier:"))
async def rate_courier_callback(callback: CallbackQuery) -> None:
    _, _, order_id_str, score_str = callback.data.split(":")
    review_temp[callback.from_user.id] = {
        **review_temp.get(callback.from_user.id, {}),
        "order_id": int(order_id_str),
        "courier_score": int(score_str),
    }
    await callback.message.edit_text(
        "⚡ Yetkazish tezligiga baho bering:",
        reply_markup=rating_buttons("speed", int(order_id_str)),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rate:speed:"))
async def rate_speed_callback(callback: CallbackQuery) -> None:
    _, _, order_id_str, score_str = callback.data.split(":")
    state = review_temp.get(callback.from_user.id, {})
    order = get_order(int(order_id_str))
    if not order:
        await callback.answer("Buyurtma topilmadi", show_alert=True)
        return

    add_review(
        int(order_id_str),
        callback.from_user.id,
        int(order["shop_id"]),
        int(state.get("product_score", 5)),
        int(score_str),
        int(state.get("courier_score", 5)),
        "",
    )
    review_temp.pop(callback.from_user.id, None)
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_text("✅ Rahmat, bahoyingiz saqlandi.")
    await callback.answer("Rahmat, bahoyingiz saqlandi.")


@router.callback_query(F.data == "shops:search")
async def shop_search_prompt(callback: CallbackQuery) -> None:
    customer_temp[callback.from_user.id] = {"step": "shop_search"}
    await callback.message.answer("Do‘kon nomini yozing.")
    await callback.answer()


@router.callback_query(F.data.startswith("stype:"))
async def shop_type_callback(callback: CallbackQuery) -> None:
    shop_type = callback.data.split(":", 1)[1]
    user = get_user(callback.from_user.id)
    if not user or user['lat'] is None or user['lon'] is None:
        customer_temp[callback.from_user.id] = {"step": "awaiting_buy_location"}
        await callback.message.answer("📍 Avval lokatsiya yuboring.", reply_markup=location_request_keyboard())
        await callback.answer()
        return

    rows = []
    used_radius = None
    for radius in (0.5, 1, 3, 5, 10, 20):
        rows = find_nearby_shops(
            float(user['lat']),
            float(user['lon']),
            shop_type=shop_type,
            radius_km=radius,
            include_closed=False,
        )
        if rows:
            used_radius = radius
            break

    if not rows:
        await callback.message.answer("Bu bo‘limda yaqin ochiq do‘kon topilmadi.")
        await callback.answer()
        return

    customer_temp[callback.from_user.id] = {"step": "shop_list", "shop_type": shop_type}
    intro = f"📍 {shop_type_name(shop_type)} bo‘yicha eng yaqin ochiq do‘konlar"
    if used_radius is not None:
        intro += f" (radius: {distance_text(float(used_radius))})"
    await callback.message.answer(intro)

    for item in rows[:12]:
        shop = item['shop']
        dist = distance_text(float(item['distance_km']))
        caption = (
            f"<b>{shop['name']}</b>\n"
            f"{shop_type_name(shop['shop_type'] or 'general')}\n"
            f"📍 {dist}\n"
            f"🟢 Ochiq"
        )
        markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Kirish", callback_data=f"openshop:{shop['id']}")]])
        image = (shop['image_url'] or '').strip()
        if image:
            try:
                await callback.message.answer_photo(image, caption=caption, reply_markup=markup)
                continue
            except Exception:
                pass
        await callback.message.answer(caption, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("openshop:"))
async def open_shop_customer(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.split(":",1)[1])
    await show_shop_categories(callback.message, shop_id)
    await callback.answer()


@router.callback_query(F.data.startswith("shopcat:"))
async def shop_category_callback(callback: CallbackQuery) -> None:
    _, shop_id_str, category = callback.data.split(":", 2)
    shop_id = int(shop_id_str)
    products = list_products_filtered(shop_id, None if category == 'all' else category)
    if not products:
        await callback.message.answer("Bu bo‘limda mahsulot topilmadi.")
        await callback.answer()
        return
    customer_temp[callback.from_user.id] = {"products": [int(p['id']) for p in products], "shop_id": shop_id, "category": category}
    await callback.message.answer(f"🛍 {category if category != 'all' else 'Hamma mahsulot'}", reply_markup=product_grid_keyboard(products, 0))
    await callback.answer()


@router.callback_query(F.data.startswith("prodsearch:"))
async def product_search_prompt(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.split(":",1)[1])
    customer_temp[callback.from_user.id] = {"step": "product_search", "shop_id": shop_id}
    await callback.message.answer("Mahsulot nomini yozing.")
    await callback.answer()


@router.callback_query(F.data.startswith("pview:"))
async def product_view_callback(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":",1)[1])
    await show_product_detail(callback, product_id)
    await callback.answer()


@router.callback_query(F.data.startswith("plist:"))
async def product_list_page_callback(callback: CallbackQuery) -> None:
    page = int(callback.data.split(":",1)[1])
    state = customer_temp.get(callback.from_user.id, {})
    ids = state.get("products", [])
    products = [get_product(int(pid)) for pid in ids]
    products = [p for p in products if p]
    await callback.message.edit_reply_markup(reply_markup=product_grid_keyboard(products, page))
    await callback.answer()


@router.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery) -> None:
    await callback.answer()


# =========================
# TEXT ROUTER / STATES
# =========================

@router.message()
async def text_router(message: Message) -> None:
    user_id = message.from_user.id
    text = (message.text or "").strip()

    if not is_active_user(user_id):
        await message.answer("⛔ Siz bloklangansiz.")
        return

    if text == "⬅️ Bekor qilish":
        seller_temp.pop(user_id, None)
        customer_temp.pop(user_id, None)
        review_temp.pop(user_id, None)
        cart_flow_temp.pop(user_id, None)
        await message.answer("Bekor qilindi.", reply_markup=main_keyboard(user_id))
        return


    if user_id in cart_flow_temp:
        state = cart_flow_temp[user_id]
        product = get_product(int(state["product_id"]))
        if not product:
            cart_flow_temp.pop(user_id, None)
            await message.answer("Mahsulot topilmadi.", reply_markup=main_keyboard(user_id))
            return

        try:
            raw = float(text.replace(",", ".").replace(" ", ""))
        except Exception:
            await message.answer("Faqat son kiriting. Masalan: 100, 0.5, 20000")
            return

        if state["mode"] == "qty":
            qty = normalize_qty_for_unit(raw, product["unit"])
            ok, msg = await _safe_add_to_cart(user_id, int(product["id"]), qty)
            cart_flow_temp.pop(user_id, None)
            await message.answer(msg, reply_markup=main_keyboard(user_id))
            return

        if state["mode"] == "sum":
            qty = calculate_qty_by_amount(int(product["id"]), raw)
            if qty <= 0:
                await message.answer("Bu summa uchun hisoblab bo‘lmadi.")
                return
            ok, msg = await _safe_add_to_cart(user_id, int(product["id"]), qty)
            cart_flow_temp.pop(user_id, None)
            await message.answer(
                f"{msg}\n💵 {money(raw)} so‘mga taxminan {qty} {product['unit']} tushdi.",
                reply_markup=main_keyboard(user_id),
            )
            return

    if user_id in seller_temp:
        state = seller_temp[user_id]
        step = state.get("step")

        if step == "phone":
            state["phone"] = text
            state["step"] = "shop_name_request"
            await message.answer("Do‘kon nomini yozing.")
            return

        if step == "shop_name_request":
            create_seller_request(user_id, message.from_user.full_name, state["phone"], text)
            saved_phone = state["phone"]
            seller_temp.pop(user_id, None)
            await message.answer("✅ So‘rovingiz yuborildi. King admin tasdiqlaydi.", reply_markup=main_keyboard(user_id))
            try:
                await bot.send_message(
                    KING_ADMIN_ID,
                    f"Yangi seller so‘rovi\nID: {user_id}\nIsm: {message.from_user.full_name}\nTelefon: {saved_phone}\nDo‘kon: {text}"
                )
            except Exception:
                pass
            return

        if step == "announce_sellers":
            target_ids = get_approved_seller_ids()
            sent, failed = await send_announcement(target_ids, text)
            seller_temp.pop(user_id, None)
            await message.answer(
                f"✅ Sellerlar uchun e’lon yuborildi.\nYuborildi: {sent} ta\nXato: {failed} ta",
                reply_markup=king_keyboard(),
            )
            return

        if step == "announce_all":
            target_ids = get_active_user_ids()
            sent, failed = await send_announcement(target_ids, text)
            seller_temp.pop(user_id, None)
            await message.answer(
                f"✅ Umumiy e’lon yuborildi.\nYuborildi: {sent} ta\nXato: {failed} ta",
                reply_markup=king_keyboard(),
            )
            return

        if step == "block_user":
            try:
                block_user(int(text))
                await message.answer("✅ Bloklandi.", reply_markup=king_keyboard())
            except Exception:
                await message.answer("ID xato.")
            seller_temp.pop(user_id, None)
            return

        if step == "unblock_user":
            try:
                target_id = int(text)
                unblock_user(target_id)
                grant_seller_access(target_id)
                await message.answer("✅ Foydalanuvchiga sotuvchi ruxsati berildi.", reply_markup=king_keyboard())
                try:
                    await bot.send_message(
                        target_id,
                        "✅ Sizga sotuvchi panel ochildi. /start bosing va keyin 🏪 Seller panel ga kiring."
                    )
                except Exception:
                    pass
            except Exception:
                await message.answer("ID xato.")
            seller_temp.pop(user_id, None)
            return

        if step == "shop_name":
            state["name"] = text
            state["step"] = "shop_address"
            await message.answer("Do‘kon manzilini yozing.")
            return

        if step == "shop_address":
            state["address"] = text
            state["step"] = "shop_type"
            await message.answer("Do‘kon turini yozing: grocery / cafe / restaurant / burger / household / pharmacy / general")
            return

        if step == "shop_type":
            state["shop_type"] = text.lower()
            create_or_update_shop(user_id, state["name"], state["address"])
            set_shop_type(user_id, state["shop_type"])
            state["step"] = "shop_location"
            await message.answer("Endi do‘kon lokatsiyasini yuboring.", reply_markup=location_request_keyboard())
            return

        if step == "shop_category":
            shop = get_shop_by_owner(user_id)
            if not shop:
                await message.answer("Avval do‘kon sozlang.")
            else:
                create_shop_category(int(shop['id']), text)
                await message.answer("✅ Bo‘lim qo‘shildi.", reply_markup=seller_keyboard())
            seller_temp.pop(user_id, None)
            return

        if step == "offline_sale_amount":
            try:
                amount = float(text.replace(' ', '').replace(',', '.'))
            except ValueError:
                await message.answer("Summani son bilan yozing.")
                return
            state['amount'] = amount
            state['step'] = 'offline_sale_note'
            await message.answer("Izoh yozing yoki skip deb yuboring.")
            return

        if step == "offline_sale_note":
            shop = get_shop_by_owner(user_id)
            if not shop:
                await message.answer("Do‘kon topilmadi.")
            else:
                add_offline_sale(int(shop['id']), float(state['amount']), '' if text.lower() == 'skip' else text)
                await message.answer("✅ Offline savdo saqlandi.", reply_markup=seller_keyboard())
            seller_temp.pop(user_id, None)
            return

        if step == "product_name":
            state["product_name"] = text
            state["step"] = "product_category"
            await message.answer("Kategoriya yozing. Masalan: Sabzavot")
            return

        if step == "product_category":
            state["category"] = text
            state["step"] = "product_unit"
            await message.answer("Birlik yozing. Masalan: kg / dona / g")
            return

        if step == "product_unit":
            state["unit"] = text
            state["step"] = "product_price"
            await message.answer("Narx yozing. Masalan: 15000")
            return

        if step == "product_price":
            try:
                state["price"] = float(text)
            except ValueError:
                await message.answer("Narx faqat son bo‘lsin.")
                return
            state["step"] = "product_stock"
            await message.answer("Stock miqdori yozing. Masalan: 100")
            return

        if step == "product_stock":
            try:
                state["stock_qty"] = float(text)
            except ValueError:
                await message.answer("Stock son bo‘lsin.")
                return
            state["step"] = "product_image"
            await message.answer("Endi mahsulot rasmini yuboring. Agar rasm kerak bo‘lmasa: skip deb yozing")
            return

        if step == "product_image":
            if text.lower() == "skip":
                shop = get_shop_by_owner(user_id)
                add_product(
                    int(shop["id"]),
                    state["product_name"],
                    state["category"],
                    state["unit"],
                    state["price"],
                    state["stock_qty"],
                    "",
                )
                create_shop_category(int(shop['id']), state['category'])
                seller_temp.pop(user_id, None)
                await message.answer("✅ Mahsulot qo‘shildi.", reply_markup=seller_keyboard())
                return
            await message.answer("Rasm yuboring yoki skip deb yozing.")
            return

    if user_id in customer_temp:
        state = customer_temp[user_id]
        step = state.get("step")

        if step == "shop_search":
            user = get_user(user_id)
            if not user or user['lat'] is None or user['lon'] is None:
                await message.answer("Avval lokatsiya yuboring.")
                customer_temp.pop(user_id, None)
                return
            rows = find_nearby_shops(float(user['lat']), float(user['lon']), query=text, radius_km=20, include_closed=False)
            customer_temp.pop(user_id, None)
            if not rows:
                await message.answer("Do‘kon topilmadi.")
                return
            for item in rows[:10]:
                shop = item['shop']
                caption = (
                    f"<b>{shop['name']}</b>\n"
                    f"{distance_text(float(item['distance_km']))} | {'🟢 Ochiq' if int(shop['is_open']) else '🔴 Yopiq'}"
                )
                await message.answer(caption, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Kirish", callback_data=f"openshop:{shop['id']}")]]))
            return

        if step == "product_search":
            shop_id = int(state['shop_id'])
            products = list_products_filtered(shop_id, query=text)
            customer_temp.pop(user_id, None)
            if not products:
                await message.answer("Mahsulot topilmadi.")
                return
            customer_temp[user_id] = {"products": [int(p['id']) for p in products], "shop_id": shop_id, "query": text}
            await message.answer(f"🔎 Natija: {text}", reply_markup=product_grid_keyboard(products, 0))
            return

        if step == "name":
            state["name"] = text
            state["step"] = "phone"
            await message.answer("Telefon raqamingizni yuboring yoki yozing.", reply_markup=phone_keyboard())
            return

        if step == "phone":
            state["phone"] = text
            await finalize_customer_order(
                message,
                user_id,
                state["name"],
                text,
                state.get("note", ""),
            )
            return

        if step in {"awaiting_checkout_location", "awaiting_buy_location"}:
            await message.answer("📍 Lokatsiyani tugma orqali yuboring.", reply_markup=location_request_keyboard())
            return

    shop_by_code = get_shop_by_code(text)
    if shop_by_code:
        set_preferred_shop(user_id, int(shop_by_code["id"]))
        await message.answer(f"✅ Endi siz {shop_by_code['name']} do‘konidan xarid qilasiz.")
        return

    await message.answer("Buyruq tanlang yoki /start bosing.", reply_markup=main_keyboard(user_id))
