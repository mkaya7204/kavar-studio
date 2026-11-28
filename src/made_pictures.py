"""D-94 (user 2026-11-29): a post whose product / story has no picture of its own gets one made for it.

The user: "kendilerinin bizzat görselleri yoksa hazır görsel alırız ya da bir yerden görsel oluştursun, alakalı olacak
veya anlattığın konu içeriğine uygun görseller yapıp hem karusellerde hem de Reel'de kullanılır; bu konuyu sadece rehber
konsepti için demiyorum". Every route below was tried on the same three topics (probe 46201532906, sent to the user one
by one) and the user ranked them: "flux, Claude çizimi, kendi modelimiz, hazır görsel, sonrası kafana göre".

    make(topic, folder) -> [{"path", "route", "label"}]   (the first route that gives a usable picture; empty if none)

Every picture is checked (src/picture_gate.py: no real company's logo, no money) and carries its label ON the picture,
on a strip under it: "Temsili görsel" for a made one, the photographer and licence for a ready photo. It is never
presented as the product's real screen (tool / article data: "proof_kind": "illustration", the editor knows it).
No account and no key: every route answered from the cloud without one (11-29)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROUTES = ("flux", "claude", "cpu", "openverse", "sd35", "pollinations")  # the user's order, 11-29
STYLE = ("flat editorial illustration, clean simple shapes, soft modern colours, vertical 4:5 poster composition, "
         "no text, no letters, no words, no logos, no brand marks, no realistic faces")
SVG_PROMPT = ("Write ONE standalone SVG (viewBox 0 0 1080 1350) illustrating: {topic}. Flat editorial style, 5-7 soft "
              "colours, simple clean shapes with some depth (shadows, layers), no text, no letters, no real logos, no "
              "detailed faces. Answer with the SVG only.")
LABEL = "Temsili görsel"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"}


def _gradio(space: str, prompt: str, out: Path, **extra) -> Path | None:
    from gradio_client import Client

    res = Client(space, verbose=False).predict(prompt=prompt, api_name="/infer", **extra)
    p = res[0] if isinstance(res, (list, tuple)) else res
    p = p.get("path") if isinstance(p, dict) else p
    if not p or not Path(p).exists():
        return None
    shutil.copy(p, out)
    return out


def flux(topic: str, out: Path) -> Path | None:
    return _gradio("black-forest-labs/FLUX.1-schnell", f"{topic}. {STYLE}", out, width=864, height=1080)


def sd35(topic: str, out: Path) -> Path | None:  # the Space takes at most 1024 a side (11-29)
    return _gradio("stabilityai/stable-diffusion-3.5-large-turbo", f"{topic}. {STYLE}", out, width=832, height=1024,
                   negative_prompt="text, letters, logo, watermark")


def claude(topic: str, out: Path) -> Path | None:
    from claude_usage import record as record_usage

    exe = None if os.getenv("SCRIPT_WRITER_NO_CLI") else shutil.which("claude")
    if not exe:
        return None
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    proc = subprocess.run([exe, "-p", "--output-format", "json", "--no-session-persistence"],
                          input=SVG_PROMPT.format(topic=topic[:300]), capture_output=True, text=True,
                          encoding="utf-8", timeout=300, env=env)
    record_usage("made_picture", proc.stdout)
    import json
    try:
        text = json.loads(proc.stdout).get("result", "")
    except ValueError:
        text = proc.stdout
    m = re.search(r"<svg.*</svg>", text or "", re.S)
    if not m:
        return None
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page(viewport={"width": 1080, "height": 1350})
            pg.set_content(f"<html><body style='margin:0;background:#fff'>{m.group(0)}</body></html>")
            pg.screenshot(path=str(out))
        finally:
            b.close()
    return out


def cpu(topic: str, out: Path) -> Path | None:
    """A small open model (SD-Turbo) on the runner's own CPU, ~20 s; its packages are installed only when needed."""
    try:
        import torch  # noqa: F401
        import diffusers  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--index-url",
                        "https://download.pytorch.org/whl/cpu", "torch"], timeout=900, check=False)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers", "transformers", "accelerate"],
                       timeout=900, check=False)
    import torch
    from diffusers import AutoPipelineForText2Image

    pipe = AutoPipelineForText2Image.from_pretrained("stabilityai/sd-turbo", torch_dtype=torch.float32)
    img = pipe(prompt=f"{topic}. {STYLE}", num_inference_steps=2, guidance_scale=0.0, width=512, height=640).images[0]
    img.resize((864, 1080)).save(out)
    return out


def openverse(topic: str, out: Path) -> tuple[Path, str] | None:
    """A ready photo with a licence that allows commercial use; the label names the photographer and the licence."""
    import requests

    words = " ".join(re.findall(r"[A-Za-z]{4,}", topic)[:4]) or topic[:40]
    r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=30,
                     params={"q": words, "license_type": "commercial", "page_size": 5, "aspect_ratio": "tall",
                             "mature": "false"})
    for x in (r.json().get("results") or []) if r.ok else []:
        img = requests.get(x["url"], headers=UA, timeout=30)
        if img.ok and img.headers.get("content-type", "").startswith("image"):
            out.write_bytes(img.content)
            return out, f"Görsel: {x.get('creator') or 'Openverse'}, {str(x.get('license', '')).upper()} lisansı"
    return None


def pollinations(topic: str, out: Path) -> Path | None:
    import urllib.parse

    import requests

    r = requests.get(f"https://image.pollinations.ai/prompt/{urllib.parse.quote(f'{topic}. {STYLE}')}",
                     params={"width": 864, "height": 1080, "nologo": "true", "seed": 7}, timeout=150)
    if r.ok and r.headers.get("content-type", "").startswith("image"):
        out.write_bytes(r.content)
        return out
    return None


def _usable(path: str, folder: Path, topic: str) -> bool:
    """No real company's logo and no money on it (picture_gate); unanswered = kept, the editor still looks."""
    import picture_gate

    infos = picture_gate.inspect([path], folder, topic)
    if not infos:
        return True
    info = infos[0]
    return info.get("kind") != "logo" and not info.get("money")


def make(topic: str, folder: Path | str, routes: tuple[str, ...] = ROUTES) -> list[dict]:
    """The first route, in the user's order, that gives a usable picture for `topic` (one English sentence)."""
    from guide_pictures import stamp

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    makers = {"flux": flux, "claude": claude, "cpu": cpu, "openverse": openverse, "sd35": sd35,
              "pollinations": pollinations}
    for route in routes:
        start = time.time()
        out = folder / f"made_{route}.png"
        label = LABEL
        try:
            got = makers[route](topic, out)
        except Exception as exc:  # noqa: BLE001  one route failing never stops the next
            print(f"   [made] {route}: {type(exc).__name__} {str(exc)[:120]}")
            continue
        if isinstance(got, tuple):
            got, label = got
        if not got or not Path(got).exists():
            print(f"   [made] {route}: no picture")
            continue
        from PIL import Image
        with Image.open(got) as im:  # webp from the Spaces: one format for the renderers
            im.convert("RGB").save(out)
        if not _usable(str(out), folder, topic):
            print(f"   [made] {route}: refused by the picture check (logo or money)")
            continue
        stamp(str(out), label)
        print(f"   [made] {route}: OK in {time.time() - start:.0f}s ({label})")
        return [{"path": str(out), "route": route, "label": label}]
    print("   [made] no route gave a usable picture")
    return []
