import math
import sqlite3
from contextlib import closing
from typing import Any

from config import DATABASE_PATH, KING_ADMIN_ID


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn





def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    return {str(row[1]) for row in cur.fetchall()}


def _ensure_schema_updates(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()

    shop_cols = _table_columns(conn, 'shops')
    if 'shop_type' not in shop_cols:
        cur.execute("ALTER TABLE shops ADD COLUMN shop_type TEXT DEFAULT 'general'")
    if 'image_url' not in shop_cols:
        cur.execute("ALTER TABLE shops ADD COLUMN image_url TEXT DEFAULT ''")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS shop_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(shop_id, name)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS offline_sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            body TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            link_url TEXT DEFAULT '',
            placement TEXT DEFAULT 'buyer_top',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS seller_notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_seller_id INTEGER,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            notice_type TEXT DEFAULT 'info',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def init_db() -> None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                full_name TEXT,
                phone TEXT,
                role TEXT DEFAULT 'customer',
                is_active INTEGER DEFAULT 1,
                seller_status TEXT DEFAULT 'none',
                preferred_shop_id INTEGER,
                lat REAL,
                lon REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS shops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER UNIQUE,
                code TEXT UNIQUE,
                name TEXT,
                address TEXT,
                lat REAL,
                lon REAL,
                is_open INTEGER DEFAULT 1,
                rating REAL DEFAULT 5.0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_id INTEGER,
                name TEXT,
                category TEXT,
                unit TEXT,
                price REAL,
                stock_qty REAL DEFAULT 9999,
                image_url TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                product_id INTEGER,
                qty REAL,
                amount REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                shop_id INTEGER,
                status TEXT DEFAULT 'new',
                customer_name TEXT,
                customer_phone TEXT,
                address_text TEXT,
                lat REAL,
                lon REAL,
                total_amount REAL DEFAULT 0,
                note TEXT,
                courier_name TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                product_id INTEGER,
                product_name TEXT,
                qty REAL,
                unit TEXT,
                price REAL,
                amount REAL
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER UNIQUE,
                customer_id INTEGER,
                shop_id INTEGER,
                product_score INTEGER,
                speed_score INTEGER,
                courier_score INTEGER,
                comment TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS seller_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER,
                full_name TEXT,
                phone TEXT,
                shop_name TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cur.execute(
            """
            INSERT OR IGNORE INTO users (
                telegram_id, full_name, role, is_active, seller_status
            ) VALUES (?, ?, 'king', 1, 'approved')
            """,
            (KING_ADMIN_ID, 'King Admin'),
        )

        _ensure_schema_updates(conn)
        conn.commit()

    _ensure_seed_content()


# =========================
# USER FUNCTIONS
# =========================

def upsert_user(telegram_id: int, full_name: str, role: str = 'customer') -> None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT telegram_id, role FROM users WHERE telegram_id = ?",
            (telegram_id,)
        )
        row = cur.fetchone()

        if row:
            if row['role'] == 'customer' and role != 'customer':
                cur.execute(
                    "UPDATE users SET full_name = ?, role = ? WHERE telegram_id = ?",
                    (full_name, role, telegram_id),
                )
            else:
                cur.execute(
                    "UPDATE users SET full_name = ? WHERE telegram_id = ?",
                    (full_name, telegram_id),
                )
        else:
            cur.execute(
                "INSERT INTO users (telegram_id, full_name, role) VALUES (?, ?, ?)",
                (telegram_id, full_name, role),
            )

        conn.commit()


def get_user(telegram_id: int) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        return cur.fetchone()


def get_user_role(telegram_id: int) -> str:
    user = get_user(telegram_id)
    return user['role'] if user else 'customer'


def is_user_active(telegram_id: int) -> bool:
    user = get_user(telegram_id)
    if not user:
        return True
    return bool(user['is_active'])


def is_seller(telegram_id: int) -> bool:
    user = get_user(telegram_id)
    if not user:
        return False
    return user['role'] == 'seller' and user['seller_status'] == 'approved'


def is_king_admin(telegram_id: int) -> bool:
    user = get_user(telegram_id)
    if not user:
        return telegram_id == KING_ADMIN_ID
    return user['role'] == 'king' or telegram_id == KING_ADMIN_ID


