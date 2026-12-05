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

# the user's order, 11-29; #60 (user 12-05 "onay veriyorum"): Cloudflare first (5/5 in 3-5 s, probe 47533414296)
ROUTES = ("cloudflare", "flux", "claude", "cpu", "openverse", "sd35", "pollinations")
# #52 (user 12-04 "başla", after 11-29: "okuyucunun kafasında canlanması için ... gerçek örnekler inceleyip"): one fixed
# style block at the END of every prompt, so the pictures read as one series (BFL prompting guide: a fixed style tag
# keeps a series together; hex colours hold the palette) in the carousels' own colours (paper / ink / accent)
STYLE = ("flat editorial illustration in the style of a magazine spot illustration, one clear focal subject, simple "
         "bold shapes, generous empty background, soft grain, limited palette of warm off-white #f7f7f5, near-black "
         "#17130f and coral orange #ff6b3d with one muted blue, vertical 4:5 composition, no text, no letters, no "
         "words, no numbers, no logos, no brand marks, no realistic faces")
# #52: what editorial illustrators do before drawing (idea first: list the words around the story's point, pick ONE
# simple visual metaphor or the real everyday moment, simple composition) and what Better Images of AI asks for (no
# white robots, glowing brains, falling code; show the people and the real task). Until 12-04 the model got only
# "Product: headline" and drew a generic scene of it.
BRIEF_PROMPT = """A post on an Instagram page about AI products has no picture of its own. Think of ONE simple picture
that reminds the reader of the topic at a glance, so the screen is not empty (user 11-29 / 12-05: it only has to recall
the topic, it is not a real screen). No prices or money in it (the page never shows prices).

Story: {topic}
Details: {context}

Answer with JSON only: {{"idea": "<the idea in one short Turkish sentence>", "scene": "<the scene for the image model in
English, 25-60 words: subject, action, setting, composition>"}}"""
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


def cloudflare(topic: str, out: Path) -> Path | None:
    """FLUX.1-schnell on Cloudflare Workers AI's free daily allowance (user 12-05 opened the account; secrets
    CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN)."""
    import base64

    import requests

    account, token = os.getenv("CLOUDFLARE_ACCOUNT_ID"), os.getenv("CLOUDFLARE_API_TOKEN")
    if not (account and token):
        return None
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell",
                      headers={"Authorization": f"Bearer {token}"}, json={"prompt": f"{topic}. {STYLE}"[:2048], "steps": 8},
                      timeout=120)
    if not r.ok:
        print(f"   [made] cloudflare: HTTP {r.status_code} {r.text[:160]}")
        return None
    image = (r.json().get("result") or {}).get("image")
    if not image:
        return None
    out.write_bytes(base64.b64decode(image))
    return out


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
    """Only the locked no-prices rule (§1.1): no money on it. User 12-05 ("sahte görsel konulmayacak ... şu görseller
    konulmayacak diye salak salak şeyler"): nothing else refuses a made picture; unanswered = kept."""
    import picture_gate

    infos = picture_gate.inspect([path], folder, topic)
    return not infos or not infos[0].get("money")


