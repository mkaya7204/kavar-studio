"""User 12-05 ("görsel kotası bu kadar sınırlı ... kaggle denesen"): made pictures on Kaggle's free GPU."""
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import kaggle_draw  # noqa: E402


def test_kernel_gets_the_prompts_and_a_private_gpu(tmp_path):
    kaggle_draw.kernel_files({"audio_new": "Pages turn into sound waves. it's 'quoted'"}, tmp_path, "someone")
    code = (tmp_path / "draw.py").read_text(encoding="utf-8")
    ast.parse(code)  # the filled-in kernel is still valid Python
    assert "__PROMPTS__" not in code and "Pages turn into sound waves" in code and "[896, 1120]" in code
    meta = json.loads((tmp_path / "kernel-metadata.json").read_text(encoding="utf-8"))
    assert meta["id"] == "someone/kavar-flux" and meta["title"] == "kavar-flux"
    assert meta["is_private"] is True and meta["enable_gpu"] is True and meta["enable_internet"] is True


def test_status_words():
    assert kaggle_draw.status_word('a/kavar-flux has status "KernelWorkerStatus.COMPLETE"') == "complete"
    assert kaggle_draw.status_word('has status "KernelWorkerStatus.ERROR"') == "error"
    assert kaggle_draw.status_word('has status "KernelWorkerStatus.RUNNING"') == "running"


def test_without_keys_nothing_is_faked(tmp_path, monkeypatch):
    monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
    monkeypatch.delenv("KAGGLE_KEY", raising=False)
    monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
    got = kaggle_draw.draw_batch({"a": "x"}, tmp_path)
    assert got == {"a": "kaggle not set up (KAGGLE_USERNAME / KAGGLE_API_TOKEN)"}
    assert not list(tmp_path.glob("*.png"))
