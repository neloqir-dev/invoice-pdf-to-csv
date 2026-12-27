"""読み取った内容の検算。人の目で確かめるべき点を「確認事項」として返す。"""

from __future__ import annotations

import re

from .parser import Invoice


def yen(value: float | int) -> str:
    return f"{int(value):,}円"


def find_duplicates(invoices: list[Invoice]) -> None:
    """同じ請求書が2回届いていないかを調べ、あとから来た方に確認事項を足す。

    「取引先と請求書番号が同じ」か、番号が読めないときは「取引先・請求日・合計が同じ」ものを重複とみなす。
    """
    seen: dict[tuple, str] = {}
    for invoice in invoices:
        if not invoice.vendor:
            continue
        if invoice.number:
            key = ("number", invoice.vendor, invoice.number)
        elif invoice.date and invoice.total is not None:
            key = ("total", invoice.vendor, invoice.date, invoice.total)
        else:
            continue
        if key in seen:
            invoice.issues.append(f"同じ請求書がすでにあります({seen[key]} と、取引先・請求書番号が同じ)"
                                  if key[0] == "number" else
                                  f"同じ請求書がすでにあります({seen[key]} と、取引先・請求日・合計が同じ)")
        else:
            seen[key] = invoice.file


def check(invoice: Invoice) -> list[str]:
    issues: list[str] = []

    if not invoice.vendor:
        issues.append("取引先名を読み取れませんでした")
    if not invoice.date:
        issues.append("請求日を読み取れませんでした")
    if not invoice.number:
        issues.append("請求書番号を読み取れませんでした")
    if not re.fullmatch(r"T\d{13}", invoice.registration):
        issues.append("登録番号(T+13桁)が見つかりません")
    if not invoice.items:
        issues.append("明細を読み取れませんでした")
    if invoice.total is None:
        issues.append("合計を読み取れませんでした")

    for number, item in enumerate(invoice.items, start=1):
        # 列があるのに値が空なら、読み取れていない(列そのものがない書類では知らせない)
        missing = [
            label
            for label, empty in (
                ("数量", item.quantity is None and "quantity" in item.columns),
                ("単価", item.unit_price is None and "unit_price" in item.columns),
                ("金額", item.amount is None),
                ("税率", not item.tax_rate),
            )
            if empty
        ]
        if missing:
            issues.append(f"明細{number}行目: {'・'.join(missing)}を読み取れませんでした")
        if item.quantity is None or item.unit_price is None or item.amount is None:
            continue
        expected = item.quantity * item.unit_price
        if abs(expected - item.amount) >= 1:
            issues.append(
                f"明細{number}行目: 数量×単価({yen(expected)})と金額({yen(item.amount)})が合いません"
            )

    if not invoice.items:
        return issues
    items_sum = sum(item.amount or 0 for item in invoice.items)

    if invoice.subtotal is not None and invoice.subtotal != items_sum:
        issues.append(f"明細の合計({yen(items_sum)})と小計({yen(invoice.subtotal)})が合いません")

    if invoice.tax is not None:
        # 端数の処理(切り捨て・四捨五入)は会社によって違うため、税率ごとに1円までの差は認める
        rates = {item.tax_rate for item in invoice.items if item.tax_rate}
        if rates and all(item.tax_rate for item in invoice.items):
            expected_tax = sum(
                sum(i.amount or 0 for i in invoice.items if i.tax_rate == rate) * rate / 100 for rate in rates
            )
            if abs(expected_tax - invoice.tax) > len(rates):
                issues.append(
                    f"税率から計算した消費税({yen(round(expected_tax))})と記載の消費税({yen(invoice.tax)})が合いません"
                )

    if invoice.total is not None:
        base = invoice.subtotal if invoice.subtotal is not None else items_sum
        if invoice.tax is not None:
            expected_total = base + invoice.tax
            if invoice.total != expected_total:
                difference = invoice.total - expected_total
                issues.append(
                    f"小計+消費税({yen(expected_total)})と合計({yen(invoice.total)})が合いません"
                    f"(差額 {'+' if difference > 0 else '-'}{yen(abs(difference))})"
                )
        elif invoice.total != base:
            # 消費税の記載がない場合は、税込の明細(内税)とみなして明細の合計と比べる
            issues.append(f"明細の合計({yen(base)})と合計({yen(invoice.total)})が合いません")
    return issues