def _ask_claude(prompt: str) -> str:
    """Claude Code's answer text ("" without the CLI or on any failure)."""
    import json

    from claude_usage import record as record_usage

    exe = None if os.getenv("SCRIPT_WRITER_NO_CLI") else shutil.which("claude")
    if not exe:
        return ""
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        proc = subprocess.run([exe, "-p", "--output-format", "json", "--no-session-persistence"], input=prompt,
                              capture_output=True, text=True, encoding="utf-8", timeout=180, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    record_usage("made_picture_brief", proc.stdout)
    try:
        return json.loads(proc.stdout).get("result", "") or ""
    except ValueError:
        return proc.stdout or ""


def brief(topic: str, context: str = "") -> dict:
    """#52: the idea before the drawing. {"idea": Turkish line, "scene": English scene}; {} when Claude gives none
    (the routes then draw the topic itself, as before)."""
    import json

    text = _ask_claude(BRIEF_PROMPT.format(topic=topic[:300], context=(context or "-")[:900]))
    m = re.search(r"\{.*\}", text, re.S)
    try:
        got = json.loads(m.group(0)) if m else {}
    except ValueError:
        got = {}
    scene = str(got.get("scene", "")).strip()
    if not scene:
        print("   [made] brief: none; drawing the topic itself")
        return {}
    print(f"   [made] idea: {got.get('idea', '')} | scene: {scene[:160]}")
    return {"idea": str(got.get("idea", "")).strip(), "scene": scene}


ATTEMPTS: list[str] = []  # #60 watch: every route's result in this run ("cloudflare OK 6s"), read by made_watch


def make(topic: str, folder: Path | str, routes: tuple[str, ...] = ROUTES, context: str = "") -> list[dict]:
    """The first route, in the user's order, that gives a usable picture for `topic` (one English sentence). #52: the
    drawing routes draw the art director's scene (`brief`), the free-photo route still searches the topic's words."""
    from guide_pictures import stamp

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    makers = {"cloudflare": cloudflare, "flux": flux, "claude": claude, "cpu": cpu, "openverse": openverse, "sd35": sd35,
              "pollinations": pollinations}
    idea = brief(topic, context) if any(r != "openverse" for r in routes) else {}
    for route in routes:
        start = time.time()
        out = folder / f"made_{route}.png"
        label = LABEL
        try:
            got = makers[route](topic if route == "openverse" else idea.get("scene", topic), out)
        except Exception as exc:  # noqa: BLE001  one route failing never stops the next
            print(f"   [made] {route}: {type(exc).__name__} {str(exc)[:120]}")
            ATTEMPTS.append(f"{route} error {type(exc).__name__} {str(exc)[:80]}")
            continue
        if isinstance(got, tuple):
            got, label = got
        if not got or not Path(got).exists():
            print(f"   [made] {route}: no picture")
            ATTEMPTS.append(f"{route} no picture {time.time() - start:.0f}s")
            continue
        from PIL import Image
        with Image.open(got) as im:  # webp from the Spaces: one format for the renderers
            im.convert("RGB").save(out)
        if not _usable(str(out), folder, topic):
            print(f"   [made] {route}: refused: money on it (no prices, §1.1)")
            ATTEMPTS.append(f"{route} refused (money)")
            continue
        stamp(str(out), label)
        print(f"   [made] {route}: OK in {time.time() - start:.0f}s ({label})")
        ATTEMPTS.append(f"{route} OK {time.time() - start:.0f}s")
        return [{"path": str(out), "route": route, "label": label, "idea": idea.get("idea", "")}]
    print("   [made] no route gave a usable picture")
    return []


def for_lines(lines: list[str], folder: Path | str, topic: str = "", context: str = "") -> list[str]:
    """#60 (user 12-05: "o sürede adı geçen birşeyi ... görseller üretip koymalısın"): one picture per spoken sentence /
    slide, drawn from that sentence. A sentence with no picture takes the one before it; [] when none was made."""
    paths: list[str] = []
    for i, line in enumerate(lines, 1):
        got = make(line.replace("**", "")[:300], Path(folder) / f"line{i}",
                   context=f"Topic: {topic}. {context}"[:900])
        paths.append(got[0]["path"] if got else (paths[-1] if paths else ""))
    if not any(paths):
        return []
    first = next(p for p in paths if p)
    return [p or first for p in paths]


def reel_lines(script: dict) -> list[str]:
    """What is said while a Reel shows a picture: the hook (proof), point1 (shot1), point2 (shot2)."""
    points = script.get("key_points") or []
    return [script.get("hook", "")] + [f"{p.get('title', '')}. {p.get('detail', '')}" for p in points[:2]]


def place_reel(pictures: list[str], proof: Path | str) -> dict:
    """The hook's picture as proof, the next ones as shot1 / shot2 next to it (hyperframes_builder reads them there).
    Returns the capture keys that point at them: proof, screenshot = shot1, fullpage = shot2 (the voiced render and
    the fixer read only these), the pictures, and "made" (no "KAYNAK <site>" tag on them, user 12-05)."""
    from PIL import Image

    from hyperframes_builder import SHOT_NAMES, _fit_whole, _shot_frame

    proof = Path(proof)
    proof.parent.mkdir(parents=True, exist_ok=True)
    _fit_whole(pictures[0]).save(proof)
    for i, name in enumerate(SHOT_NAMES, 1):
        with Image.open(pictures[i % len(pictures)]) as img:
            img = img.convert("RGB")
            if img.width < 960:
                img = img.resize((960, round(img.height * 960 / img.width)), Image.LANCZOS)
            img.thumbnail((960, 1300), Image.LANCZOS)
            _shot_frame(img, proof.with_name(name))
    return {"proof_path": str(proof), "screenshot_path": str(proof.with_name(SHOT_NAMES[0])),
            "fullpage_path": str(proof.with_name(SHOT_NAMES[1])), "pictures": list(pictures), "made": True}
