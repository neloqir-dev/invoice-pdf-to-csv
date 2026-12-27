"""読み取った各項目が、元の書類のどの行にあったかを探す。

画面で「ここから読み取りました」と枠を重ねるための情報で、読み取りの結果そのものには影響しない。
位置は、1ページ目の幅・高さに対する割合(x, y, 幅, 高さ)。見つからない項目は入れない。
"""

from __future__ import annotations

import re
import unicodedata

from .parser import Invoice, find_dates

TOTAL_WORDS = ("合計", "ご請求金額", "御請求金額", "請求金額", "総合計", "税込合計")
PAD_X = 0.008
PAD_Y = 0.004


def _key(text: str) -> str:
    return unicodedata.normalize("NFKC", text).replace(" ", "").replace("\u3000", "")


def _box(lines: list[dict]) -> list[float]:
    """いくつかの行をまとめて囲む枠。少し余白を付け、ページの外には出さない。"""
    x0 = max(min(line["x"] for line in lines) - PAD_X, 0)
    y0 = max(min(line["y"] for line in lines) - PAD_Y, 0)
    x1 = min(max(line["x"] + line["w"] for line in lines) + PAD_X, 1)
    y1 = min(max(line["y"] + line["h"] for line in lines) + PAD_Y, 1)
    return [round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)]


def locate(invoice: Invoice, lines: list[dict]) -> dict:
    keyed = [(line, _key(line["text"])) for line in lines]
    boxes: dict = {}

    def first(test) -> dict | None:
        return next((line for line, key in keyed if test(line, key)), None)

    def put(name: str, line: dict | None) -> None:
        if line is not None:
            boxes[name] = _box([line])

    if invoice.vendor:
        put("vendor", first(lambda line, key: _key(invoice.vendor) in key))
    if invoice.number:
        put("number", first(lambda line, key: _key(invoice.number) in key))
    if invoice.registration:
        put("registration", first(lambda line, key: invoice.registration in key))
    if invoice.date:
        put("date", first(lambda line, key: not re.search(r"支払|期限|期日", key) and _has_date(line, invoice.date))
            or first(lambda line, key: _has_date(line, invoice.date)))
    if invoice.due_date:
        put("due_date", first(lambda line, key: re.search(r"支払期限|支払期日|支払日", key) and _has_date(line, invoice.due_date)))

    if invoice.subtotal is not None:
        put("subtotal", first(lambda line, key: key.startswith("小計")))
    if invoice.tax is not None:
        tax_lines = [line for line, key in keyed if "消費税" in key and not key.startswith(("合計", "ご請求")) and re.search(r"\d", key)]
        totals = [line["y"] for line, key in keyed if re.search(r"\d", key) and key.startswith(TOTAL_WORDS)]
        above = [line for line in tax_lines if totals and line["y"] < max(totals)]
        tax_lines = above or tax_lines  # 合計の下の内訳は、読み取りに使っていない(parser.py と同じ決まり)
        if tax_lines:
            boxes["tax"] = _box(tax_lines)
    if invoice.total is not None:
        total_lines = [line for line, key in keyed if key.startswith(TOTAL_WORDS)]
        if total_lines:
            boxes["total"] = _box(total_lines[-1:])

    items = []
    for item in invoice.items:
        line = first(lambda line, key, name=_key(item.name): name in key)
        items.append(_box([line]) if line is not None else None)
    if any(items):
        boxes["items"] = items
    return boxes


def _has_date(line: dict, date: str) -> bool:
    return any(value == date for _, _, value in find_dates(unicodedata.normalize("NFKC", line["text"])))
