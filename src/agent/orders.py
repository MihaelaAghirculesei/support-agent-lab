"""The fake order "database": a JSON file loaded into memory."""

import json
import re
from pathlib import Path
from typing import Any

_ORDER_ID = re.compile(r"^LK-\d{5}$")


class OrderRepository:
    def __init__(self, orders: list[dict[str, Any]]) -> None:
        self._by_id = {order["order_id"]: order for order in orders}

    @classmethod
    def from_file(cls, path: Path) -> "OrderRepository":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def get(self, order_id: str) -> dict[str, Any] | None:
        return self._by_id.get(normalize_order_id(order_id))


def normalize_order_id(raw: str) -> str:
    """' lk-10001 ' -> 'LK-10001'"""
    return raw.strip().upper()


def is_valid_order_id(raw: str) -> bool:
    return bool(_ORDER_ID.match(normalize_order_id(raw)))
