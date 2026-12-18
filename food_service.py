"""
Food & Beverage Ordering Domain Service for CineBook 2.0.

Single source of truth for:
- Theatre-counter food menu queries & category ordering
- Strict server-side price, size, and F&B tax computation (never trusting client totals)
- Idempotent transactional food order persistence linked to ticket bookings
- Batch loading food orders for customer history and admin workflows
"""
import json
import uuid
from decimal import Decimal

from mysql.connector import Error

from db import get_db, get_settings, query_all

FOOD_CATEGORIES = (
    "Popcorn",
    "Cold Drinks",
    "Vegetarian Snacks",
    "Other Snacks",
    "Combo Offers",
)

FOOD_ORDER_STATUSES = (
    "Pending",
    "Preparing",
    "Ready for Pickup",
    "Collected",
    "Cancelled",
)

VALID_SIZES = ("Regular", "Small", "Medium", "Large")


class FoodOrderError(Exception):
    """Domain validation error carrying an HTTP status code."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def resolve_item_size_price(item, selected_size):
    """Resolve canonical (size_label, Decimal price) from a DB food_items row."""
    if not int(item.get("has_sizes") or 0):
        price = Decimal(str(item["price_default"]))
        return "Regular", price.quantize(Decimal("0.01"))

    size = str(selected_size or "Medium").strip().title()
    mapping = {
        "Small": item.get("price_small"),
        "Medium": item.get("price_medium"),
        "Large": item.get("price_large"),
    }
    raw_price = mapping.get(size)
    if raw_price is None:
        # Pick first configured size cleanly if default Medium isn't set
        for fallback_sz in ("Medium", "Small", "Large"):
            if mapping.get(fallback_sz) is not None:
                size = fallback_sz
                raw_price = mapping[fallback_sz]
                break
        if raw_price is None:
            raw_price = item["price_default"]
            size = "Regular"
    return size, Decimal(str(raw_price)).quantize(Decimal("0.01"))


def get_active_food_menu():
    """Return active menu items grouped in display category order for customer storefront."""
    rows = query_all(
        """
        SELECT
            food_item_id, name, category, description, image_url,
            has_sizes, price_default, price_small, price_medium, price_large,
            is_veg, display_order
        FROM food_items
        WHERE is_active = 1
        ORDER BY
            FIELD(category, 'Popcorn', 'Cold Drinks', 'Vegetarian Snacks', 'Other Snacks', 'Combo Offers'),
            display_order ASC,
            food_item_id ASC
        """
    )
    grouped = {cat: [] for cat in FOOD_CATEGORIES}
    for row in rows:
        item = dict(row)
        has_sz = bool(item["has_sizes"])
        item["has_sizes"] = has_sz
        sizes = {}
        if has_sz:
            if item["price_small"] is not None:
                sizes["Small"] = float(item["price_small"])
            if item["price_medium"] is not None:
                sizes["Medium"] = float(item["price_medium"])
            if item["price_large"] is not None:
                sizes["Large"] = float(item["price_large"])
            default_sz = "Medium" if "Medium" in sizes else (next(iter(sizes), "Regular"))
            item["default_size"] = default_sz
            item["starting_price"] = float(sizes.get(default_sz, item["price_default"]))
        else:
            sizes["Regular"] = float(item["price_default"])
            item["default_size"] = "Regular"
            item["starting_price"] = float(item["price_default"])
        item["size_prices"] = sizes
        grouped.setdefault(item["category"], []).append(item)

    return [
        {"category": cat, "items": grouped[cat]}
        for cat in FOOD_CATEGORIES
        if grouped.get(cat)
    ]


def parse_food_selection(raw_input, skip_food=False):
    """Parse and deduplicate customer food selection safely. Returns list of dicts."""
    if skip_food:
        return []
    if raw_input is None or raw_input == "" or raw_input == []:
        return []

    if isinstance(raw_input, str):
        stripped = raw_input.strip()
        if not stripped:
            return []
        try:
            data = json.loads(stripped)
        except (ValueError, TypeError):
            raise FoodOrderError("Invalid food selection payload.", 400)
    elif isinstance(raw_input, list):
        data = raw_input
    else:
        raise FoodOrderError("Invalid food selection format.", 400)

    if not isinstance(data, list):
        raise FoodOrderError("Invalid food selection list.", 400)

    merged = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        try:
            fid = int(entry.get("food_item_id") or entry.get("id") or 0)
            qty = int(entry.get("quantity") or entry.get("qty") or 0)
        except (TypeError, ValueError):
            continue
        if fid <= 0 or qty <= 0:
            continue
        qty = min(qty, 20)
        size = str(entry.get("size") or entry.get("selected_size") or "Regular").strip().title()
        if size not in VALID_SIZES:
            size = "Regular"
        key = (fid, size)
        merged[key] = min(20, merged.get(key, 0) + qty)

    if len(merged) > 25:
        raise FoodOrderError("Too many distinct snack lines in one order.", 400)

    return [
        {"food_item_id": fid, "selected_size": size, "quantity": qty}
        for (fid, size), qty in sorted(merged.items())
    ]


def price_food_selection(cur, cart_items, tax_pct=None):
    """Compute authoritative food subtotal, F&B tax, and snapshot items inside active DB cursor."""
    if not cart_items:
        return {
            "items": [],
            "food_subtotal": Decimal("0.00"),
            "food_tax": Decimal("0.00"),
            "food_total_with_tax": Decimal("0.00"),
        }

    if tax_pct is None:
        cfg = get_settings()
        tax_pct = Decimal(str(cfg.get("food_tax_pct", "5") or "5"))
    else:
        tax_pct = Decimal(str(tax_pct or "0"))

    item_ids = sorted({entry["food_item_id"] for entry in cart_items})
    placeholders = ",".join(["%s"] * len(item_ids))
    cur.execute(
        f"""
        SELECT food_item_id, name, category, has_sizes,
               price_default, price_small, price_medium, price_large, is_active
        FROM food_items
        WHERE food_item_id IN ({placeholders})
          AND is_active = 1
        """,
        tuple(item_ids),
    )
    catalog = {row["food_item_id"]: row for row in cur.fetchall()}

    priced_lines = []
    food_subtotal = Decimal("0.00")

    for entry in cart_items:
        db_item = catalog.get(entry["food_item_id"])
        if not db_item:
            raise FoodOrderError("One or more selected snack items are currently unavailable.", 400)

        canonical_size, unit_price = resolve_item_size_price(db_item, entry["selected_size"])
        qty = int(entry["quantity"])
        line_total = (unit_price * Decimal(qty)).quantize(Decimal("0.01"))
        food_subtotal += line_total

        # Collapse canonical size duplicates if Regular/fallback converged
        existing = next(
            (ln for ln in priced_lines if ln["food_item_id"] == db_item["food_item_id"] and ln["selected_size"] == canonical_size),
            None,
        )
        if existing:
            existing["quantity"] = min(20, existing["quantity"] + qty)
            existing["line_total"] = (existing["unit_price"] * Decimal(existing["quantity"])).quantize(Decimal("0.01"))
        else:
            priced_lines.append({
                "food_item_id": db_item["food_item_id"],
                "item_name": db_item["name"],
                "selected_size": canonical_size,
                "quantity": qty,
                "unit_price": unit_price,
                "line_total": line_total,
            })

    food_subtotal = sum((ln["line_total"] for ln in priced_lines), Decimal("0.00")).quantize(Decimal("0.01"))
    food_tax = (food_subtotal * tax_pct / Decimal("100")).quantize(Decimal("0.01"))

    return {
        "items": priced_lines,
        "food_subtotal": food_subtotal,
        "food_tax": food_tax,
        "food_total_with_tax": (food_subtotal + food_tax).quantize(Decimal("0.01")),
    }


def create_food_order_for_booking(cur, booking_id, user_id, theatre_id, show_id, priced_food):
    """Persist optional counter-pickup food order idempotently inside the active booking transaction."""
    if not priced_food or not priced_food.get("items"):
        return None

    # Idempotency guard: if a food order already exists for this booking, return it without duplicating
    cur.execute("SELECT food_order_id, food_order_reference FROM food_orders WHERE booking_id = %s", (booking_id,))
    existing = cur.fetchone()
    if existing:
        return existing["food_order_reference"]

    food_ref = "CBF" + uuid.uuid4().hex[:9].upper()
    cur.execute(
        """
        INSERT INTO food_orders
            (food_order_reference, booking_id, user_id, theatre_id, show_id, total_food_amount, food_tax_amount, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
        """,
        (
            food_ref,
            booking_id,
            user_id,
            theatre_id,
            show_id,
            priced_food["food_subtotal"],
            priced_food["food_tax"],
        ),
    )
    food_order_id = cur.lastrowid

    cur.executemany(
        """
        INSERT INTO food_order_items
            (food_order_id, food_item_id, item_name, selected_size, quantity, unit_price, line_total)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        [
            (
                food_order_id,
                ln["food_item_id"],
                ln["item_name"],
                ln["selected_size"],
                ln["quantity"],
                ln["unit_price"],
                ln["line_total"],
            )
            for ln in priced_food["items"]
        ],
    )
    return food_ref


