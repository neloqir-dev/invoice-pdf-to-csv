"""請求書の文字情報から、項目と明細を読み取る。

PDFから取り出した文字(1行ずつ)を受け取り、見出しの言葉や並び方を手がかりに判定する。
読み取れなかった項目は空のままにして、検算(checks.py)で「要確認」として知らせる。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

COMPANY_WORDS = ("株式会社", "有限会社", "合同会社", "合資会社", "合名会社")
# 宛先(請求書を受け取る側)に付く言葉。「お客様」のような、宛先ではない言い方は除く
_HONORIFIC = re.compile(r"御中|(?<!客)(?<!皆)(?<!神)(?:様|殿|宛|宛て|各位)[)」]*$")
# 会社名のとなりにあっても、会社名の続きではない言葉
_NOT_NAME = re.compile(
    r"[\d:〒@/]|^(?:TEL|FAX|電話|住所|担当|代表|登録番号|請求|御請求|ご請求|発行|納品|印|\(印\))"
    r"|(?:支店|本店|本社|支社|営業所|事業所|事業部|センター|部|課)$",
    re.IGNORECASE,
)

NAME_HEADERS = ("品名", "品目", "内容", "摘要", "商品名", "項目")
QUANTITY_HEADERS = ("数量", "個数")
UNIT_HEADERS = ("単位",)
UNIT_PRICE_HEADERS = ("単価",)
AMOUNT_HEADERS = ("金額", "価格")
TAX_RATE_HEADERS = ("税率",)

REDUCED_RATE_MARKS = ("※", "＊", "*", "(軽)")

_NUMBER = r"-?\d[\d,]*(?:\.\d+)?"
_DATE_PATTERNS = [
    re.compile(r"(?P<y>\d{4})\s*年\s*(?P<m>\d{1,2})\s*月\s*(?P<d>\d{1,2})\s*日"),
    re.compile(r"(?P<y>\d{4})[/\-.](?P<m>\d{1,2})[/\-.](?P<d>\d{1,2})"),
    re.compile(r"令和\s*(?P<era>元|\d{1,2})\s*年\s*(?P<m>\d{1,2})\s*月\s*(?P<d>\d{1,2})\s*日"),
]
_NUMBER_LABEL = re.compile(
    r"(?:請求書番号|請求番号|伝票番号|請求書No\.?|請求No\.?|No\.?)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9\-_]*)",
    re.IGNORECASE,
)
_REGISTRATION = re.compile(r"T\d{13}(?!\d)")


@dataclass
class Item:
    name: str
    quantity: float | None = None
    unit: str = ""
    unit_price: float | None = None
    amount: int | None = None
    tax_rate: int | None = None  # 8 または 10(%)


@dataclass
class Invoice:
    file: str = ""
    vendor: str = ""  # 請求元(取引先)
    number: str = ""
    date: str = ""  # YYYY-MM-DD
    due_date: str = ""
    registration: str = ""  # インボイス制度の登録番号(T+13桁)
    items: list[Item] = field(default_factory=list)
    subtotal: int | None = None
    tax: int | None = None
    total: int | None = None
    issues: list[str] = field(default_factory=list)
    # 各項目を、元の書類のどこから読み取ったか(1ページ目の中の位置。画面で枠を重ねるのに使う)
    boxes: dict = field(default_factory=dict)
    # 読み取りの対象外だった理由(文字情報のないPDFなど)。対象内なら空
    unreadable: str = ""


def normalize(text: str) -> list[str]:
    """全角の数字・記号を半角にそろえ、空でない行のリストにする。"""
    text = unicodedata.normalize("NFKC", text)
    return [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines() if line.strip()]


def to_number(token: str) -> float | None:
    token = token.replace(",", "").replace("¥", "").replace("円", "").strip()
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", token):
        return None
    value = float(token)
    return int(value) if value.is_integer() else value


def find_date(line: str) -> str:
    for pattern in _DATE_PATTERNS:
        match = pattern.search(line)
        if not match:
            continue
        parts = match.groupdict()
        if "era" in parts and parts["era"] is not None:
            year = 2018 + (1 if parts["era"] == "元" else int(parts["era"]))
        else:
            year = int(parts["y"])
        month, day = int(parts["m"]), int(parts["d"])
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year:04d}-{month:02d}-{day:02d}"
    return ""


def _trailing_amount(line: str) -> int | None:
    """行の最後にある金額を返す(「合計 83,600」「合計 ¥83,600円」など)。"""
    match = re.search(rf"[¥\\]?\s*({_NUMBER})\s*円?\s*(?:\(税込\)|\(税抜\))?$", line)
    if not match:
        return None
    value = to_number(match.group(1))
    return int(value) if value is not None else None


def _has_company(token: str) -> bool:
    return any(word in token for word in COMPANY_WORDS)


def _company_names(tokens: list[str]) -> list[str]:
    """並んだ言葉から会社名を取り出す。どこまでが会社名か決められないものは、空の文字にして返す。"""
    names = []
    for index, token in enumerate(tokens):
        if not _has_company(token):
            continue
        before = tokens[index - 1] if index else ""
        after = tokens[index + 1] if index + 1 < len(tokens) else ""
        # となりの言葉が、会社名の続きに見えるか
        joins_before = bool(before) and not _has_company(before) and not _NOT_NAME.search(before)
        joins_after = bool(after) and not _has_company(after) and not _NOT_NAME.search(after)
        if token in COMPANY_WORDS:
            # 「株式会社 ○○」「○○ 株式会社」のように間が空いた書き方。2語だけの行なら、つなげて読む
            if len(tokens) == 2 and joins_after:
                names.append(token + after)
            elif len(tokens) == 2 and joins_before:
                names.append(before + token)
            else:
                names.append("")
        elif (token.endswith(COMPANY_WORDS) and joins_before) or (not token.endswith(COMPANY_WORDS) and joins_after):
            names.append("")  # 「株式会社ABC Japan」など。途中で切れた名前を返さない
        else:
            names.append(token)
    return names


def find_vendor(lines: list[str]) -> str:
    """請求元の会社名を探す。「御中」「様」などが付く会社は宛先なので除く。

    宛先と請求元を見分けられないときや、会社名の切れ目が分からないときは、
    まちがった名前を返さず、空にする(検算で「要確認」になる)。
    """
    addressees: set[str] = set()
    addressed = False  # 「御中」「様」などの付いた宛先があったか
    found: list[tuple[int, str]] = []  # (行番号, 会社名)
    for number, line in enumerate(lines):
        if "振込" in line or "口座" in line:
            continue
        rest = line.split(" ")
        while True:
            end = next((i for i, token in enumerate(rest) if _HONORIFIC.search(token)), None)
            if end is None:
                break
            addressed = True
            # 「株式会社○○ 経理部 山田 様」は、会社名から「様」までが宛先
            start = next((i for i in range(end, -1, -1) if _has_company(rest[i])), None)
            if start is not None:
                found += [(number, name) for name in _company_names(rest[:start])]
                addressees.update(_company_names(rest[start:end]) or [""])
            elif not addressees:
                # 「株式会社○○」の次の行に「経理部 御中」とある書き方。すぐ上の会社が宛先
                above = [item for item in found if number - item[0] <= 3]
                if len(above) > 1:
                    return ""
                if above:
                    found.remove(above[0])
                    addressees.add(above[0][1])
            rest = rest[end + 1 :]
        found += [(number, name) for name in _company_names(rest)]

    if not addressed:
        return ""  # 読めた会社が、請求元か宛先か分からない

    header = find_header(lines)
    upper = [item for item in found if header is None or item[0] < header[0]]
    names = {name for _, name in upper or found if not name or name not in addressees}
    return names.pop() if len(names) == 1 else ""


def _column_kind(header: str) -> str | None:
    for kind, words in (
        ("name", NAME_HEADERS),
        ("quantity", QUANTITY_HEADERS),
        ("unit_price", UNIT_PRICE_HEADERS),
        ("unit", UNIT_HEADERS),
        ("amount", AMOUNT_HEADERS),
        ("tax_rate", TAX_RATE_HEADERS),
    ):
        if any(header.startswith(word) for word in words):
            return kind
    return None


def find_header(lines: list[str]) -> tuple[int, list[str]] | None:
    """明細の見出し行(品名・数量・単価・金額など)を探し、行番号と列の種類を返す。"""
    for index, line in enumerate(lines):
        kinds = [_column_kind(token) for token in line.split(" ")]
        if None in kinds or len(kinds) < 3:
            continue
        if kinds[0] == "name" and "amount" in kinds and len(set(kinds)) == len(kinds):
            return index, kinds
    return None


def _parse_rate(token: str) -> int | None:
    match = re.fullmatch(r"(\d{1,2})\s*%", token)
    return int(match.group(1)) if match else None


def parse_items(lines: list[str], default_rate: int | None) -> list[Item]:
    header = find_header(lines)
    if header is None:
        return []
    start, kinds = header
    others = kinds[1:]  # 品名より右にある列

    items: list[Item] = []
    for line in lines[start + 1 :]:
        tokens = line.split(" ")
        if len(tokens) <= len(others):
            break
        values = dict(zip(others, tokens[-len(others) :]))
        name = " ".join(tokens[: -len(others)])

        amount = to_number(values.get("amount", ""))
        quantity = to_number(values["quantity"]) if "quantity" in values else None
        unit_price = to_number(values["unit_price"]) if "unit_price" in values else None
        if amount is None or ("quantity" in values and quantity is None):
            break  # 数字の並びでなくなったら、明細はそこまで

        rate = _parse_rate(values["tax_rate"]) if "tax_rate" in values else None
        if rate is None:
            reduced = any(mark in name for mark in REDUCED_RATE_MARKS)
            rate = 8 if reduced else default_rate
        for mark in REDUCED_RATE_MARKS:
            name = name.replace(mark, "")

        items.append(
            Item(
                name=name.strip(),
                quantity=quantity,
                unit=values.get("unit", ""),
                unit_price=unit_price,
                amount=int(amount),
                tax_rate=rate,
            )
        )
    return items


def _default_rate(lines: list[str]) -> int | None:
    """書類全体で使われている税率が1つだけなら、それを明細の税率とする。"""
    rates = set()
    for line in lines:
        if "消費税" in line or "対象" in line or "税率" in line:
            rates.update(int(r) for r in re.findall(r"(\d{1,2})\s*%", line))
    rates &= {8, 10}
    if len(rates) == 1:
        return rates.pop()
    return 10 if not rates else None


def parse_invoice(text: str, file: str = "") -> Invoice:
    lines = normalize(text)
    invoice = Invoice(file=file)
    if not lines:
        return invoice

    invoice.vendor = find_vendor(lines)

    for line in lines:
        if not invoice.registration:
            match = _REGISTRATION.search(line)
            if match:
                invoice.registration = match.group(0)
        if not invoice.number:
            match = _NUMBER_LABEL.search(line)
            if match and re.search(r"\d", match.group(1)):
                invoice.number = match.group(1)
        if not invoice.due_date and re.search(r"支払期限|支払期日|お支払日", line):
            invoice.due_date = find_date(line)

    dated = [(line, find_date(line)) for line in lines if not re.search(r"支払|期限|期日", line)]
    labelled = [date for line, date in dated if date and re.search(r"請求日|発行日|日付|納品日", line)]
    anywhere = [date for _, date in dated if date]
    invoice.date = (labelled or anywhere or [""])[0]

    invoice.items = parse_items(lines, _default_rate(lines))

    tax_total = 0
    tax_found = False
    for line in lines:
        compact = line.replace(" ", "")
        amount = _trailing_amount(line)
        if amount is None:
            continue
        if compact.startswith("小計"):
            invoice.subtotal = amount
        elif "消費税" in compact and not compact.startswith(("合計", "ご請求")):
            tax_total += amount
            tax_found = True
        elif compact.startswith(("合計", "ご請求金額", "御請求金額", "請求金額", "総合計", "税込合計")):
            invoice.total = amount
    invoice.tax = tax_total if tax_found else None
    return invoice