def save_customer_phone(telegram_id: int, phone: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE users SET phone = ? WHERE telegram_id = ?",
            (phone, telegram_id),
        )
        conn.commit()


def save_customer_location(telegram_id: int, lat: float, lon: float) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE users SET lat = ?, lon = ? WHERE telegram_id = ?",
            (lat, lon, telegram_id),
        )
        conn.commit()


def block_user(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE users SET is_active = 0 WHERE telegram_id = ?",
            (telegram_id,),
        )
        conn.commit()


def unblock_user(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE users SET is_active = 1 WHERE telegram_id = ?",
            (telegram_id,),
        )
        conn.commit()


def grant_seller_access(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, full_name, role, is_active, seller_status)
            VALUES (?, ?, 'seller', 1, 'approved')
            ON CONFLICT(telegram_id) DO UPDATE SET
                role = 'seller',
                is_active = 1,
                seller_status = 'approved'
            """,
            (telegram_id, f"Seller {telegram_id}"),
        )
        conn.commit()


def revoke_seller_access(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            UPDATE users
            SET role = 'customer', seller_status = 'none'
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        conn.commit()


def get_active_user_ids() -> list[int]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT telegram_id FROM users WHERE is_active = 1 ORDER BY created_at DESC")
        return [int(row['telegram_id']) for row in cur.fetchall()]


def get_approved_seller_ids() -> list[int]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT telegram_id
            FROM users
            WHERE is_active = 1 AND role = 'seller' AND seller_status = 'approved'
            ORDER BY created_at DESC
            """
        )
        return [int(row['telegram_id']) for row in cur.fetchall()]


def get_all_users() -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM users ORDER BY created_at DESC")
        return cur.fetchall()


def get_users_count() -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS total FROM users")
        row = cur.fetchone()
        return int(row['total']) if row else 0


def get_sellers_count() -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) AS total
            FROM users
            WHERE role = 'seller' AND seller_status = 'approved'
            """
        )
        row = cur.fetchone()
        return int(row['total']) if row else 0


def get_orders_count() -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS total FROM orders")
        row = cur.fetchone()
        return int(row['total']) if row else 0


# =========================
# SELLER REQUESTS
# =========================

def create_seller_request(telegram_id: int, full_name: str, phone: str, shop_name: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            INSERT INTO seller_requests (telegram_id, full_name, phone, shop_name)
            VALUES (?, ?, ?, ?)
            """,
            (telegram_id, full_name, phone, shop_name),
        )
        conn.execute(
            """
            UPDATE users
            SET seller_status = 'pending', phone = ?, role = 'seller'
            WHERE telegram_id = ?
            """,
            (phone, telegram_id),
        )
        conn.commit()


def pending_seller_requests() -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM seller_requests ORDER BY id DESC")
        return cur.fetchall()


