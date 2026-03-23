from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.database import (
    add_offline_sale,
    add_to_cart,
    block_user,
    cart_total,
    clear_cart,
    create_ad,
    create_order,
    create_seller_notice,
    delete_product,
    find_nearby_shops,
    get_active_ads,
    get_admin_overview,
    get_cart,
    get_king_latest_notices,
    get_order,
    get_product,
    get_seller_notices,
    get_shop_by_id,
    get_shop_by_owner,
    get_user,
    is_king_admin,
    is_seller,
    list_ads,
    list_customer_orders,
    list_king_sellers,
    list_products,
    list_products_filtered,
    list_seller_orders_recent,
    list_shop_categories,
    remove_cart_item,
    save_customer_location,
    save_customer_phone,
    seller_dashboard_stats,
    set_shop_open_status,
    toggle_ad,
    unblock_user,
    update_order_status,
    update_shop_profile,
    upsert_user,
)

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title="OLBER Market Web", version="4.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class BootstrapPayload(BaseModel):
    telegram_id: int
    full_name: str = "Guest"
    lat: float | None = None
    lon: float | None = None


class BuyerCategoryPayload(BaseModel):
    telegram_id: int
    shop_type: str


class BuyerShopPayload(BaseModel):
    telegram_id: int
    shop_id: int
    category: str | None = None
    query: str | None = None


class CartPayload(BaseModel):
    telegram_id: int
    product_id: int
    qty: float = 1


class CheckoutPayload(BaseModel):
    telegram_id: int
    customer_name: str
    customer_phone: str
    address_text: str
    note: str = ""


class SellerBase(BaseModel):
    telegram_id: int


class OfflineSalePayload(BaseModel):
    telegram_id: int
    amount: float
    note: str = ""


class ShopProfilePayload(BaseModel):
    telegram_id: int
    name: str
    address: str
    shop_type: str = "general"
    image_url: str = ""


class OrderStatusPayload(BaseModel):
    telegram_id: int
    order_id: int
    status: str


class AdminBase(BaseModel):
    telegram_id: int


class AdPayload(BaseModel):
    telegram_id: int
    title: str
    body: str = ""
    image_url: str = ""
    link_url: str = ""
    placement: str = "buyer_top"
    is_active: int = 1


class ToggleAdPayload(BaseModel):
    telegram_id: int
    ad_id: int
    is_active: int


class NoticePayload(BaseModel):
    telegram_id: int
    title: str
    body: str
    target_seller_id: int | None = None
    notice_type: str = "info"


class UserActionPayload(BaseModel):
    telegram_id: int
    target_user_id: int


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(BASE_DIR / "templates" / "index.html"))


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "app": "OLBER Market Web", "version": "4.0.0"}


def _require_user(telegram_id: int) -> Any:
    user = get_user(telegram_id)
    if not user:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")
    return user


