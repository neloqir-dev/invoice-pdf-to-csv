import pytest

from invoice_reader.checks import check
from invoice_reader.parser import (
    find_date,
    find_header,
    find_vendor,
    normalize,
    parse_invoice,
    parse_items,
    to_number,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("請求日: 2026年11月5日", "2026-11-05"),
        ("発行日 2026/11/10", "2026-11-10"),
        ("2026-01-09", "2026-01-09"),
        ("令和8年11月18日", "2026-11-18"),
        ("令和元年5月1日", "2019-05-01"),
        ("日付なし", ""),
        ("2026年13月40日", ""),
    ],
)
def test_find_date(text, expected):
    assert find_date(text) == expected


@pytest.mark.parametrize(
    "token, expected",
    [("1,000", 1000), ("12", 12), ("2.5", 2.5), ("¥83,600", 83600), ("袋", None), ("8%", None), ("", None)],
)
def test_to_number(token, expected):
    assert to_number(token) == expected


def test_normalize_converts_full_width_characters():
    assert normalize("請求書番号:ＩＮＶ－１２３\n\n　合計　￥１，０００\n") == ["請求書番号:INV-123", "合計 ¥1,000"]


def test_vendor_is_the_company_without_honorific():
    assert find_vendor(["株式会社見本ストア 御中", "株式会社サンプル商事"]) == "株式会社サンプル商事"
    assert find_vendor(["株式会社見本ストア 様 有限会社テスト食品"]) == "有限会社テスト食品"
    assert find_vendor(["見本ストア株式会社御中", "デモ物流合同会社"]) == "デモ物流合同会社"
    assert find_vendor(["お振込先: サンプル銀行 株式会社サンプル"]) == ""


@pytest.mark.parametrize(
    "lines, expected",
    [
        # 宛先に、部署や担当者の名前が付いている
        (["株式会社見本ストア 経理部 御中", "株式会社サンプル商事"], "株式会社サンプル商事"),
        (["株式会社見本ストア 経理部 山田太郎 様", "株式会社サンプル商事"], "株式会社サンプル商事"),
        (["株式会社見本ストア 経理部 御中 株式会社サンプル商事"], "株式会社サンプル商事"),
        (["株式会社サンプル商事 株式会社見本ストア 経理部 御中"], "株式会社サンプル商事"),
        (["株式会社見本ストア", "経理部 御中", "株式会社サンプル商事"], "株式会社サンプル商事"),
        # 会社名の間が空いている
        (["株式会社 見本ストア 御中", "株式会社サンプル商事"], "株式会社サンプル商事"),
        (["株式会社見本ストア 御中", "株式会社 サンプル商事"], "株式会社サンプル商事"),
        (["株式会社見本ストア 御中", "デモ物流 合同会社"], "デモ物流合同会社"),
        # 会社名のとなりに、名前ではない言葉がある
        (["株式会社見本ストア 御中", "株式会社サンプル商事 TEL 03-0000-0000"], "株式会社サンプル商事"),
        (["株式会社見本ストア 御中", "株式会社サンプル商事 東京支店"], "株式会社サンプル商事"),
        (["見本ストア 御中", "お客様番号 1", "お客様 各種ご案内", "毎度ありがとうございます", "株式会社サンプル商事"], "株式会社サンプル商事"),
        # 宛先の会社が、敬称なしでもう一度出てくる
        (["株式会社見本ストア 御中", "納品先 株式会社見本ストア", "株式会社サンプル商事"], "株式会社サンプル商事"),
    ],
)
def test_vendor_is_not_confused_with_the_addressee(lines, expected):
    assert find_vendor(lines) == expected


@pytest.mark.parametrize(
    "lines",
    [
        ["株式会社見本ストア 経理部 御中"],  # 宛先しか読めない
        ["株式会社見本ストア", "株式会社サンプル商事"],  # どちらが宛先か分からない
        ["株式会社見本ストア", "(株)サンプル商事"],
        ["株式会社見本ストア", "株式会社サンプル商事", "経理部 御中"],
        ["株式会社見本ストア 御中", "株式会社 サンプル 商事"],  # 会社名の切れ目が分からない
        ["株式会社見本ストア 御中", "株式会社サンプル Japan"],
        ["株式会社見本ストア 御中", "株式会社"],
    ],
)
def test_uncertain_vendor_is_left_empty_and_flagged(lines):
    invoice = parse_invoice("\n".join(lines))
    assert invoice.vendor == ""
    assert "取引先名を読み取れませんでした" in check(invoice)


