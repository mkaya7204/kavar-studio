"""D-93 C (user 2026-11-29): when the company's own page has no usable picture, a guide post doesn't die there.

The user: "biz denedik olmasın, kullanıcı tarafından denendi olsun ya da kullanıcılar tarafından denendi olsun" and, to
the three picture sources: "sunmuş olduğun seçeneklerin hepsi olsun, yani biri olmazsa bulunmazsa diğerine geçer".
11-28: every guide topic of the morning (Gemini / Search / NotebookLM help pages) was dropped with "no usable picture
on the company's page", and the 07:30 and 18:00 guide slots stayed empty.

The chain, each step only when the one before gave no usable picture (picture_gate still inspects every one):
  1. the company's own page                            (guide_reel._frames / carousel, as before)
  2. screens the system captures itself on the product's public page, labelled with that page's address, never
     "denedik"                                                                  -> own_screens()
  3. real users' public screenshots of the feature, the source written on the picture and in the caption (the
     user's exception to CLAUDE.md §1.9, for guide posts only)                  -> user_screens()
  4. real users' experiences in words (summarised, source named, D-73); the picture is the product's own name /
     logo (D-77 "brand"), or a text-led carousel                                -> experiences()
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent

# the public page of a product, where its own screens are shown without signing in; checked in order on the
# company / source / title of the guide topic
PRODUCT_HOMES = [
    (r"notebooklm", "https://notebooklm.google/"),
    (r"gemini", "https://gemini.google/overview/"),
    (r"google photos|photos help", "https://www.google.com/photos/about/"),
    (r"search help|ai mode|google search", "https://search.google/ways-to-search/ai-mode/"),
    (r"youtube", "https://www.youtube.com/creators/"),
    (r"workspace|gmail|google docs|google meet", "https://workspace.google.com/solutions/ai/"),
    (r"chatgpt|openai", "https://chatgpt.com/features/"),
    (r"claude|anthropic", "https://claude.com/product/overview"),
    (r"perplexity", "https://www.perplexity.ai/"),
    (r"copilot|microsoft", "https://www.microsoft.com/en-us/microsoft-copilot"),
    (r"elevenlabs", "https://elevenlabs.io/"),
    (r"grammarly", "https://www.grammarly.com/"),
    (r"midjourney", "https://www.midjourney.com/"),
    (r"deepl", "https://www.deepl.com/en/translator"),
    (r"duolingo", "https://www.duolingo.com/"),
    (r"suno", "https://suno.com/"),
    (r"gamma", "https://gamma.app/"),
    (r"canva", "https://www.canva.com/ai-image-generator/"),
    (r"notion", "https://www.notion.com/product/ai"),
    (r"figma", "https://www.figma.com/ai/"),
    (r"adobe|firefly", "https://www.adobe.com/products/firefly.html"),
]
USER_SCREENS = 3
USER_TIMEOUT = 240
USER_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["screens"],
    "properties": {"screens": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["source", "post_url", "image_url", "shows"],
        "properties": {"source": {"type": "string"}, "post_url": {"type": "string"}, "image_url": {"type": "string"},
                       "shows": {"type": "string"}}}}},
}
USER_PROMPT = """Find screenshots that REAL USERS posted publicly of themselves using this feature: "{topic}" of \
{product}. Look in public posts: Reddit, X / Twitter, forums, community threads, user blog posts.
Rules:
- Only a screenshot a user took of the feature working (the app's screen with their own use), posted by that user. \
Not the company's own pictures, not news sites' pictures, not ads, not memes, not videos, not a different product.
- No faces, no prices / plans / money on the screen, no personal data (names, e-mails, phone numbers).
- Open the post (WebFetch) and return the DIRECT image address (ending in an image file or served as an image, e.g. \
i.redd.it, preview.redd.it, pbs.twimg.com, i.imgur.com) and the post's address.
- source = the platform and the place, short, e.g. "Reddit r/ChatGPT kullanıcısı", "X kullanıcısı @name".
- shows = one English sentence: what the screenshot shows.
- At most {n}. Return an empty list if you find none."""


def product_home(*texts: str) -> str | None:
    text = " ".join(t for t in texts if t).lower()
    for pattern, url in PRODUCT_HOMES:
        if re.search(pattern, text):
            return url
    return None


def own_screens(home: str, folder: Path) -> list[str]:
    """Step 2: the product's public page, captured by us (screens further down the page, feature pages, README)."""
    from media_capturer import CaptureError, capture_site
    from product_images import collect

    try:
        cap = capture_site(home, out_dir=folder / "own", scroll_seconds=None)
    except (CaptureError, OSError) as exc:
        print(f"   [pictures] own capture of {home} failed: {exc}")
        return []
    files = collect(cap.get("page_media"), folder / "own")
    print(f"   [pictures] own capture of {home}: {len(files)} screens")
    return files


def _claude() -> str | None:
    return None if os.getenv("SCRIPT_WRITER_NO_CLI") else shutil.which("claude")


def stamp(path: str, text: str) -> str:
    """The source written on the picture itself, on a dark strip under it (never over the screen)."""
    with Image.open(path) as img:
        img = img.convert("RGB")
    w = img.width
    size = max(18, w // 34)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        font = ImageFont.load_default()
    strip = size * 2
    out = Image.new("RGB", (w, img.height + strip), (12, 12, 14))
    out.paste(img, (0, 0))
    ImageDraw.Draw(out).text((size // 2, img.height + size // 2), text[:80], fill=(235, 235, 235), font=font)
    out.save(path)
    return path


def user_screens(product: str, topic: str, folder: Path) -> list[dict]:
    """Step 3: [{path, source, post_url}] of real users' public screenshots, each stamped with its source."""
    from claude_usage import record as record_usage
    from product_images import download

    exe = _claude()
    if not exe:
        return []
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        proc = subprocess.run([exe, "-p", "--output-format", "json", "--json-schema", json.dumps(USER_SCHEMA),
                               "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch,WebFetch",
                               "--no-session-persistence"],
                              input=USER_PROMPT.format(topic=topic[:160], product=product, n=USER_SCREENS),
                              capture_output=True, text=True, encoding="utf-8", timeout=USER_TIMEOUT, env=env)
        record_usage("guide_user_screens", proc.stdout)
        found = (json.loads(proc.stdout).get("structured_output") or {}).get("screens") or []
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return []
    out = []
    target = folder / "users"
    target.mkdir(parents=True, exist_ok=True)
    for n, s in enumerate(found[:USER_SCREENS]):
        if not (str(s.get("image_url", "")).startswith("http") and str(s.get("post_url", "")).startswith("http")
                and s.get("source")):
            continue
        path = download(s["image_url"], target / f"user_{n}.png")
        if path is None:
            continue
        out.append({"path": stamp(str(path), f"Görsel: {s['source']}"), "source": s["source"].strip(),
                    "post_url": s["post_url"], "shows": s.get("shows", "")})
    print(f"   [pictures] users' public screenshots: {len(out)} of {len(found)} found")
    return out


def experiences(product: str, topic: str, url: str) -> list[dict]:
    """Step 4: what real users said after using the feature (D-73's search, on the feature, not a tool)."""
    from experiences import find_experiences

    return find_experiences({"tool_name": f"{product}: {topic[:120]}", "website_url": url})


def credit_line(users: list[dict]) -> str:
    """The caption's source line for step 3 pictures (one per source, with the post's address)."""
    seen, parts = set(), []
    for u in users:
        if u["source"] not in seen:
            seen.add(u["source"])
            parts.append(f"{u['source']} ({u['post_url']})")
    return ("Görseller: " + "; ".join(parts) + ". Kullanıcıların kendi paylaşımlarından.") if parts else ""


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")