def _require_seller(telegram_id: int) -> Any:
    if not is_seller(telegram_id):
        raise HTTPException(status_code=403, detail="Seller huquqi kerak")
    shop = get_shop_by_owner(telegram_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Do'kon topilmadi")
    return shop


def _require_admin(telegram_id: int) -> None:
    if not is_king_admin(telegram_id):
        raise HTTPException(status_code=403, detail="King admin huquqi kerak")


@app.post("/api/bootstrap")
def api_bootstrap(payload: BootstrapPayload) -> dict[str, Any]:
    upsert_user(payload.telegram_id, payload.full_name)
    user = get_user(payload.telegram_id)
    if payload.lat is not None and payload.lon is not None:
        save_customer_location(payload.telegram_id, payload.lat, payload.lon)
        user = get_user(payload.telegram_id)

    role = "buyer"
    if is_king_admin(payload.telegram_id):
        role = "king"
    elif is_seller(payload.telegram_id):
        role = "seller"

    ads = [dict(row) for row in get_active_ads("buyer_top")]
    seller_notice_count = len(get_seller_notices(payload.telegram_id)) if is_seller(payload.telegram_id) else 0

    return {
        "ok": True,
        "role": role,
        "user": dict(user) if user else None,
        "ads": ads,
        "seller_notice_count": seller_notice_count,
        "categories": [
            {"key": "grocery", "title": "Oziq-ovqat", "emoji": "🛍"},
            {"key": "pharmacy", "title": "Apteka", "emoji": "💊"},
            {"key": "construction", "title": "Qurilish mollari", "emoji": "🧱"},
            {"key": "electronics", "title": "Elektronika", "emoji": "📱"},
            {"key": "general", "title": "Aralash do'kon", "emoji": "🏪"},
        ],
    }


@app.post("/api/buyer/shops")
def api_buyer_shops(payload: BuyerCategoryPayload) -> dict[str, Any]:
    user = _require_user(payload.telegram_id)
    if user["lat"] is None or user["lon"] is None:
        return {"ok": False, "requires_location": True, "message": "Xarid uchun lokatsiya kerak"}

    radii = [2, 5, 10, 20, 35]
    found: list[dict[str, Any]] = []
    used_radius = radii[-1]
    for radius in radii:
        found = find_nearby_shops(float(user["lat"]), float(user["lon"]), shop_type=payload.shop_type, radius_km=radius)
        if found:
            used_radius = radius
            break
    shops = []
    for item in found:
        shop = dict(item["shop"])
        shops.append({
            **shop,
            "distance_km": round(float(item["distance_km"]), 2),
            "categories": list_shop_categories(int(shop["id"])),
        })
    return {"ok": True, "used_radius_km": used_radius, "shops": shops}


@app.post("/api/buyer/shop-products")
def api_buyer_shop_products(payload: BuyerShopPayload) -> dict[str, Any]:
    _require_user(payload.telegram_id)
    shop = get_shop_by_id(payload.shop_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Do'kon topilmadi")
    products = [dict(r) for r in list_products_filtered(payload.shop_id, payload.category, payload.query)]
    return {
        "ok": True,
        "shop": dict(shop),
        "categories": list_shop_categories(payload.shop_id),
        "products": products,
    }


@app.post("/api/cart/add")
def api_cart_add(payload: CartPayload) -> dict[str, Any]:
    _require_user(payload.telegram_id)
    add_to_cart(payload.telegram_id, payload.product_id, payload.qty)
    return {"ok": True, "cart": [dict(r) for r in get_cart(payload.telegram_id)], "total": cart_total(payload.telegram_id)}


@app.post("/api/cart/remove")
def api_cart_remove(payload: CartPayload) -> dict[str, Any]:
    _require_user(payload.telegram_id)
    remove_cart_item(payload.telegram_id, payload.product_id)
    return {"ok": True, "cart": [dict(r) for r in get_cart(payload.telegram_id)], "total": cart_total(payload.telegram_id)}


@app.post("/api/checkout")
def api_checkout(payload: CheckoutPayload) -> dict[str, Any]:
    user = _require_user(payload.telegram_id)
    if user["lat"] is None or user["lon"] is None:
        raise HTTPException(status_code=400, detail="Lokatsiya yuborilmagan")
    if payload.customer_phone:
        save_customer_phone(payload.telegram_id, payload.customer_phone)
    order_id = create_order(
        payload.telegram_id,
        payload.customer_name,
        payload.customer_phone,
        payload.address_text,
        float(user["lat"]),
        float(user["lon"]),
        payload.note,
    )
    if not order_id:
        raise HTTPException(status_code=400, detail="Savatcha bo'sh")
    order = get_order(order_id)
    return {"ok": True, "order_id": order_id, "order": dict(order) if order else None}


@app.post("/api/orders")
def api_customer_orders(payload: SellerBase) -> dict[str, Any]:
    _require_user(payload.telegram_id)
    return {"ok": True, "orders": [dict(r) for r in list_customer_orders(payload.telegram_id)]}


@app.post("/api/seller/dashboard")
def api_seller_dashboard(payload: SellerBase) -> dict[str, Any]:
    shop = _require_seller(payload.telegram_id)
    stats = seller_dashboard_stats(int(shop["id"]))
    orders = [dict(r) for r in list_seller_orders_recent(int(shop["id"]), 12)]
    products = [dict(r) for r in list_products(int(shop["id"]))]
    notices = [dict(r) for r in get_seller_notices(payload.telegram_id)]
    return {"ok": True, "shop": dict(shop), "stats": stats, "orders": orders, "products": products, "notices": notices}


@app.post("/api/seller/offline-sale")
def api_seller_offline_sale(payload: OfflineSalePayload) -> dict[str, Any]:
    shop = _require_seller(payload.telegram_id)
    add_offline_sale(int(shop["id"]), payload.amount, payload.note)
    return {"ok": True, "stats": seller_dashboard_stats(int(shop["id"]))}


@app.post("/api/seller/toggle-open")
def api_seller_toggle_open(payload: SellerBase) -> dict[str, Any]:
    shop = _require_seller(payload.telegram_id)
    new_state = 0 if int(shop["is_open"]) else 1
    set_shop_open_status(int(shop["id"]), new_state)
    shop = get_shop_by_owner(payload.telegram_id)
    return {"ok": True, "shop": dict(shop) if shop else None}


@app.post("/api/seller/profile")
def api_seller_profile(payload: ShopProfilePayload) -> dict[str, Any]:
    _require_seller(payload.telegram_id)
    shop_id = update_shop_profile(payload.telegram_id, payload.name, payload.address, payload.shop_type, payload.image_url)
    shop = get_shop_by_id(shop_id)
    return {"ok": True, "shop": dict(shop) if shop else None}


@app.post("/api/seller/order-status")
def api_seller_order_status(payload: OrderStatusPayload) -> dict[str, Any]:
    shop = _require_seller(payload.telegram_id)
    order = get_order(payload.order_id)
    if not order or int(order["shop_id"]) != int(shop["id"]):
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
    update_order_status(payload.order_id, payload.status)
    return {"ok": True}


@app.post("/api/king/dashboard")
def api_king_dashboard(payload: AdminBase) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    return {
        "ok": True,
        "overview": get_admin_overview(),
        "sellers": [dict(r) for r in list_king_sellers()],
        "ads": [dict(r) for r in list_ads()],
        "latest_notices": [dict(r) for r in get_king_latest_notices()],
    }


@app.post("/api/king/ads/create")
def api_king_create_ad(payload: AdPayload) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    create_ad(payload.title, payload.body, payload.image_url, payload.link_url, payload.placement, payload.is_active)
    return {"ok": True, "ads": [dict(r) for r in list_ads()]}


@app.post("/api/king/ads/toggle")
def api_king_toggle_ad(payload: ToggleAdPayload) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    toggle_ad(payload.ad_id, payload.is_active)
    return {"ok": True, "ads": [dict(r) for r in list_ads()]}


@app.post("/api/king/notices/create")
def api_king_notice_create(payload: NoticePayload) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    create_seller_notice(payload.title, payload.body, payload.target_seller_id, payload.notice_type)
    return {"ok": True, "latest_notices": [dict(r) for r in get_king_latest_notices()]}


@app.post("/api/king/users/block")
def api_king_user_block(payload: UserActionPayload) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    block_user(payload.target_user_id)
    return {"ok": True, "sellers": [dict(r) for r in list_king_sellers()]}


@app.post("/api/king/users/unblock")
def api_king_user_unblock(payload: UserActionPayload) -> dict[str, Any]:
    _require_admin(payload.telegram_id)
    unblock_user(payload.target_user_id)
    return {"ok": True, "sellers": [dict(r) for r in list_king_sellers()]}
