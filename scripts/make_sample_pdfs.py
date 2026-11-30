"""架空の請求書PDF(レイアウト違いの3種類)を sample/pdf/ に作る。

会社名・住所・番号・金額はすべて作りもので、実在のものとは関係ありません。

使い方:
    pip install reportlab
    python scripts/make_sample_pdfs.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sample" / "pdf"
FONT = "HeiseiKakuGo-W5"
WIDTH, HEIGHT = A4
LEFT, RIGHT = 20 * mm, WIDTH - 20 * mm

pdfmetrics.registerFont(UnicodeCIDFont(FONT))


def yen(value: int) -> str:
    return f"{value:,}"


def new_page(name: str, title: str) -> canvas.Canvas:
    c = canvas.Canvas(str(OUT / name), pagesize=A4)
    c.setTitle(title)
    c.setAuthor("サンプル")
    return c


def text(c, x, y, value, size=10, align="left"):
    c.setFont(FONT, size)
    if align == "right":
        c.drawRightString(x, y, value)
    elif align == "center":
        c.drawCentredString(x, y, value)
    else:
        c.drawString(x, y, value)


def ruled_table(c, top, columns, rows, row_height=8 * mm):
    """罫線つきの表を描く。columns は (見出し, 右端のx座標, 文字のそろえ方)。"""
    edges = [LEFT] + [right for _, right, _ in columns]
    y = top
    c.setLineWidth(0.6)
    c.setFillGray(0.92)
    c.rect(LEFT, y - row_height, edges[-1] - LEFT, row_height, stroke=0, fill=1)
    c.setFillGray(0)
    for line in [["見出し"] + [h for h, _, _ in columns]] + rows:
        is_header = line[0] == "見出し"
        cells = line[1:] if is_header else line
        for index, value in enumerate(cells):
            left, right = edges[index], edges[index + 1]
            align = "center" if is_header else columns[index][2]
            x = {"left": left + 2 * mm, "right": right - 2 * mm, "center": (left + right) / 2}[align]
            text(c, x, y - row_height + 2.6 * mm, value, 10, align)
        c.line(LEFT, y, edges[-1], y)
        y -= row_height
    c.line(LEFT, y, edges[-1], y)
    for x in edges:
        c.line(x, top, x, y)
    return y


def totals(c, y, lines, label_x, value_x):
    for label, value in lines:
        text(c, label_x, y, label, 10, "right")
        text(c, value_x, y, value, 10, "right")
        y -= 6.5 * mm
    return y


def invoice_a(name: str = "invoice_a_standard.pdf"):
    """よくある形:罫線つきの表、税率は10%のみ。"""
    c = new_page(name, "請求書(サンプルA)")
    text(c, WIDTH / 2, HEIGHT - 25 * mm, "請 求 書", 20, "center")
    text(c, RIGHT, HEIGHT - 38 * mm, "請求書番号: INV-2026-1105", 10, "right")
    text(c, RIGHT, HEIGHT - 44 * mm, "請求日: 2026年11月5日", 10, "right")

    text(c, LEFT, HEIGHT - 52 * mm, "株式会社見本ストア 御中", 13)
    c.line(LEFT, HEIGHT - 54 * mm, LEFT + 75 * mm, HEIGHT - 54 * mm)
    text(c, LEFT, HEIGHT - 62 * mm, "下記のとおりご請求申し上げます。", 9)

    text(c, RIGHT, HEIGHT - 58 * mm, "株式会社サンプル商事", 11, "right")
    text(c, RIGHT, HEIGHT - 64 * mm, "〒000-0000 東京都架空区見本町1-2-3", 9, "right")
    text(c, RIGHT, HEIGHT - 69 * mm, "TEL 03-0000-0000", 9, "right")
    text(c, RIGHT, HEIGHT - 74 * mm, "登録番号: T9999999999991", 9, "right")

    text(c, LEFT, HEIGHT - 86 * mm, "ご請求金額", 11)
    text(c, LEFT + 70 * mm, HEIGHT - 86 * mm, "¥83,600(税込)", 15, "right")
    c.line(LEFT, HEIGHT - 88 * mm, LEFT + 72 * mm, HEIGHT - 88 * mm)

    columns = [("品名", LEFT + 90 * mm, "left"), ("数量", LEFT + 115 * mm, "right"),
               ("単価", LEFT + 140 * mm, "right"), ("金額", RIGHT, "right")]
    rows = [
        ["梱包用ダンボール 100サイズ", "200", "120", "24,000"],
        ["緩衝材ロール 30m", "15", "1,800", "27,000"],
        ["OPPテープ 48mm×100m", "50", "260", "13,000"],
        ["宅配ビニール袋 A4", "1,000", "12", "12,000"],
    ]
    y = ruled_table(c, HEIGHT - 98 * mm, columns, rows)
    y = totals(c, y - 8 * mm, [("小計", "76,000"), ("消費税(10%)", "7,600"), ("合計", "83,600")],
               LEFT + 140 * mm, RIGHT - 2 * mm)

    text(c, LEFT, y - 8 * mm, "お支払期限: 2026年11月30日", 10)
    text(c, LEFT, y - 14 * mm, "お振込先: サンプル銀行 見本支店 普通 0000000 カ)サンプルシヨウジ", 9)
    c.save()


def invoice_b():
    """罫線のない表、軽減税率(8%)と10%が混ざる形。"""
    c = new_page("invoice_b_mixed_tax.pdf", "御請求書(サンプルB)")
    text(c, LEFT, HEIGHT - 25 * mm, "御 請 求 書", 18)
    text(c, RIGHT, HEIGHT - 22 * mm, "No. 20261110-03", 10, "right")
    text(c, RIGHT, HEIGHT - 28 * mm, "発行日 2026/11/10", 10, "right")

    text(c, LEFT, HEIGHT - 42 * mm, "株式会社見本ストア 様", 12)
    text(c, RIGHT, HEIGHT - 42 * mm, "有限会社テスト食品", 11, "right")
    text(c, RIGHT, HEIGHT - 48 * mm, "〒000-0000 神奈川県架空市試験町4-5-6", 9, "right")
    text(c, RIGHT, HEIGHT - 53 * mm, "登録番号 T9999999999992", 9, "right")

    text(c, LEFT, HEIGHT - 60 * mm, "毎度ありがとうございます。下記のとおりご請求いたします。", 9)

    xs = {"内容": LEFT, "数量": LEFT + 92 * mm, "単位": LEFT + 104 * mm,
          "単価": LEFT + 128 * mm, "金額": LEFT + 152 * mm, "税率": RIGHT}
    y = HEIGHT - 72 * mm
    for label, x in xs.items():
        align = "left" if label == "内容" else ("center" if label == "単位" else "right")
        text(c, x, y, label, 10, align)
    c.setLineWidth(0.8)
    c.line(LEFT, y - 2 * mm, RIGHT, y - 2 * mm)
    rows = [
        ["有機コーヒー豆 1kg ※", "24", "袋", "2,100", "50,400", "8%"],
        ["ドリップバッグ 50個入 ※", "30", "箱", "1,480", "44,400", "8%"],
        ["ギフト用化粧箱", "60", "個", "180", "10,800", "10%"],
        ["配送料", "1", "式", "1,500", "1,500", "10%"],
    ]
    y -= 9 * mm
    for row in rows:
        for (label, x), value in zip(xs.items(), row):
            align = "left" if label == "内容" else ("center" if label == "単位" else "right")
            text(c, x, y, value, 10, align)
        y -= 7.5 * mm
    c.setLineWidth(0.4)
    c.line(LEFT, y + 4 * mm, RIGHT, y + 4 * mm)

    y = totals(c, y - 4 * mm, [
        ("小計", "107,100"),
        ("8%対象 94,800 消費税", "7,584"),
        ("10%対象 12,300 消費税", "1,230"),
        ("合計", "115,914"),
    ], LEFT + 128 * mm, LEFT + 152 * mm)
    text(c, LEFT, y - 4 * mm, "※は軽減税率(8%)の対象です。", 9)
    text(c, LEFT, y - 12 * mm, "お支払期限 2026/12/10", 10)
    c.save()


def invoice_c():
    """納品書を兼ねた伝票。和暦の日付、登録番号なし、合計に計算違いがある例。"""
    c = new_page("invoice_c_delivery_slip.pdf", "納品書兼請求書(サンプルC)")
    text(c, WIDTH / 2, HEIGHT - 24 * mm, "納品書 兼 請求書", 17, "center")
    text(c, LEFT, HEIGHT - 38 * mm, "株式会社見本ストア 御中", 12)
    text(c, RIGHT, HEIGHT - 36 * mm, "伝票番号 D-00428", 10, "right")
    text(c, RIGHT, HEIGHT - 42 * mm, "令和8年11月18日", 10, "right")

    text(c, RIGHT, HEIGHT - 54 * mm, "合同会社デモ物流", 11, "right")
    text(c, RIGHT, HEIGHT - 60 * mm, "〒000-0000 埼玉県架空市倉庫町7-8-9", 9, "right")
    text(c, RIGHT, HEIGHT - 65 * mm, "TEL 048-000-0000", 9, "right")

    columns = [("摘要", LEFT + 88 * mm, "left"), ("数量", LEFT + 112 * mm, "right"),
               ("単価", LEFT + 140 * mm, "right"), ("金額", RIGHT, "right")]
    rows = [
        ["倉庫保管料 11月分", "1", "45,000", "45,000"],
        ["ピッキング作業料", "320", "85", "27,200"],
        ["出荷梱包作業料", "320", "60", "19,200"],
        ["資材費", "1", "6,400", "6,400"],
    ]
    y = ruled_table(c, HEIGHT - 76 * mm, columns, rows)
    # 正しい合計は 107,580 円。検算で見つける例として、わざと 1,000 円多くしている
    y = totals(c, y - 8 * mm, [("小計", "97,800"), ("消費税", "9,780"), ("合計", "108,580")],
               LEFT + 140 * mm, RIGHT - 2 * mm)
    text(c, LEFT, y - 6 * mm, "上記のとおり納品いたしました。お支払いは月末までにお願いいたします。", 9)
    c.save()


def invoice_d():
    """紙をスキャンしただけのPDF:中身は1枚の画像で、文字の情報がない(読み取りの対象外)。"""
    import tempfile

    import pdfplumber

    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / "scan.png"
        with pdfplumber.open(OUT / "invoice_b_mixed_tax.pdf") as pdf:
            pdf.pages[0].to_image(resolution=110, antialias=True).save(str(image))
        c = canvas.Canvas(str(OUT / "invoice_d_scanned.pdf"), pagesize=A4)
        c.setTitle("スキャンした請求書(サンプルD)")
        # 少し傾けて、紙を機械に通したときのずれを再現する
        c.translate(WIDTH / 2, HEIGHT / 2)
        c.rotate(1.2)
        c.drawImage(str(image), -WIDTH / 2 + 3 * mm, -HEIGHT / 2 - 2 * mm, width=WIDTH, height=HEIGHT)
        c.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    invoice_a()
    invoice_b()
    invoice_c()
    invoice_d()
    # 同じ請求書がもう一度届いた、という例(重複の検査を見せるため)
    invoice_a("invoice_e_sent_twice.pdf")
    print("サンプルPDFを5件作成しました:", OUT)


if __name__ == "__main__":
    main()
