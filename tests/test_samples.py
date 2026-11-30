"""サンプルPDFを実際に読み取り、期待どおりの結果になるか確かめる。"""

import csv
import json
from pathlib import Path

import pytest

from invoice_reader import main as app
from invoice_reader.main import read_folder, read_one
from invoice_reader.notify import build_message, send
from invoice_reader.output import ITEM_FIELDS, write_all
from invoice_reader.pdf import NoTextError, extract_text

SAMPLES = Path("sample/pdf")


@pytest.fixture(scope="module")
def invoices():
    return {i.file: i for i in read_folder(SAMPLES)}


def test_five_samples_are_read(invoices):
    assert sorted(invoices) == [
        "invoice_a_standard.pdf",
        "invoice_b_mixed_tax.pdf",
        "invoice_c_delivery_slip.pdf",
        "invoice_d_scanned.pdf",
        "invoice_e_sent_twice.pdf",
    ]


def test_scanned_pdf_is_marked_as_out_of_scope(invoices):
    from invoice_reader.output import status_of

    invoice = invoices["invoice_d_scanned.pdf"]
    assert invoice.unreadable == "no_text"
    assert status_of(invoice) == "対象外"
    assert invoice.items == [] and invoice.boxes == {}
    assert "文字情報のないPDF" in invoice.issues[0]


def test_same_invoice_sent_twice_is_flagged_on_the_later_one(invoices):
    from invoice_reader.output import status_of

    assert invoices["invoice_a_standard.pdf"].issues == []
    later = invoices["invoice_e_sent_twice.pdf"]
    assert later.issues == ["同じ請求書がすでにあります(invoice_a_standard.pdf と、取引先・請求書番号が同じ)"]
    assert status_of(later) == "要確認"


def test_each_field_knows_where_it_was_read_from(invoices):
    boxes = invoices["invoice_a_standard.pdf"].boxes
    assert set(boxes) == {"vendor", "number", "date", "due_date", "registration", "subtotal", "tax", "total", "items"}
    assert len(boxes["items"]) == 4 and all(boxes["items"])
    for box in [boxes[k] for k in boxes if k != "items"] + boxes["items"]:
        x, y, w, h = box
        assert 0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h < 0.1
        assert x + w <= 1.0001 and y + h <= 1.0001
    # 明細は上から順に並び、合計は明細より下にある
    tops = [box[1] for box in boxes["items"]]
    assert tops == sorted(tops) and boxes["total"][1] > tops[-1]
    # 読み取れなかった項目(サンプルCの登録番号)には、位置を付けない
    assert "registration" not in invoices["invoice_c_delivery_slip.pdf"].boxes


def test_standard_invoice(invoices):
    invoice = invoices["invoice_a_standard.pdf"]
    assert invoice.vendor == "株式会社サンプル商事"
    assert invoice.number == "INV-2026-1105"
    assert (invoice.date, invoice.due_date) == ("2026-11-05", "2026-11-30")
    assert invoice.registration == "T9999999999991"
    assert [(i.name, i.quantity, i.unit_price, i.amount) for i in invoice.items] == [
        ("梱包用ダンボール 100サイズ", 200, 120, 24000),
        ("緩衝材ロール 30m", 15, 1800, 27000),
        ("OPPテープ 48mm×100m", 50, 260, 13000),
        ("宅配ビニール袋 A4", 1000, 12, 12000),
    ]
    assert (invoice.subtotal, invoice.tax, invoice.total) == (76000, 7600, 83600)
    assert invoice.issues == []


def test_mixed_tax_invoice_without_ruled_lines(invoices):
    invoice = invoices["invoice_b_mixed_tax.pdf"]
    assert invoice.vendor == "有限会社テスト食品"
    assert invoice.number == "20261110-03"
    assert invoice.date == "2026-11-10"
    assert [(i.name, i.unit, i.tax_rate) for i in invoice.items] == [
        ("有機コーヒー豆 1kg", "袋", 8),
        ("ドリップバッグ 50個入", "箱", 8),
        ("ギフト用化粧箱", "個", 10),
        ("配送料", "式", 10),
    ]
    assert (invoice.subtotal, invoice.tax, invoice.total) == (107100, 8814, 115914)
    assert invoice.issues == []