def approve_seller(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            UPDATE users
            SET seller_status = 'approved', is_active = 1, role = 'seller'
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        conn.commit()


def reject_seller_request(telegram_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            UPDATE users
            SET seller_status = 'none', role = 'customer'
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        conn.execute(
            "DELETE FROM seller_requests WHERE telegram_id = ?",
            (telegram_id,),
        )
        conn.commit()


# =========================
# SHOP FUNCTIONS
# =========================

def create_or_update_shop(
    owner_id: int,
    name: str,
    address: str,
    lat: float | None = None,
    lon: float | None = None
) -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        code = f"M{str(owner_id)[-4:]}"
        cur.execute("SELECT id FROM shops WHERE owner_id = ?", (owner_id,))
        row = cur.fetchone()

        if row:
            cur.execute(
                """
                UPDATE shops
                SET name = ?, address = ?, lat = COALESCE(?, lat), lon = COALESCE(?, lon), code = ?
                WHERE owner_id = ?
                """,
                (name, address, lat, lon, code, owner_id),
            )
            shop_id = row['id']
        else:
            cur.execute(
                """
                INSERT INTO shops (owner_id, code, name, address, lat, lon)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (owner_id, code, name, address, lat, lon),
            )
            shop_id = cur.lastrowid

        conn.commit()
        return int(shop_id)


def set_shop_location(owner_id: int, lat: float, lon: float) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE shops SET lat = ?, lon = ? WHERE owner_id = ?",
            (lat, lon, owner_id),
        )
        conn.commit()


def get_shop_by_owner(owner_id: int) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM shops WHERE owner_id = ?", (owner_id,))
        return cur.fetchone()


def get_or_create_shop_for_seller(owner_id: int, shop_name: str | None = None) -> int:
    shop = get_shop_by_owner(owner_id)
    if shop:
        return int(shop['id'])

    default_name = shop_name or f"Do'kon {owner_id}"
    return create_or_update_shop(owner_id, default_name, "Manzil kiritilmagan")


def list_shops() -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM shops WHERE is_open = 1 ORDER BY rating DESC, id ASC"
        )
        return cur.fetchall()


def get_shop_by_id(shop_id: int) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM shops WHERE id = ?", (shop_id,))
        return cur.fetchone()


def get_shop_by_code(code: str) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM shops WHERE code = ?", (code.upper(),))
        return cur.fetchone()


def set_shop_open_status(shop_id: int, is_open: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE shops SET is_open = ? WHERE id = ?",
            (is_open, shop_id),
        )
        conn.commit()


# =========================
# PRODUCT FUNCTIONS
# =========================

def add_product(
    shop_id: int,
    name: str,
    category: str,
    unit: str,
    price: float,
    stock_qty: float,
    image_url: str = ''
) -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO products (shop_id, name, category, unit, price, stock_qty, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (shop_id, name, category, unit, price, stock_qty, image_url),
        )
        conn.commit()
        return int(cur.lastrowid)


def update_product(
    product_id: int,
    shop_id: int,
    name: str,
    category: str,
    unit: str,
    price: float,
    stock_qty: float,
    image_url: str = ''
) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            UPDATE products
            SET name = ?, category = ?, unit = ?, price = ?, stock_qty = ?, image_url = ?
            WHERE id = ? AND shop_id = ?
            """,
            (name, category, unit, price, stock_qty, image_url, product_id, shop_id),
        )
        conn.commit()


def list_products(shop_id: int) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM products
            WHERE shop_id = ? AND is_active = 1
            ORDER BY id DESC
            """,
            (shop_id,),
        )
        return cur.fetchall()


def all_active_products(shop_id: int | None = None) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        if shop_id is not None:
            cur.execute(
                """
                SELECT * FROM products
                WHERE is_active = 1 AND shop_id = ?
                ORDER BY category, name
                """,
                (shop_id,),
            )
        else:
            cur.execute(
                """
                SELECT * FROM products
                WHERE is_active = 1
                ORDER BY category, name
                """
            )
        return cur.fetchall()


def get_product(product_id: int) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        return cur.fetchone()


def search_products(query: str, shop_id: int | None = None) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        like_q = f"%{query.strip()}%"
        if shop_id is not None:
            cur.execute(
                """
                SELECT * FROM products
                WHERE is_active = 1
                  AND shop_id = ?
                  AND (name LIKE ? OR category LIKE ?)
                ORDER BY name ASC
                """,
                (shop_id, like_q, like_q),
            )
        else:
            cur.execute(
                """
                SELECT * FROM products
                WHERE is_active = 1
                  AND (name LIKE ? OR category LIKE ?)
                ORDER BY name ASC
                """,
                (like_q, like_q),
            )
        return cur.fetchall()


def delete_product(product_id: int, shop_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE products SET is_active = 0 WHERE id = ? AND shop_id = ?",
            (product_id, shop_id),
        )
        conn.commit()


def seller_products_count(shop_id: int) -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) AS total
            FROM products
            WHERE shop_id = ? AND is_active = 1
            """,
            (shop_id,),
        )
        row = cur.fetchone()
        return int(row['total']) if row else 0


def normalize_qty_for_unit(qty: float, unit: str) -> float:
    unit = (unit or '').strip().lower()
    value = float(qty)

    if 'g' in unit and 'kg' not in unit:
        return round(value, 2)
    if 'kg' in unit:
        return round(value, 3)
    if 'dona' in unit or 'ta' in unit:
        return max(1, int(round(value)))
    return round(value, 3)


def calculate_qty_by_amount(product_id: int, amount_sum: float) -> float:
    product = get_product(product_id)
    if not product:
        return 0.0

    price = float(product['price'])
    if price <= 0 or amount_sum <= 0:
        return 0.0

    qty = amount_sum / price
    return normalize_qty_for_unit(qty, product['unit'])


# =========================
# CART FUNCTIONS
# =========================

def add_to_cart(customer_id: int, product_id: int, qty: float) -> None:
    product = get_product(product_id)
    if not product:
        return

    if float(qty) <= 0:
        return

    amount = qty * float(product['price'])

    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, qty FROM cart_items
            WHERE customer_id = ? AND product_id = ?
            """,
            (customer_id, product_id),
        )
        row = cur.fetchone()

        if row:
            new_qty = float(row['qty']) + qty
            new_amount = new_qty * float(product['price'])
            cur.execute(
                "UPDATE cart_items SET qty = ?, amount = ? WHERE id = ?",
                (new_qty, new_amount, row['id']),
            )
        else:
            cur.execute(
                """
                INSERT INTO cart_items (customer_id, product_id, qty, amount)
                VALUES (?, ?, ?, ?)
                """,
                (customer_id, product_id, qty, amount),
            )

        conn.commit()


def update_cart_item_qty(customer_id: int, product_id: int, qty: float) -> None:
    if qty <= 0:
        remove_cart_item(customer_id, product_id)
        return

    product = get_product(product_id)
    if not product:
        return

    amount = qty * float(product['price'])

    with closing(get_conn()) as conn:
        conn.execute(
            """
            UPDATE cart_items
            SET qty = ?, amount = ?
            WHERE customer_id = ? AND product_id = ?
            """,
            (qty, amount, customer_id, product_id),
        )
        conn.commit()


def get_cart(customer_id: int) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT ci.*, p.name, p.unit, p.price, p.shop_id
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.customer_id = ? AND p.is_active = 1
            ORDER BY ci.id ASC
            """,
            (customer_id,),
        )
        return cur.fetchall()


