"""Guards the fake company data: orders must match the prices and rules in the documents."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DOCS_DIR = DATA_DIR / "docs"

# Shipping rules from versand.md: country -> (standard cost, free from subtotal or None)
SHIPPING_RULES: dict[str, tuple[float, float | None]] = {
    "DE": (4.90, 49.00),
    "AT": (9.90, 89.00),
    "CH": (14.90, None),
}
EXPRESS_COST_DE = 9.90
SUBSCRIPTION_DISCOUNT = 0.10
INVOICE_LIMIT = 1000.00
PAYMENT_METHODS = {"PayPal", "Kreditkarte", "Rechnung", "Vorkasse"}
NOT_YET_SHIPPED = {"Eingegangen", "In Bearbeitung", "Storniert"}

ORDERS: list[dict[str, Any]] = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))


def _parse_euro(text: str) -> float:
    """'1.249,00 €' -> 1249.0"""
    return float(text.replace("€", "").replace(".", "").replace(",", ".").strip())


def _catalog_from_docs() -> dict[str, float]:
    """Reads every '| SKU | ... | price € |' table row from the documents."""
    row = re.compile(r"^\|\s*([A-Z]{3}-[A-Z0-9-]+)\s*\|.*\|\s*([\d.,]+ €)\s*\|$", re.MULTILINE)
    catalog: dict[str, float] = {}
    for doc in DOCS_DIR.glob("*.md"):
        for sku, price in row.findall(doc.read_text(encoding="utf-8")):
            catalog[sku] = _parse_euro(price)
    return catalog


def _statuses_from_docs() -> set[str]:
    text = (DOCS_DIR / "bestellung-status-aendern.md").read_text(encoding="utf-8")
    first_cells = re.findall(r"^\|\s*([^|]+?)\s*\|", text, re.MULTILINE)
    return {cell for cell in first_cells if cell != "Status" and not cell.startswith("-")}


def _subtotal(order: dict[str, Any]) -> float:
    return sum(item["quantity"] * item["unit_price"] for item in order["items"])


def _expected_shipping(order: dict[str, Any]) -> float:
    if order["shipping_method"] == "Express":
        return EXPRESS_COST_DE
    if order["is_subscription"] and order["country"] == "DE":
        return 0.0
    cost, free_from = SHIPPING_RULES[order["country"]]
    goods_value = _subtotal(order) - order["discount"]
    return 0.0 if free_from is not None and goods_value >= free_from else cost


CATALOG = _catalog_from_docs()
STATUSES = _statuses_from_docs()


def test_there_are_twenty_orders_with_unique_ids() -> None:
    ids = [order["order_id"] for order in ORDERS]
    assert len(ids) == 20
    assert len(set(ids)) == 20
    assert all(re.fullmatch(r"LK-\d{5}", order_id) for order_id in ids)


def test_orders_cover_every_documented_status() -> None:
    assert {order["status"] for order in ORDERS} == STATUSES


@pytest.mark.parametrize("order", ORDERS, ids=lambda order: order["order_id"])
def test_order_is_consistent_with_documents(order: dict[str, Any]) -> None:
    for item in order["items"]:
        assert item["unit_price"] == CATALOG[item["sku"]], f"price of {item['sku']}"

    assert order["shipping_cost"] == pytest.approx(_expected_shipping(order))
    expected_total = _subtotal(order) - order["discount"] + order["shipping_cost"]
    assert order["total"] == pytest.approx(expected_total)

    if order["is_subscription"]:
        assert order["discount"] == pytest.approx(
            round(_subtotal(order) * SUBSCRIPTION_DISCOUNT, 2)
        )
    if order["shipping_method"] == "Express":
        assert order["country"] == "DE"

    assert order["payment_method"] in PAYMENT_METHODS
    if order["payment_method"] == "Rechnung":
        assert order["country"] == "DE"
        assert order["total"] <= INVOICE_LIMIT


@pytest.mark.parametrize("order", ORDERS, ids=lambda order: order["order_id"])
def test_shipping_fields_match_status(order: dict[str, Any]) -> None:
    shipped = order["status"] not in NOT_YET_SHIPPED
    assert (order["tracking_number"] is not None) == shipped
    assert (order["shipped_date"] is not None) == shipped
    if order["delivered_date"]:
        assert order["shipped_date"] <= order["delivered_date"]
    if order["shipped_date"]:
        assert order["order_date"] <= order["shipped_date"]
