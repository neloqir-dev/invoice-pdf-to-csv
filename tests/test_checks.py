from invoice_reader.checks import check
from invoice_reader.parser import Invoice, Item


def invoice(**changes):
    base = dict(
        file="a.pdf",
        vendor="株式会社サンプル商事",
        number="INV-1",
        date="2026-11-05",
        registration="T9999999999991",
        items=[Item("商品A", 10, "", 1000, 10000, 10), Item("商品B", 2, "", 500, 1000, 10)],
        subtotal=11000,
        tax=1100,
        total=12100,
    )
    base.update(changes)
    return Invoice(**base)


def test_correct_invoice_has_no_issues():
    assert check(invoice()) == []


def test_missing_fields_are_listed():
    issues = check(Invoice(file="x.pdf"))
    assert issues == [
        "取引先名を読み取れませんでした",
        "請求日を読み取れませんでした",
        "請求書番号を読み取れませんでした",
        "登録番号(T+13桁)が見つかりません",
        "明細を読み取れませんでした",
        "合計を読み取れませんでした",
    ]


def test_row_calculation_mismatch():
    items = [Item("商品A", 10, "", 1000, 9000, 10), Item("商品B", 2, "", 500, 1000, 10)]
    issues = check(invoice(items=items, subtotal=10000, tax=1000, total=11000))
    assert issues == ["明細1行目: 数量×単価(10,000円)と金額(9,000円)が合いません"]


def test_subtotal_mismatch():
    issues = check(invoice(subtotal=12000, total=13100))
    assert "明細の合計(11,000円)と小計(12,000円)が合いません" in issues


def test_total_mismatch_shows_the_difference():
    assert check(invoice(total=13100)) == [
        "小計+消費税(12,100円)と合計(13,100円)が合いません(差額 +1,000円)"
    ]
    assert "(差額 -100円)" in check(invoice(total=12000))[0]


def test_tax_mismatch():
    issues = check(invoice(tax=1500, total=12500))
    assert issues == ["税率から計算した消費税(1,100円)と記載の消費税(1,500円)が合いません"]


def test_rounding_difference_of_one_yen_per_rate_is_accepted():
    items = [Item("食品", 1, "", 999, 999, 8), Item("雑貨", 1, "", 999, 999, 10)]
    # 8%: 79.92円、10%: 99.9円。切り捨てなら 79+99=178円、四捨五入なら 80+100=180円
    assert check(invoice(items=items, subtotal=1998, tax=178, total=2176)) == []
    assert check(invoice(items=items, subtotal=1998, tax=180, total=2178)) == []


def test_tax_included_invoice_without_tax_line():
    items = [Item("商品A", 1, "", 1100, 1100, 10)]
    assert check(invoice(items=items, subtotal=None, tax=None, total=1100)) == []
    assert check(invoice(items=items, subtotal=None, tax=None, total=1200)) == [
        "明細の合計(1,100円)と合計(1,200円)が合いません"
    ]


def test_duplicates_without_a_number_are_found_by_vendor_date_and_total():
    from invoice_reader.checks import find_duplicates
    from invoice_reader.parser import Invoice

    first = Invoice(file="a.pdf", vendor="A社", date="2026-01-01", total=1000)
    again = Invoice(file="b.pdf", vendor="A社", date="2026-01-01", total=1000)
    other = Invoice(file="c.pdf", vendor="A社", date="2026-01-01", total=2000)
    no_vendor = Invoice(file="d.pdf", date="2026-01-01", total=1000)
    find_duplicates([first, again, other, no_vendor])
    assert first.issues == [] and other.issues == [] and no_vendor.issues == []
    assert again.issues == ["同じ請求書がすでにあります(a.pdf と、取引先・請求日・合計が同じ)"]


def test_registration_number_must_be_t_and_13_digits():
    assert check(invoice(registration="T123")) == ["登録番号(T+13桁)が見つかりません"]
