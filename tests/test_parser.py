import pytest

from invoice_reader.checks import check
from invoice_reader.parser import (
    find_date,
    find_header,
    find_invoice_dates,
    find_number,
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
        ("2026年2月31日", ""),
        ("2028/2/29", "2028-02-29"),
        ("TEL 0120-12-12", ""),
    ],
)
def test_find_date(text, expected):
    assert find_date(text) == expected


@pytest.mark.parametrize(
    "token, expected",
    [("1,000", 1000), ("12", 12), ("2.5", 2.5), ("¥83,600", 83600), ("袋", None), ("8%", None), ("", None), ("@100", 100)],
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


ITEM_LINES = "株式会社見本ストア 御中\n株式会社サンプル商事\n登録番号 T9999999999991\n請求書番号 A-1\n請求日 2026/11/05\n"


@pytest.mark.parametrize(
    "name, expected, rate",
    [
        ("ボルト M6*20", "ボルト M6*20", 10),  # 品名の一部
        ("*お茶", "お茶", 8),
        ("お茶*", "お茶", 8),
        ("お茶 ※", "お茶", 8),
        ("お茶(軽)", "お茶", 8),
    ],
)
def test_asterisk_inside_a_name_is_kept(name, expected, rate):
    items = parse_items(["品名 数量 単価 金額", f"{name} 1 100 100"], default_rate=10)
    assert [(i.name, i.tax_rate) for i in items] == [(expected, rate)]


@pytest.mark.parametrize(
    "token, rate", [("8%", 8), ("軽減8%", 8), ("8%(軽)", 8), ("※8%", 8), ("10", 10), ("※", 8), ("非課税", None), ("-", None)]
)
def test_tax_rate_column_accepts_common_wordings_and_never_guesses(token, rate):
    items = parse_items(["品名 数量 単価 金額 税率", f"お茶 1 100 100 {token}"], default_rate=10)
    assert items[0].tax_rate == rate


def test_unread_unit_price_and_tax_rate_are_flagged():
    invoice = parse_invoice(ITEM_LINES + "品名 数量 単価 金額 税率\nお茶 1 時価 100 非課税\n小計 100\n合計 100")
    assert check(invoice) == ["明細1行目: 単価・税率を読み取れませんでした"]


def test_missing_column_is_not_reported_as_unread():
    invoice = parse_invoice(ITEM_LINES + "品名 金額 税率\nお茶 100 8%\n小計 100\n消費税 8\n合計 108")
    assert check(invoice) == []


def test_tax_rate_is_not_assumed_when_nothing_tells_it():
    body = ITEM_LINES + "品名 数量 単価 金額\nお茶 1 1,000 1,000\n"
    assert check(parse_invoice(body + "合計 1,000")) == ["明細1行目: 税率を読み取れませんでした"]
    # 消費税の額が8%か10%のどちらかだけに合えば、その税率と分かる
    assert parse_invoice(body + "小計 1,000\n消費税 80\n合計 1,080").items[0].tax_rate == 8
    assert parse_invoice(body + "小計 1,000\n消費税 100\n合計 1,100").items[0].tax_rate == 10
    assert parse_invoice(body + "小計 1,000\n消費税 90\n合計 1,090").items[0].tax_rate is None


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["お客様No. 5567", "請求書番号: INV-001"], "INV-001"),
        (["口座No. 1234567", "請求書番号: INV-001"], "INV-001"),
        (["伝票番号 D-9", "請求番号 S-1"], "S-1"),
        (["お客様 No. 5567"], ""),
        (["注文No.77"], ""),
        (["御 請 求 書 No. 20261110-03"], "20261110-03"),
        (["No. 123"], "123"),
        (["株式会社見本ストア 御中 No. 123"], "123"),
        (["Note12"], ""),
        (["品名 数量 金額", "No. 5 1 100"], ""),
    ],
)
def test_other_numbers_are_not_taken_as_the_invoice_number(lines, expected):
    assert find_number(lines) == expected


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["請求日: 2026年11月5日 お支払期限: 2026年12月31日"], ("2026-11-05", "2026-12-31")),
        (["お支払期限 2026/12/31 発行日 2026/11/05"], ("2026-11-05", "2026-12-31")),
        (["請求日: 2026年11月5日 お支払期限: 2026年12月31日", "締め日 2026年10月31日"], ("2026-11-05", "2026-12-31")),
        (["締め日 2026年10月31日"], ("", "")),
        (["対象期間 2026/10/01 ~ 2026/10/31"], ("", "")),
        (["納品日 2026/10/20", "請求日 2026/11/05"], ("2026-11-05", "")),
        (["請求日 2026年2月31日", "2026年3月1日"], ("", "")),  # 無い日付を、ほかの日付で代わりにしない
        (["請求日 お支払期限 2026/11/05 2026/12/31"], ("", "")),  # 見出しと日付の組が分からない
        (["2026年11月5日"], ("2026-11-05", "")),
        (["2026年11月5日", "2026年11月9日"], ("", "")),
    ],
)
def test_dates_are_matched_with_the_label_on_their_left(lines, expected):
    assert find_invoice_dates(lines) == expected


def test_tax_breakdown_below_the_total_is_not_added_twice():
    head = "小計 1,000\n消費税(10%) 100\n合計 1,100"
    assert parse_invoice(head + "\n10%対象 1,000 消費税 100").tax == 100
    # 合計が上にだけある書類では、下の消費税を読む
    assert parse_invoice("ご請求金額 1,100\n小計 1,000\n消費税 100").tax == 100