def cart_total(customer_id: int) -> float:
    rows = get_cart(customer_id)
    return round(sum(float(row['amount']) for row in rows), 2)


def clear_cart(customer_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute("DELETE FROM cart_items WHERE customer_id = ?", (customer_id,))
        conn.commit()


def remove_cart_item(customer_id: int, product_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            DELETE FROM cart_items
            WHERE customer_id = ? AND product_id = ?
            """,
            (customer_id, product_id),
        )
        conn.commit()


# =========================
# ORDER FUNCTIONS
# =========================

def create_order(
    customer_id: int,
    customer_name: str,
    customer_phone: str,
    address_text: str,
    lat: float | None,
    lon: float | None,
    note: str = ''
) -> int | None:
    cart = get_cart(customer_id)
    if not cart:
        return None

    shop_id = int(cart[0]['shop_id'])
    total = cart_total(customer_id)

    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO orders (
                customer_id, shop_id, customer_name, customer_phone,
                address_text, lat, lon, total_amount, note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                shop_id,
                customer_name,
                customer_phone,
                address_text,
                lat,
                lon,
                total,
                note,
            ),
        )
        order_id = int(cur.lastrowid)

        for item in cart:
            cur.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, product_name, qty, unit, price, amount
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item['product_id'],
                    item['name'],
                    item['qty'],
                    item['unit'],
                    item['price'],
                    item['amount'],
                ),
            )

        cur.execute("DELETE FROM cart_items WHERE customer_id = ?", (customer_id,))
        conn.commit()
        return order_id


def get_order(order_id: int) -> sqlite3.Row | None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        return cur.fetchone()


def get_order_items(order_id: int) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (order_id,),
        )
        return cur.fetchall()


def list_shop_orders(shop_id: int) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM orders WHERE shop_id = ? ORDER BY id DESC",
            (shop_id,),
        )
        return cur.fetchall()


def list_customer_orders(customer_id: int) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM orders WHERE customer_id = ? ORDER BY id DESC",
            (customer_id,),
        )
        return cur.fetchall()


def list_orders_by_status(shop_id: int, status: str) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM orders
            WHERE shop_id = ? AND status = ?
            ORDER BY id DESC
            """,
            (shop_id, status),
        )
        return cur.fetchall()


def update_order_status(order_id: int, status: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (status, order_id),
        )
        conn.commit()



def seller_order_stats(shop_id: int) -> dict[str, int]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        statuses = ['new', 'accepted', 'packed', 'on_the_way', 'delivered', 'cancelled']
        result = {}

        for status in statuses:
            cur.execute(
                """
                SELECT COUNT(*) AS total
                FROM orders
                WHERE shop_id = ? AND status = ?
                """,
                (shop_id, status),
            )
            row = cur.fetchone()
            result[status] = int(row['total']) if row else 0

        return result



def format_order_items(order_id: int) -> str:
    items = get_order_items(order_id)
    lines = []

    for item in items:
        lines.append(
            f"- {item['product_name']} | {item['qty']} {item['unit']} x {item['price']} = {item['amount']}"
        )

    return "\n".join(lines)


# =========================
# REVIEW FUNCTIONS
# =========================

def add_review(
    order_id: int,
    customer_id: int,
    shop_id: int,
    product_score: int,
    speed_score: int,
    courier_score: int,
    comment: str
) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO reviews (
                order_id, customer_id, shop_id,
                product_score, speed_score, courier_score, comment
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                customer_id,
                shop_id,
                product_score,
                speed_score,
                courier_score,
                comment,
            ),
        )

        cur = conn.cursor()
        cur.execute(
            """
            SELECT AVG((product_score + speed_score + courier_score) / 3.0) AS avg_rating
            FROM reviews
            WHERE shop_id = ?
            """,
            (shop_id,),
        )
        avg_rating = cur.fetchone()['avg_rating'] or 5.0

        conn.execute(
            "UPDATE shops SET rating = ? WHERE id = ?",
            (round(float(avg_rating), 2), shop_id),
        )
        conn.commit()


