"""GitHub上の自動変換(convert.yml)で、PDFがあるかどうかの判断が正しいかを確かめる。"""

import os
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(".github/workflows/convert.yml")


def ready_script() -> str:
    """「変換するPDFがあるか確認する」で動く命令を、設定ファイルからそのまま取り出す。"""
    step = WORKFLOW.read_text(encoding="utf-8").split("id: ready\n", 1)[1]
    return textwrap.dedent(step.split("run: |\n", 1)[1].split("\n\n", 1)[0])


@pytest.mark.parametrize(
    "files, expected",
    [
        (["a.pdf"], "ready=true"),
        (["A.PDF"], "ready=true"),
        (["a.pdf", "B.PDF"], "ready=true"),
        (["請求書 11月.pdf"], "ready=true"),
        ([".gitkeep"], "ready=false"),
        (["memo.txt"], "ready=false"),
    ],
)
def test_conversion_starts_when_any_pdf_is_in_the_inbox(tmp_path, files, expected):
    (tmp_path / "inbox").mkdir()
    for name in files:
        (tmp_path / "inbox" / name).touch()
    output = tmp_path / "github_output"
    subprocess.run(
        ["bash", "-e", "-c", ready_script()],
        cwd=tmp_path, env={**os.environ, "GITHUB_OUTPUT": str(output)}, check=True, capture_output=True,
    )
    assert output.read_text(encoding="utf-8").strip() == expected


def test_push_of_either_extension_starts_the_workflow():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert '- "inbox/**.pdf"' in text and '- "inbox/**.PDF"' in text
