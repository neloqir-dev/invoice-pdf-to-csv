"""PDFから文字情報を取り出す。"""

from __future__ import annotations

from pathlib import Path

import pdfplumber


class NoTextError(ValueError):
    """文字情報のないPDF(紙をスキャンした画像など)。"""


def extract_text(path: str | Path) -> str:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    if not text.strip():
        raise NoTextError("文字情報のないPDFです(紙をスキャンした画像の可能性があります)")
    return text


def extract_lines(path: str | Path) -> list[dict]:
    """1ページ目の各行を、位置つきで取り出す。位置はページの幅・高さに対する割合(0〜1)。"""
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        width, height = float(page.width), float(page.height)
        lines = []
        for line in page.extract_text_lines():
            lines.append(
                {
                    "text": line["text"],
                    "x": line["x0"] / width,
                    "y": line["top"] / height,
                    "w": (line["x1"] - line["x0"]) / width,
                    "h": (line["bottom"] - line["top"]) / height,
                }
            )
    return lines


def save_preview(path: str | Path, out: str | Path, resolution: int = 130) -> None:
    """1ページ目を画像にして保存する(画面で元の請求書を見せるため)。"""
    with pdfplumber.open(path) as pdf:
        pdf.pages[0].to_image(resolution=resolution, antialias=True).save(str(out))