def test_delivery_slip_with_miscalculated_total_is_flagged(invoices):
    invoice = invoices["invoice_c_delivery_slip.pdf"]
    assert invoice.vendor == "合同会社デモ物流"
    assert invoice.number == "D-00428"
    assert invoice.date == "2026-11-18"  # 令和8年11月18日
    assert invoice.issues == [
        "登録番号(T+13桁)が見つかりません",
        "小計+消費税(107,580円)と合計(108,580円)が合いません(差額 +1,000円)",
    ]


def test_csv_and_json_outputs(invoices, tmp_path):
    write_all(tmp_path, list(invoices.values()), "sample", "2026-11-27 09:00")

    raw = (tmp_path / "items.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # Excelで文字化けしないためのBOM
    with open(tmp_path / "items.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ITEM_FIELDS
    assert len(rows) == 16  # 対象外の1枚には明細がない
    assert rows[0]["金額"] == "24000" and rows[0]["税率"] == "10%" and rows[0]["判定"] == "OK"
    assert {r["判定"] for r in rows if r["ファイル名"] == "invoice_c_delivery_slip.pdf"} == {"要確認"}

    with open(tmp_path / "invoices.csv", encoding="utf-8-sig", newline="") as f:
        summary = list(csv.DictReader(f))
    assert [r["判定"] for r in summary] == ["OK", "OK", "要確認", "対象外", "要確認"]
    assert "差額 +1,000円" in summary[2]["確認事項"]

    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["mode"] == "sample"
    assert [i["status"] for i in result["invoices"]] == ["OK", "OK", "要確認", "対象外", "要確認"]
    assert result["invoices"][0]["boxes"]["total"] and result["invoices"][3]["unreadable"] == "no_text"


def test_published_demo_data_matches_the_current_reader(invoices):
    """公開画面のデータが、今のコードで読み取った結果と食い違っていないこと。"""
    published = json.loads(Path("docs/data/result.json").read_text(encoding="utf-8"))
    assert [i["file"] for i in published["invoices"]] == sorted(invoices)
    for entry in published["invoices"]:
        invoice = invoices[entry["file"]]
        assert entry["total"] == invoice.total
        assert entry["issues"] == invoice.issues
        assert len(entry["items"]) == len(invoice.items)


def test_broken_and_textless_pdfs_do_not_stop_the_batch(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf")
    (tmp_path / "notes.txt").write_text("PDF以外は無視する")
    invoice = read_one(tmp_path / "broken.pdf")
    assert invoice.issues and invoice.issues[0].startswith("PDFを開けませんでした")
    assert [i.file for i in read_folder(tmp_path)] == ["broken.pdf"]


def test_pdf_without_text_is_reported(tmp_path, monkeypatch):
    class Page:
        def extract_text(self):
            return ""

    class Pdf:
        pages = [Page()]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("invoice_reader.pdf.pdfplumber.open", lambda path: Pdf())
    with pytest.raises(NoTextError):
        extract_text(tmp_path / "scan.pdf")
    invoice = read_one(tmp_path / "scan.pdf")
    assert invoice.issues == ["文字情報のないPDFです(紙をスキャンした画像の可能性があります)"]


def test_command_line_run_writes_outputs(tmp_path):
    code = app.main(["--input", str(SAMPLES), "--output", str(tmp_path / "out"), "--mode", "sample"])
    assert code == 0
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"items.csv", "invoices.csv", "result.json"}


def test_missing_input_folder_fails(tmp_path):
    assert app.main(["--input", str(tmp_path / "none"), "--output", str(tmp_path / "out")]) == 1


def test_notification_message_lists_only_invoices_to_check(invoices):
    message = build_message(list(invoices.values()))
    lines = message.splitlines()
    assert lines[0] == "【請求書のデータ化】5件を処理しました(要確認 2件、対象外 1件)"
    assert lines[1] == "⚠ invoice_c_delivery_slip.pdf(合同会社デモ物流)"
    assert lines[4] == "⚠ invoice_e_sent_twice.pdf(株式会社サンプル商事)"
    assert lines[6:] == ["✕ invoice_d_scanned.pdf(読み取りの対象外)", "・文字情報のないPDFです(紙をスキャンした画像の可能性があります)"]
    assert build_message([i for i in invoices.values() if not i.issues]).splitlines() == ["【請求書のデータ化】2件を処理しました(要確認 0件)"]
    assert build_message([]) is None


def test_send_posts_to_registered_destinations():
    sent = []
    failed = send("本文", slack_url="https://hooks.slack.example/x", post_json=lambda u, p: sent.append((u, p)))
    assert failed == []
    assert sent == [("https://hooks.slack.example/x", {"text": "本文"})]
