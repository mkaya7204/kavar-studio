"""User 12-05 ("konuyla o sürede adı geçen bir şeyi veya konuda anlatılmak istenen benzeri veya alakalı güzel görseller
üretip koymalısın" ... "evet başla"): one picture per spoken part of a Reel, of the thing that sentence names, shown
while it is said. Example before anything goes live: the 5 Dec 20:30 Audio Overview guide Reel (production 47258017999,
script.json). Each sentence -> Claude writes a scene from the sentence's own words -> Pollinations (no quota) and
FLUX (HF, a few a day) draw it. One sheet: a row per sentence. Runs in probe.yml with images=segments; writes out/."""
import json
import os
import re
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import made_pictures as mp  # noqa: E402
import kaggle_draw  # noqa: E402

OUT = Path("out")
OUT.mkdir(exist_ok=True)
TOPIC = "Google Gemini Notebook: Audio Overview turns the sources you upload into something you can listen to"
SEGMENTS = {  # voiceover_segments of the real Reel
    "hook": "Yüklediğin belgeyi dinleyebileceğini biliyor muydun?",
    "point1": "Google'ın Gemini Notebook'unda Audio Overview bu. Studio'dan seçiyorsun.",
    "point2": "Dört biçim var: sohbet, özet, eleştiri, tartışma.",
    "point3": "Dinlerken alıntılara bakıp kaynaklara soru sorabilirsin.",
    "why": "Kaynakları okumak yerine dinleyebilirsin.",
}
PROMPT = """A short Instagram Reel about this topic: {topic}
At this moment the voice says (Turkish): "{sentence}"

Describe ONE picture shown while this sentence is spoken. It shows the thing, person or action this sentence names (or,
if it names none, the closest everyday scene of what it means), so the viewer connects it with the words at once.
Use only what the sentence and the topic say. No prices or money, no readable text, no real company logos.

Answer with JSON only: {{"shows": "<what it shows, one short Turkish phrase>", "scene": "<the scene for the image
model in English, 20-50 words: subject, action, setting>"}}"""
LOG: dict = {}


def draw(fn, scene: str, out: Path) -> str:
    start = time.time()
    try:
        return f"OK {time.time() - start:.0f}s" if fn(scene, out) else "no picture"
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__} {str(exc)[:100]}"


def scene_for(sentence: str) -> dict:
    text = mp._ask_claude(PROMPT.format(topic=TOPIC, sentence=sentence))
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def main_kaggle() -> None:
    """DRAWER=kaggle: every sentence drawn by FLUX on Kaggle's free GPU in one run (user 12-05, keys added)."""
    prompts = {}
    for key, sentence in SEGMENTS.items():
        got = scene_for(sentence)
        scene = str(got.get("scene") or sentence)
        LOG[key] = {"sentence": sentence, "shows": got.get("shows", ""), "scene": scene, "pollinations": "-"}
        prompts[f"{key}_flux"] = f"{scene}. {mp.STYLE}"
    start = time.time()
    for name, note in kaggle_draw.draw_batch(prompts, OUT).items():
        LOG[name.rsplit("_", 1)[0]]["flux"] = note
    LOG["_kaggle_minutes"] = round((time.time() - start) / 60, 1)
    (OUT / "log_segments.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1), encoding="utf-8")
    sheet()


def main() -> None:
    if os.getenv("DRAWER") == "kaggle":
        return main_kaggle()
    for key, sentence in SEGMENTS.items():
        text = mp._ask_claude(PROMPT.format(topic=TOPIC, sentence=sentence))
        m = re.search(r"\{.*\}", text, re.S)
        try:
            got = json.loads(m.group(0)) if m else {}
        except ValueError:
            got = {}
        scene = str(got.get("scene") or sentence)
        row = LOG[key] = {"sentence": sentence, "shows": got.get("shows", ""), "scene": scene}
        row["cloudflare"] = draw(mp.cloudflare, scene, OUT / f"{key}_cloudflare.png")
        row["pollinations"] = draw(mp.pollinations, scene, OUT / f"{key}_pollinations.png")
        row["flux"] = draw(mp.flux, scene, OUT / f"{key}_flux.png")
        print(json.dumps(row, ensure_ascii=False), flush=True)
    (OUT / "log_segments.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1), encoding="utf-8")
    sheet()


def sheet() -> None:
    w, h, left = 360, 450, 330
    routes = [r for r in ("cloudflare", "flux", "pollinations") if any((OUT / f"{k}_{r}.png").exists() for k in SEGMENTS)]
    routes = routes or ["flux"]
    img = Image.new("RGB", (left + len(routes) * (w + 20), 50 + len(SEGMENTS) * (h + 20)), "white")
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    except OSError:
        big = small = ImageFont.load_default()
    d.text((10, 12), "Seslendirme", fill="black", font=big)
    for c, route in enumerate(routes):
        d.text((left + c * (w + 20), 12), {"flux": "FLUX (Kaggle/HF)"}.get(route, route.title()), fill="black", font=big)
    for i, key in enumerate(SEGMENTS):
        y = 50 + i * (h + 20)
        row = LOG.get(key, {}) if isinstance(LOG.get(key), dict) else {}
        words, line, lines = row.get("sentence", "").split(), "", []
        for word in words:
            if len(line) + len(word) > 28:
                lines.append(line)
                line = ""
            line += word + " "
        lines.append(line)
        for k, t in enumerate(lines):
            d.text((10, y + 10 + k * 24), t, fill="black", font=small)
        d.text((10, y + 30 + len(lines) * 24), "→ " + row.get("shows", "")[:30], fill="#c2421c", font=small)
        for c, route in enumerate(routes):
            p = OUT / f"{key}_{route}.png"
            x = left + c * (w + 20)
            if p.exists():
                with Image.open(p) as im:
                    img.paste(im.convert("RGB").resize((w, h)), (x, y))
            else:
                d.text((x + 20, y + h // 2), "yok", fill="red", font=big)
    img.save(OUT / "sheet_segments.jpg", quality=88)


if __name__ == "__main__":
    main()