# =========================
# GEO / NEAREST SHOP
# =========================

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def nearest_shop(lat: float, lon: float) -> sqlite3.Row | None:
    shops = list_shops()
    best: tuple[Any, Any] | None = None

    for shop in shops:
        if shop['lat'] is None or shop['lon'] is None:
            continue

        dist = haversine_km(lat, lon, float(shop['lat']), float(shop['lon']))
        score = (dist, -float(shop['rating']), int(shop['id']))

        if best is None or score < best[0]:
            best = (score, shop)

    return best[1] if best else (shops[0] if shops else None)


def set_preferred_shop(customer_id: int, shop_id: int | None) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE users SET preferred_shop_id = ? WHERE telegram_id = ?",
            (shop_id, customer_id),
        )
        conn.commit()


# =========================
# REVIEW / QUALITY STATS HELPERS
# =========================

def get_shop_review_summary(shop_id: int) -> dict[str, float | int]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                COUNT(*) AS total_reviews,
                AVG(product_score) AS product_avg,
                AVG(speed_score) AS speed_avg,
                AVG(courier_score) AS courier_avg
            FROM reviews
            WHERE shop_id = ?
            """,
            (shop_id,),
        )
        row = cur.fetchone()
        return {
            "total_reviews": int(row["total_reviews"] or 0),
            "product_avg": round(float(row["product_avg"] or 0), 2),
            "speed_avg": round(float(row["speed_avg"] or 0), 2),
            "courier_avg": round(float(row["courier_avg"] or 0), 2),
        }


def list_low_rated_shops(limit: int = 10, threshold: float = 3.5) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                s.id,
                s.name,
                s.code,
                s.owner_id,
                ROUND(AVG(r.product_score), 2) AS product_avg,
                ROUND(AVG(r.speed_score), 2) AS speed_avg,
                ROUND(AVG(r.courier_score), 2) AS courier_avg,
                COUNT(r.id) AS total_reviews
            FROM shops s
            LEFT JOIN reviews r ON r.shop_id = s.id
            GROUP BY s.id, s.name, s.code, s.owner_id
            HAVING total_reviews > 0
               AND (
                    COALESCE(product_avg, 0) < ?
                 OR COALESCE(speed_avg, 0) < ?
                 OR COALESCE(courier_avg, 0) < ?
               )
            ORDER BY
                COALESCE(product_avg, 5) ASC,
                COALESCE(courier_avg, 5) ASC,
                COALESCE(speed_avg, 5) ASC,
                total_reviews DESC
            LIMIT ?
            """,
            (threshold, threshold, threshold, limit),
        )
        return cur.fetchall()


