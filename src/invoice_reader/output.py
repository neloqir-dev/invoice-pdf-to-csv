"""読み取り結果をCSVとJSONに書き出す。"""

from __future__ import annotations

import csv
import dataclasses
import json
import re
from pathlib import Path

from .parser import Invoice

# Excelでそのまま開けるよう、見出しは日本語・文字コードはBOM付きUTF-8にする
ITEM_FIELDS = [
    "ファイル名", "取引先", "請求書番号", "請求日", "登録番号",
    "品名", "数量", "単位", "単価", "金額", "税率", "判定",
]
INVOICE_FIELDS = [
    "ファイル名", "取引先", "請求書番号", "請求日", "支払期限", "登録番号",
    "小計", "消費税", "合計", "明細数", "判定", "確認事項",
]
STATUS_OK = "OK"
STATUS_CHECK = "要確認"
STATUS_UNSUPPORTED = "対象外"


def status_of(invoice: Invoice) -> str:
    if invoice.unreadable:
        return STATUS_UNSUPPORTED
    return STATUS_CHECK if invoice.issues else STATUS_OK


def _text(value) -> str:
    return "" if value is None else str(value)


def item_rows(invoices: list[Invoice]) -> list[dict[str, str]]:
    """会計ソフトに取り込みやすい形:明細1行につき1行。"""
    rows = []
    for invoice in invoices:
        for item in invoice.items:
            rows.append(
                {
                    "ファイル名": invoice.file,
                    "取引先": invoice.vendor,
                    "請求書番号": invoice.number,
                    "請求日": invoice.date,
                    "登録番号": invoice.registration,
                    "品名": item.name,
                    "数量": _text(item.quantity),
                    "単位": item.unit,
                    "単価": _text(item.unit_price),
                    "金額": _text(item.amount),
                    "税率": f"{item.tax_rate}%" if item.tax_rate else "",
                    "判定": status_of(invoice),
                }
            )
    return rows


def invoice_rows(invoices: list[Invoice]) -> list[dict[str, str]]:
    """確認用の一覧:請求書1枚につき1行。"""
    return [
        {
            "ファイル名": invoice.file,
            "取引先": invoice.vendor,
            "請求書番号": invoice.number,
            "請求日": invoice.date,
            "支払期限": invoice.due_date,
            "登録番号": invoice.registration,
            "小計": _text(invoice.subtotal),
            "消費税": _text(invoice.tax),
            "合計": _text(invoice.total),
            "明細数": str(len(invoice.items)),
            "判定": status_of(invoice),
            "確認事項": " / ".join(invoice.issues),
        }
        for invoice in invoices
    ]


def _safe(value: str) -> str:
    """表計算ソフトで式として動かないよう、記号で始まる文字には ' を付ける。数(-200 など)はそのまま。"""
    if re.match(r"[=+\-@\t\r\n]", value) and not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
        return "'" + value
    return value


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: _safe(value) for key, value in row.items()} for row in rows)


def write_all(out_dir: str | Path, invoices: list[Invoice], mode: str, processed_at: str) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "items.csv", ITEM_FIELDS, item_rows(invoices))
    _write_csv(out_dir / "invoices.csv", INVOICE_FIELDS, invoice_rows(invoices))
    result = {
        "mode": mode,
        "processed_at": processed_at,
        "invoices": [dict(dataclasses.asdict(i), status=status_of(i)) for i in invoices],
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
