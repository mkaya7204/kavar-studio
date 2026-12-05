"""D-94 (user 11-29: "hepsiyle örnek aynı görsel yap bakalım hangisi daha iyi, ona göre sıralayabiliriz"): the same three
topics of our recent posts with every free route that needs no new account, and one comparison sheet
(a row per topic, a column per route). Runs in probe.yml's imagegen job; writes out/."""
import json
import re
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

OUT = Path("out")
OUT.mkdir(exist_ok=True)
STYLE = ("flat editorial illustration, clean simple shapes, soft modern colours, vertical 4:5 poster composition, "
         "no text, no letters, no words, no logos, no brand marks, no realistic faces")
TOPICS = [
    {"key": "gemini", "topic": "an AI assistant on a phone places a WhatsApp call and sends a message for the user",
     "photo": "smartphone messaging app"},
    {"key": "meetings", "topic": "an AI assistant listens to a work meeting and writes the notes, a summary and a task "
                                 "list", "photo": "meeting notes laptop"},
    {"key": "scientists", "topic": "scientists in a lab deciding where to draw the line on what AI agents may do",
     "photo": "scientist laboratory computer"},
]
ROUTES = [("1_flux", "1 FLUX demo"), ("2_sd35", "2 SD 3.5 demo"), ("3_pollinations", "3 Pollinations"),
          ("4_cpu", "4 Kendi modelimiz"), ("5_claude", "5 Claude cizimi"), ("6_openverse", "6 Hazir foto")]
LOG: dict = {}


def note(key: str, route: str, msg: str) -> None:
    LOG.setdefault(key, {})[route] = msg
    print(f"{key:11s} {route:12s} {msg}", flush=True)


def space(name: str, route: str, suffix: str, **extra) -> None:
    from gradio_client import Client
    for t in TOPICS:
        start = time.time()
        try:
            res = Client(name, verbose=False).predict(prompt=f"{t['topic']}. {STYLE}", width=864, height=1080,
                                                      api_name="/infer", **extra)
            p = res[0] if isinstance(res, (list, tuple)) else res
            p = p.get("path") if isinstance(p, dict) else p
            shutil.copy(p, OUT / f"{t['key']}_{suffix}.webp")
            note(t["key"], route, f"OK {time.time() - start:.0f}s")
        except Exception as exc:  # noqa: BLE001
            note(t["key"], route, f"{type(exc).__name__} {str(exc)[:120]}")


def pollinations() -> None:
    for t in TOPICS:
        start = time.time()
        q = urllib.parse.quote(f"{t['topic']}. {STYLE}")
        try:
            r = requests.get(f"https://image.pollinations.ai/prompt/{q}",
                             params={"width": 864, "height": 1080, "nologo": "true", "seed": 7}, timeout=150)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                (OUT / f"{t['key']}_3_pollinations.jpg").write_bytes(r.content)
                note(t["key"], "pollinations", f"OK {time.time() - start:.0f}s")
            else:
                note(t["key"], "pollinations", f"HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            note(t["key"], "pollinations", type(exc).__name__)


def cpu() -> None:
    try:
        import torch
        from diffusers import AutoPipelineForText2Image
        pipe = AutoPipelineForText2Image.from_pretrained("stabilityai/sd-turbo", torch_dtype=torch.float32)
        for t in TOPICS:
            start = time.time()
            img = pipe(prompt=f"{t['topic']}. {STYLE}", num_inference_steps=2, guidance_scale=0.0,
                       width=512, height=640).images[0]
            img.save(OUT / f"{t['key']}_4_cpu.png")
            note(t["key"], "cpu", f"OK {time.time() - start:.0f}s")
    except Exception as exc:  # noqa: BLE001
        print("cpu", type(exc).__name__, exc)


def claude() -> None:
    from playwright.sync_api import sync_playwright
    for t in TOPICS:
        start = time.time()
        prompt = (f"Write ONE standalone SVG (viewBox 0 0 1080 1350) illustrating: {t['topic']}. Flat editorial style, "
                  "5-7 soft colours, simple clean shapes with some depth (shadows, layers), no text, no letters, no "
                  "real logos, no detailed faces. Answer with the SVG only.")
        out = subprocess.run(["claude", "-p", "--output-format", "text"], input=prompt, capture_output=True,
                             text=True, timeout=300).stdout
        m = re.search(r"<svg.*</svg>", out, re.S)
        if not m:
            note(t["key"], "claude", "no SVG")
            continue
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1080, "height": 1350})
            pg.set_content(f"<html><body style='margin:0'>{m.group(0)}</body></html>")
            pg.screenshot(path=str(OUT / f"{t['key']}_5_claude.png"))
            b.close()
        note(t["key"], "claude", f"OK {time.time() - start:.0f}s")


def openverse() -> None:
    for t in TOPICS:
        try:
            r = requests.get("https://api.openverse.org/v1/images/",
                             params={"q": t["photo"], "license_type": "commercial", "page_size": 5,
                                     "aspect_ratio": "tall"}, timeout=30)
            for x in (r.json().get("results") or []) if r.ok else []:
                img = requests.get(x["url"], timeout=30)
                if img.ok and img.headers.get("content-type", "").startswith("image"):
                    (OUT / f"{t['key']}_6_openverse.jpg").write_bytes(img.content)
                    note(t["key"], "openverse", f"OK {x.get('license')} by {x.get('creator')}")
                    break
            else:
                note(t["key"], "openverse", f"none ({r.status_code})")
        except Exception as exc:  # noqa: BLE001
            note(t["key"], "openverse", type(exc).__name__)


def sheet() -> None:
    w, h, top = 400, 500, 50
    img = Image.new("RGB", (w * len(ROUTES), top + h * len(TOPICS)), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    for c, (suffix, label) in enumerate(ROUTES):
        d.text((c * w + 12, 10), label, fill="black", font=font)
        for r, t in enumerate(TOPICS):
            files = list(OUT.glob(f"{t['key']}_{suffix}.*"))
            x, y = c * w, top + r * h
            if files:
                im = Image.open(files[0]).convert("RGB")
                im.thumbnail((w - 10, h - 10))
                img.paste(im, (x + (w - im.width) // 2, y + (h - im.height) // 2))
            else:
                d.text((x + 20, y + h // 2), "yok", fill="red", font=font)
    img.save(OUT / "sheet.jpg", quality=88)


if __name__ == "__main__":
    for step in (lambda: space("black-forest-labs/FLUX.1-schnell", "flux", "1_flux"),
                 lambda: space("stabilityai/stable-diffusion-3.5-large-turbo", "sd35", "2_sd35",
                               negative_prompt="text, letters, logo, watermark"),
                 pollinations, cpu, claude, openverse):
        try:
            step()
        except Exception as exc:  # noqa: BLE001  one route never stops the others
            print("route failed:", type(exc).__name__, exc)
    (OUT / "log.json").write_text(json.dumps(LOG, indent=1), encoding="utf-8")
    sheet()