def can_customer_review_order(order_id: int, customer_id: int) -> bool:
    order = get_order(order_id)
    if not order:
        return False
    return int(order["customer_id"]) == int(customer_id) and order["status"] == "delivered"



def list_shops_all(include_closed: bool = True) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        if include_closed:
            cur.execute("SELECT * FROM shops ORDER BY is_open DESC, rating DESC, id ASC")
        else:
            cur.execute("SELECT * FROM shops WHERE is_open = 1 ORDER BY rating DESC, id ASC")
        return cur.fetchall()


def update_shop_profile(owner_id: int, name: str, address: str, shop_type: str = 'general', image_url: str = '') -> int:
    shop_id = create_or_update_shop(owner_id, name, address)
    with closing(get_conn()) as conn:
        conn.execute(
            "UPDATE shops SET shop_type = ?, image_url = COALESCE(NULLIF(?, ''), image_url) WHERE owner_id = ?",
            (shop_type, image_url, owner_id),
        )
        conn.commit()
    return shop_id


def set_shop_open_status(shop_id: int, is_open: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute("UPDATE shops SET is_open = ? WHERE id = ?", (is_open, shop_id))
        conn.commit()


def set_shop_image(owner_id: int, image_url: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute("UPDATE shops SET image_url = ? WHERE owner_id = ?", (image_url, owner_id))
        conn.commit()


def set_shop_type(owner_id: int, shop_type: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute("UPDATE shops SET shop_type = ? WHERE owner_id = ?", (shop_type, owner_id))
        conn.commit()


def create_shop_category(shop_id: int, name: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO shop_categories (shop_id, name) VALUES (?, ?)",
            (shop_id, name.strip()),
        )
        conn.commit()


def list_shop_categories(shop_id: int) -> list[str]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT name FROM shop_categories WHERE shop_id = ? ORDER BY name COLLATE NOCASE ASC",
            (shop_id,),
        )
        names = [str(r['name']) for r in cur.fetchall()]
        cur.execute(
            "SELECT DISTINCT category AS name FROM products WHERE shop_id = ? AND is_active = 1 AND COALESCE(category,'') <> '' ORDER BY category COLLATE NOCASE ASC",
            (shop_id,),
        )
        names.extend(str(r['name']) for r in cur.fetchall())
    dedup=[]
    seen=set()
    for n in names:
        key=n.strip().lower()
        if key and key not in seen:
            seen.add(key)
            dedup.append(n.strip())
    return dedup


def list_products_filtered(shop_id: int, category: str | None = None, query: str | None = None) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        sql = "SELECT * FROM products WHERE shop_id = ? AND is_active = 1"
        params: list[Any] = [shop_id]
        if category:
            sql += " AND lower(category) = lower(?)"
            params.append(category)
        if query:
            sql += " AND lower(name) LIKE ?"
            params.append(f"%{query.lower()}%")
        sql += " ORDER BY name COLLATE NOCASE ASC"
        cur.execute(sql, params)
        return cur.fetchall()


def find_nearby_shops(lat: float, lon: float, shop_type: str | None = None, radius_km: float | None = None, query: str | None = None, include_closed: bool = False) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for shop in list_shops_all(include_closed=include_closed):
        if shop['lat'] is None or shop['lon'] is None:
            continue
        if not include_closed and not int(shop['is_open']):
            continue
        if shop_type and (shop['shop_type'] or 'general').lower() != shop_type.lower():
            continue
        if query and query.lower() not in (shop['name'] or '').lower():
            continue
        dist = haversine_km(lat, lon, float(shop['lat']), float(shop['lon']))
        if radius_km is not None and dist > radius_km:
            continue
        result.append({'shop': shop, 'distance_km': dist})
    result.sort(key=lambda x: (x['distance_km'], 0 if int(x['shop']['is_open']) else 1, -float(x['shop']['rating']), int(x['shop']['id'])))
    return result


def add_offline_sale(shop_id: int, amount: float, note: str = '') -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            "INSERT INTO offline_sales (shop_id, amount, note) VALUES (?, ?, ?)",
            (shop_id, amount, note),
        )
        conn.commit()


def offline_sales_total(shop_id: int) -> float:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(SUM(amount),0) AS total FROM offline_sales WHERE shop_id = ?", (shop_id,))
        row = cur.fetchone()
        return float(row['total']) if row else 0.0


def offline_sales_count(shop_id: int) -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS total FROM offline_sales WHERE shop_id = ?", (shop_id,))
        row = cur.fetchone()
        return int(row['total']) if row else 0

# =========================
# WEB APP / ADMIN HELPERS
# =========================

def _today_filter_sql(column: str = 'created_at') -> str:
    return f"date({column}, 'localtime') = date('now', 'localtime')"


def _month_filter_sql(column: str = 'created_at') -> str:
    return f"strftime('%Y-%m', {column}, 'localtime') = strftime('%Y-%m', 'now', 'localtime')"


def _sum_query(table: str, where_sql: str, params: tuple[Any, ...] = ()) -> float:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(f"SELECT COALESCE(SUM(total_amount),0) AS total FROM {table} WHERE {where_sql}", params)
        row = cur.fetchone()
        return float(row['total'] or 0)


def _ensure_seed_content() -> None:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS total FROM ads")
        total = int(cur.fetchone()['total'])
        if total == 0:
            cur.execute(
                """
                INSERT INTO ads (title, body, image_url, link_url, placement, is_active)
                VALUES (?, ?, ?, ?, 'buyer_top', 1)
                """,
                (
                    'OLBER reklama joyi',
                    'Bu yerga king paneldan doimiy banner, aksiya yoki reklama joylaysiz.',
                    '',
                    '',
                ),
            )
        conn.commit()


def create_ad(title: str, body: str = '', image_url: str = '', link_url: str = '', placement: str = 'buyer_top', is_active: int = 1) -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO ads (title, body, image_url, link_url, placement, is_active) VALUES (?, ?, ?, ?, ?, ?)",
            (title.strip(), body.strip(), image_url.strip(), link_url.strip(), placement.strip() or 'buyer_top', int(is_active)),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_ads() -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM ads ORDER BY is_active DESC, id DESC")
        return cur.fetchall()


def get_active_ads(placement: str = 'buyer_top') -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM ads WHERE is_active = 1 AND placement = ? ORDER BY id DESC",
            (placement,),
        )
        return cur.fetchall()


