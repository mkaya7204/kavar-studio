"""Made pictures on Kaggle's free GPU (user 12-05: "başka bir yer bul görsel kotası bu kadar sınırlı olması sıkıntılı
... kaggle denesen"). The free HF ZeroGPU quota drew 3 FLUX pictures a day (probe 47510365244); Kaggle gives a free
T4 for ~30 h a week. One kernel run draws a whole batch, because starting it and loading FLUX takes minutes.

draw_batch({key: prompt}, folder) pushes scripts/kaggle_flux/draw.py with the prompts filled in, waits for the run on
Kaggle (this runs in the cloud job, never on the PC) and downloads <key>.png. Needs KAGGLE_USERNAME and KAGGLE_API_TOKEN
(GitHub secrets; the old KAGGLE_KEY works too). Returns {key: status}; a missing picture is never faked."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

DRAW = Path(__file__).resolve().parent.parent / "scripts" / "kaggle_flux" / "draw.py"
SLUG = "kavar-flux"
SIZE = (896, 1120)  # 4:5, both sides a multiple of 16 for FLUX


def ready() -> bool:
    """Kaggle's new API token (KAGGLE_API_TOKEN, CLI >= 1.8) or the old kaggle.json key (KAGGLE_KEY), plus the user."""
    key = os.getenv("KAGGLE_API_TOKEN") or os.getenv("KAGGLE_KEY")
    return bool(os.getenv("KAGGLE_USERNAME") and key and shutil.which("kaggle"))


def kernel_files(prompts: dict[str, str], folder: Path, user: str) -> None:
    code = DRAW.read_text(encoding="utf-8")
    code = code.replace("__PROMPTS__", json.dumps(prompts, ensure_ascii=False).replace("'''", "")) \
               .replace("__SIZE__", json.dumps(list(SIZE)))
    (folder / "draw.py").write_text(code, encoding="utf-8")
    meta = {"id": f"{user}/{SLUG}", "title": SLUG, "code_file": "draw.py", "language": "python",
            "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
            "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}
    (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def _kaggle(*args: str, timeout: int = 120) -> str:
    proc = subprocess.run(["kaggle", *args], capture_output=True, text=True, timeout=timeout)
    return (proc.stdout + proc.stderr).strip()


def status_word(text: str) -> str:
    m = re.search(r"(complete|error|running|queued|cancel\w*)", text.lower())
    return m.group(1) if m else "unknown"


def draw_batch(prompts: dict[str, str], folder: Path, wait_min: int = 45) -> dict[str, str]:
    if not prompts:
        return {}
    if not ready():
        return {k: "kaggle not set up (KAGGLE_USERNAME / KAGGLE_API_TOKEN)" for k in prompts}
    user = os.environ["KAGGLE_USERNAME"]
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        kernel_files(prompts, Path(tmp), user)
        pushed = _kaggle("kernels", "push", "-p", tmp)
    print(f"   [kaggle] push: {pushed[-300:]}", flush=True)
    if "error" in pushed.lower() and "successfully" not in pushed.lower():
        return {k: f"kaggle push failed: {pushed[-160:]}" for k in prompts}
    deadline, word = time.time() + wait_min * 60, "queued"
    time.sleep(60)
    while time.time() < deadline:
        word = status_word(_kaggle("kernels", "status", f"{user}/{SLUG}"))
        if word in ("complete", "error") or word.startswith("cancel"):
            break
        time.sleep(30)
    print(f"   [kaggle] run ended: {word}", flush=True)
    got = _kaggle("kernels", "output", f"{user}/{SLUG}", "-p", str(folder), timeout=600)
    print(f"   [kaggle] output: {got[-200:]}", flush=True)
    result = {}
    res = folder / "result.json"
    if res.exists():
        result = json.loads(res.read_text(encoding="utf-8"))
        print(f"   [kaggle] {json.dumps({k: v for k, v in result.items() if k != 'pictures'})[:600]}", flush=True)
    out = {}
    for key in prompts:
        note = result.get("pictures", {}).get(key) or result.get("error", f"no picture (run {word})")[-160:]
        out[key] = note if (folder / f"{key}.png").exists() or not note.startswith("OK") else "OK but not downloaded"
    return out