def test_header_detection_accepts_different_wording():
    assert find_header(["品名 数量 単価 金額"]) == (0, ["name", "quantity", "unit_price", "amount"])
    assert find_header(["前文", "内容 数量 単位 単価 金額 税率"])[1] == [
        "name", "quantity", "unit", "unit_price", "amount", "tax_rate",
    ]
    assert find_header(["摘要 数量 単価 金額(税抜)"])[0] == 0
    assert find_header(["小計 76,000"]) is None


def test_items_keep_spaces_and_numbers_inside_names():
    lines = [
        "品名 数量 単価 金額",
        "梱包用ダンボール 100サイズ 200 120 24,000",
        "OPPテープ 48mm×100m 50 260 13,000",
        "小計 37,000",
    ]
    items = parse_items(lines, default_rate=10)
    assert [(i.name, i.quantity, i.unit_price, i.amount, i.tax_rate) for i in items] == [
        ("梱包用ダンボール 100サイズ", 200, 120, 24000, 10),
        ("OPPテープ 48mm×100m", 50, 260, 13000, 10),
    ]


def test_items_read_unit_and_tax_rate_columns():
    lines = ["内容 数量 単位 単価 金額 税率", "有機コーヒー豆 1kg ※ 24 袋 2,100 50,400 8%", "配送料 1 式 1,500 1,500 10%"]
    items = parse_items(lines, default_rate=None)
    assert [(i.name, i.unit, i.tax_rate) for i in items] == [("有機コーヒー豆 1kg", "袋", 8), ("配送料", "式", 10)]


def test_reduced_rate_mark_is_used_when_there_is_no_rate_column():
    lines = ["品名 数量 単価 金額", "お茶 2L ※ 10 150 1,500", "紙コップ 5 200 1,000"]
    assert [i.tax_rate for i in parse_items(lines, default_rate=10)] == [8, 10]


def test_no_items_without_a_header():
    assert parse_items(["合計 1,000"], default_rate=10) == []


SAMPLE_TEXT = """請 求 書
請求書番号: INV-2026-1105
請求日: 2026年11月5日
株式会社見本ストア 御中
株式会社サンプル商事
登録番号: T9999999999991
¥83,600(税込)
ご請求金額
品名 数量 単価 金額
梱包用ダンボール 100サイズ 200 120 24,000
緩衝材ロール 30m 15 1,800 27,000
小計 51,000
消費税(10%) 5,100
合計 56,100
お支払期限: 2026年11月30日
"""


def test_parse_invoice_reads_all_fields():
    invoice = parse_invoice(SAMPLE_TEXT, "a.pdf")
    assert invoice.file == "a.pdf"
    assert invoice.vendor == "株式会社サンプル商事"
    assert invoice.number == "INV-2026-1105"
    assert invoice.date == "2026-11-05"
    assert invoice.due_date == "2026-11-30"
    assert invoice.registration == "T9999999999991"
    assert len(invoice.items) == 2
    assert (invoice.subtotal, invoice.tax, invoice.total) == (51000, 5100, 56100)


def test_taxes_of_several_rates_are_added_up():
    text = "小計 107,100\n8%対象 94,800 消費税 7,584\n10%対象 12,300 消費税 1,230\n合計 115,914"
    invoice = parse_invoice(text)
    assert (invoice.subtotal, invoice.tax, invoice.total) == (107100, 8814, 115914)


def test_payment_due_date_is_not_mistaken_for_invoice_date():
    invoice = parse_invoice("お支払期限 2026/12/10\n発行日 2026/11/10")
    assert (invoice.date, invoice.due_date) == ("2026-11-10", "2026-12-10")


def test_empty_text_gives_an_empty_invoice():
    invoice = parse_invoice("", "x.pdf")
    assert (invoice.vendor, invoice.items, invoice.total) == ("", [], None)
