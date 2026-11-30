"""フォルダ内の請求書PDFをまとめて読み取り、CSVにする。

使い方:
    python -m invoice_reader.main --input inbox --output output
    python -m invoice_reader.main --input sample/pdf --output trial   # サンプルで試す
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import notify
from .checks import check, find_duplicates
from .locate import locate
from .output import status_of, write_all
from .parser import Invoice, parse_invoice
from .pdf import NoTextError, extract_lines, extract_text, save_preview

log = logging.getLogger("invoice_reader")
JST = ZoneInfo("Asia/Tokyo")


def load_dotenv(path: Path) -> None:
    """手元で動かすとき用。.env の内容を環境変数に読み込む(設定済みの値は上書きしない)。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def read_one(path: Path) -> Invoice:
    """1枚を読み取る。開けないPDFや文字のないPDFでも止めず、確認事項として残す。"""
    try:
        invoice = parse_invoice(extract_text(path), path.name)
        invoice.issues = check(invoice)
        try:
            invoice.boxes = locate(invoice, extract_lines(path))
        except Exception:  # noqa: BLE001 - 位置が分からなくても、読み取りの結果は残す
            log.warning("読み取った位置を調べられませんでした: %s", path.name)
    except NoTextError as error:
        invoice = Invoice(file=path.name, issues=[str(error)], unreadable="no_text")
    except Exception as error:  # noqa: BLE001 - 1枚の失敗で全体を止めない
        log.exception("読み取りに失敗しました: %s", path.name)
        invoice = Invoice(file=path.name, issues=[f"PDFを開けませんでした({type(error).__name__})"])
    return invoice


def read_folder(folder: str | Path) -> list[Invoice]:
    paths = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() == ".pdf")
    invoices = [read_one(path) for path in paths]
    find_duplicates(invoices)
    for invoice in invoices:
        log.info(
            "%s: %s(明細 %s行%s)",
            invoice.file,
            status_of(invoice),
            len(invoice.items),
            "、" + " / ".join(invoice.issues) if invoice.issues else "",
        )
    return invoices


def run(args: argparse.Namespace) -> int:
    input_dir = Path(args.input)
    if not input_dir.is_dir():
        raise RuntimeError(f"入力フォルダが見つかりません: {input_dir}")

    invoices = read_folder(input_dir)
    processed_at = datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    write_all(args.output, invoices, args.mode, processed_at)

    if args.previews:
        previews = Path(args.previews)
        previews.mkdir(parents=True, exist_ok=True)
        for invoice in invoices:
            source = input_dir / invoice.file
            try:
                save_preview(source, previews / (source.stem + ".png"))
            except Exception:  # noqa: BLE001 - 画像が作れなくても変換結果は残す
                log.warning("プレビュー画像を作れませんでした: %s", invoice.file)

    unsupported = sum(1 for i in invoices if i.unreadable)
    needs_check = sum(1 for i in invoices if i.issues and not i.unreadable)
    log.info(
        "完了: %s件を処理(OK %s件 / 要確認 %s件 / 対象外 %s件)",
        len(invoices), len(invoices) - needs_check - unsupported, needs_check, unsupported,
    )

    message = notify.build_message(invoices)
    if message and args.notify:
        notify.send(
            message,
            slack_url=os.environ.get("SLACK_WEBHOOK_URL", ""),
            discord_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="請求書・伝票PDFのデータ化")
    parser.add_argument("--input", default="inbox", help="PDFを入れたフォルダ")
    parser.add_argument("--output", default="output", help="CSVを書き出すフォルダ")
    parser.add_argument("--previews", help="1ページ目の画像を書き出すフォルダ(省略可)")
    parser.add_argument("--mode", default="real", choices=["real", "sample"], help="画面の注記用")
    parser.add_argument("--notify", action="store_true", help="結果をSlack/Discordに通知する")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    load_dotenv(Path(".env"))

    try:
        return run(args)
    except Exception as error:  # noqa: BLE001 - 想定外の失敗も通知してから終了する
        log.exception("処理が途中で止まりました")
        if args.notify:
            notify.send(
                f"【請求書のデータ化】処理が途中で止まりました\n{error}",
                slack_url=os.environ.get("SLACK_WEBHOOK_URL", ""),
                discord_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
