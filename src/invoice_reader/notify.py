"""SlackとDiscordへの通知(どちらもWebhook)。変換の結果を知らせる。"""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Callable

from .parser import Invoice
from .retry import call_with_retry, describe_error

log = logging.getLogger(__name__)

DISCORD_LIMIT = 1900  # Discordは1通2,000文字まで
USER_AGENT = "invoice-pdf-to-csv/1.0"


def build_message(invoices: list[Invoice]) -> str | None:
    """通知文を作る。処理したPDFがなければ None(通知しない)。"""
    if not invoices:
        return None
    unsupported = [i for i in invoices if i.unreadable]
    needs_check = [i for i in invoices if i.issues and not i.unreadable]
    head = f"【請求書のデータ化】{len(invoices)}件を処理しました(要確認 {len(needs_check)}件"
    lines = [head + (f"、対象外 {len(unsupported)}件)" if unsupported else ")")]
    for invoice in needs_check:
        lines.append(f"⚠ {invoice.file}({invoice.vendor or '取引先不明'})")
        lines.extend(f"・{issue}" for issue in invoice.issues)
    for invoice in unsupported:
        lines.append(f"✕ {invoice.file}(読み取りの対象外)")
        lines.extend(f"・{issue}" for issue in invoice.issues)
    return "\n".join(lines)


def http_post_json(url: str, payload: dict, timeout: float = 15.0) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout):
        pass


def send(
    text: str,
    *,
    slack_url: str = "",
    discord_url: str = "",
    post_json: Callable[[str, dict], None] = http_post_json,
    sleep: Callable[[float], None] | None = None,
) -> list[str]:
    """登録されている宛先すべてに送る。送れなかった宛先の名前を返す。"""
    targets = []
    if slack_url:
        targets.append(("Slack", slack_url, {"text": text}))
    if discord_url:
        content = text if len(text) <= DISCORD_LIMIT else text[:DISCORD_LIMIT] + "\n…(以下省略)"
        targets.append(("Discord", discord_url, {"content": content}))
    if not targets:
        log.info("通知先が未登録のため、通知は送りません")
        return []

    retry_options = {"sleep": sleep} if sleep else {}
    failed: list[str] = []
    for name, url, payload in targets:
        try:
            call_with_retry(lambda: post_json(url, payload), **retry_options)
            log.info("%s に通知しました", name)
        except Exception as error:  # noqa: BLE001 - 通知の失敗で全体を止めない
            log.error("%s への通知に失敗しました(%s)", name, describe_error(error))
            failed.append(name)
    return failed
