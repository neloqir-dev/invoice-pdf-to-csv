"""CSVの中の文字が表計算ソフトで式として動かないことと、通知先のURLが記録に出ないことを確かめる。"""

import csv
import logging

import pytest

from invoice_reader.notify import send
from invoice_reader.output import write_all
from invoice_reader.parser import Invoice, Item


@pytest.mark.parametrize(
    "name, written",
    [("=1+1", "'=1+1"), ("+a", "'+a"), ("-a", "'-a"), ("@SUM(A1)", "'@SUM(A1)"), ("\t=1", "'\t=1"), ("-200", "-200"), ("お茶", "お茶")],
)
def test_formulas_are_disabled_in_both_csv_files(tmp_path, name, written):
    invoice = Invoice(file="a.pdf", vendor=name, items=[Item(name, 1, "", -200, -200, 10)])
    write_all(tmp_path, [invoice], "real", "2026-12-28 09:00")
    rows = {}
    for file in ("items.csv", "invoices.csv"):
        with open(tmp_path / file, encoding="utf-8-sig", newline="") as f:
            rows[file] = next(csv.DictReader(f))
    assert rows["items.csv"]["品名"] == written and rows["invoices.csv"]["取引先"] == written
    assert rows["items.csv"]["金額"] == "-200"  # 数はそのまま


def test_webhook_url_is_not_written_to_the_log(caplog):
    with caplog.at_level(logging.INFO):
        assert send("本文", slack_url="hooks.slack.example/services/DUMMY") == ["Slack"]  # https:// がない
    assert "Slack への通知に失敗しました" in caplog.text
    assert "DUMMY" not in caplog.text