def fetch_food_orders_for_bookings(booking_ids):
    """Batch-fetch food orders and line items keyed by booking_id (avoids N+1 queries)."""
    clean_ids = sorted({int(bid) for bid in (booking_ids or []) if bid})
    if not clean_ids:
        return {}

    placeholders = ",".join(["%s"] * len(clean_ids))
    orders = query_all(
        f"""
        SELECT
            fo.food_order_id, fo.food_order_reference, fo.booking_id,
            fo.total_food_amount, fo.food_tax_amount, fo.status, fo.created_at,
            th.name AS theatre_name
        FROM food_orders fo
        JOIN theatres th ON th.theatre_id = fo.theatre_id
        WHERE fo.booking_id IN ({placeholders})
        """,
        tuple(clean_ids),
    )
    if not orders:
        return {}

    order_ids = [o["food_order_id"] for o in orders]
    o_ph = ",".join(["%s"] * len(order_ids))
    lines = query_all(
        f"""
        SELECT
            food_order_item_id, food_order_id, food_item_id,
            item_name, selected_size, quantity, unit_price, line_total
        FROM food_order_items
        WHERE food_order_id IN ({o_ph})
        ORDER BY food_order_item_id ASC
        """,
        tuple(order_ids),
    )
    by_order = {}
    for ln in lines:
        by_order.setdefault(ln["food_order_id"], []).append(dict(ln))

    by_booking = {}
    for o in orders:
        d = dict(o)
        d["items"] = by_order.get(d["food_order_id"], [])
        d["total_with_tax"] = Decimal(str(d["total_food_amount"])) + Decimal(str(d["food_tax_amount"] or 0))
        by_booking[d["booking_id"]] = d
    return by_booking
