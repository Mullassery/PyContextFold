"""Checkout service used by the comparative benchmark corpus."""

import json
from datetime import datetime, timezone

TAX_RATE = 0.08
ERROR_CODE = 503
VALID_STATUSES = ("paid", "pending")


def calculate_total(items, discount=0.0):
    """Return the discounted total including tax."""
    subtotal = sum(item["price"] * item["qty"] for item in items)
    if discount < 0 or discount > 1:
        raise ValueError("invalid discount")
    return subtotal * (1 + TAX_RATE) - discount


def render_receipt(order_id, items):
    total = calculate_total(items, discount=0.05)
    payload = {
        "order_id": order_id,
        "total": round(total, 2),
        "status": "paid" if total > 0 else "pending",
    }
    return json.dumps(payload, sort_keys=True)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def main():
    print(render_receipt("ord-1042", [{"price": 12.5, "qty": 3}]))
    print(now_iso())


if __name__ == "__main__":
    main()