def toggle_ad(ad_id: int, is_active: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute("UPDATE ads SET is_active = ? WHERE id = ?", (int(is_active), ad_id))
        conn.commit()


def create_seller_notice(title: str, body: str, target_seller_id: int | None = None, notice_type: str = 'info') -> int:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO seller_notices (target_seller_id, title, body, notice_type) VALUES (?, ?, ?, ?)",
            (target_seller_id, title.strip(), body.strip(), notice_type.strip() or 'info'),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_seller_notices(seller_id: int, limit: int = 30) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM seller_notices
            WHERE target_seller_id IS NULL OR target_seller_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (seller_id, limit),
        )
        return cur.fetchall()


def get_king_latest_notices(limit: int = 20) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM seller_notices ORDER BY id DESC LIMIT ?", (limit,))
        return cur.fetchall()


def seller_dashboard_stats(shop_id: int) -> dict[str, Any]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            f"SELECT COUNT(*) AS total, COALESCE(SUM(total_amount),0) AS amount FROM orders WHERE shop_id = ? AND {_today_filter_sql()}",
            (shop_id,),
        )
        day_order = cur.fetchone()
        cur.execute(
            f"SELECT COUNT(*) AS total, COALESCE(SUM(total_amount),0) AS amount FROM orders WHERE shop_id = ? AND {_month_filter_sql()}",
            (shop_id,),
        )
        month_order = cur.fetchone()
        cur.execute(
            f"SELECT COUNT(*) AS total, COALESCE(SUM(amount),0) AS amount FROM offline_sales WHERE shop_id = ? AND {_today_filter_sql()}",
            (shop_id,),
        )
        day_off = cur.fetchone()
        cur.execute(
            f"SELECT COUNT(*) AS total, COALESCE(SUM(amount),0) AS amount FROM offline_sales WHERE shop_id = ? AND {_month_filter_sql()}",
            (shop_id,),
        )
        month_off = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS total FROM products WHERE shop_id = ? AND is_active = 1", (shop_id,))
        products_count = int(cur.fetchone()['total'])
        cur.execute("SELECT COUNT(*) AS total FROM orders WHERE shop_id = ? AND status = 'new'", (shop_id,))
        new_orders = int(cur.fetchone()['total'])

    today_total = float(day_order['amount'] or 0) + float(day_off['amount'] or 0)
    month_total = float(month_order['amount'] or 0) + float(month_off['amount'] or 0)
    return {
        'today_orders_count': int(day_order['total'] or 0),
        'today_orders_amount': float(day_order['amount'] or 0),
        'today_offline_count': int(day_off['total'] or 0),
        'today_offline_amount': float(day_off['amount'] or 0),
        'today_total_amount': today_total,
        'month_orders_count': int(month_order['total'] or 0),
        'month_orders_amount': float(month_order['amount'] or 0),
        'month_offline_count': int(month_off['total'] or 0),
        'month_offline_amount': float(month_off['amount'] or 0),
        'month_total_amount': month_total,
        'products_count': products_count,
        'new_orders_count': new_orders,
    }


def list_seller_orders_recent(shop_id: int, limit: int = 15) -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM orders WHERE shop_id = ? ORDER BY id DESC LIMIT ?",
            (shop_id, limit),
        )
        return cur.fetchall()


def list_king_sellers() -> list[sqlite3.Row]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                u.telegram_id,
                u.full_name,
                u.phone,
                u.is_active,
                u.seller_status,
                s.id AS shop_id,
                s.name AS shop_name,
                s.shop_type,
                s.is_open,
                s.rating,
                COALESCE((SELECT COUNT(*) FROM orders o WHERE o.shop_id = s.id), 0) AS orders_total,
                COALESCE((SELECT SUM(total_amount) FROM orders o WHERE o.shop_id = s.id), 0) AS orders_amount,
                COALESCE((SELECT SUM(amount) FROM offline_sales off WHERE off.shop_id = s.id), 0) AS offline_amount
            FROM users u
            LEFT JOIN shops s ON s.owner_id = u.telegram_id
            WHERE u.role = 'seller' AND u.seller_status = 'approved'
            ORDER BY u.is_active DESC, s.is_open DESC, u.telegram_id DESC
            """
        )
        return cur.fetchall()


def get_admin_overview() -> dict[str, Any]:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS total FROM users WHERE is_active = 1")
        users_total = int(cur.fetchone()['total'])
        cur.execute("SELECT COUNT(*) AS total FROM users WHERE role = 'seller' AND seller_status = 'approved'")
        sellers_total = int(cur.fetchone()['total'])
        cur.execute("SELECT COUNT(*) AS total FROM shops WHERE is_open = 1")
        open_shops = int(cur.fetchone()['total'])
        cur.execute("SELECT COUNT(*) AS total FROM orders")
        orders_total = int(cur.fetchone()['total'])
        cur.execute("SELECT COALESCE(SUM(total_amount),0) AS total FROM orders")
        orders_amount = float(cur.fetchone()['total'] or 0)
        cur.execute("SELECT COALESCE(SUM(amount),0) AS total FROM offline_sales")
        offline_amount = float(cur.fetchone()['total'] or 0)
        cur.execute(f"SELECT COUNT(*) AS total FROM orders WHERE {_today_filter_sql()}")
        today_orders = int(cur.fetchone()['total'])
        cur.execute(f"SELECT COALESCE(SUM(total_amount),0) AS total FROM orders WHERE {_today_filter_sql()}")
        today_orders_amount = float(cur.fetchone()['total'] or 0)

    return {
        'users_total': users_total,
        'sellers_total': sellers_total,
        'open_shops': open_shops,
        'orders_total': orders_total,
        'orders_amount': orders_amount,
        'offline_amount': offline_amount,
        'today_orders': today_orders,
        'today_orders_amount': today_orders_amount,
        'platform_total_amount': orders_amount + offline_amount,
    }
