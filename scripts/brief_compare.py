"""#52 (user 12-04 "başla"; 11-29: made pictures let the reader picture the topic): the same topics drawn by FLUX the old
way ("Product: headline" + a generic style) and the new way (an art director's idea first, src/made_pictures.brief, then
the KAVAR series style). One sheet: a row per topic, old | new, the idea written under the new one. Runs in probe.yml's
imagegen job with images=brief; writes out/."""
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import made_pictures as mp  # noqa: E402
import kaggle_draw  # noqa: E402  user 12-05: Kaggle's free GPU instead of the 3-a-day HF quota

OUT = Path("out")
OUT.mkdir(exist_ok=True)
OLD_STYLE = ("flat editorial illustration, clean simple shapes, soft modern colours, vertical 4:5 poster composition, "
             "no text, no letters, no words, no logos, no brand marks, no realistic faces")
TOPICS = [  # recent posts that had no picture of their own, or would not have
    {"key": "audio", "topic": "Gemini Notebook: Generate Audio Overview",
     "context": "Audio Overview turns the sources you upload into a conversation between two AI hosts you can listen to."},
    {"key": "study", "topic": "ChatGPT: Using study mode",
     "context": "Study mode asks you questions and explains step by step instead of just giving the answer."},
    {"key": "gateway", "topic": "Otari by Mozilla AI: one gateway for an agent's models and tools",
     "context": "An open-source gateway that puts the models and tools an AI agent uses behind one API, with access "
                "control and usage logs."},
    {"key": "ondevice", "topic": "Qwen4: a mid-size model that runs on your own computer",
     "context": "A 35B model that takes text, images and video and is made to run locally, on device."},
    {"key": "meetings", "topic": "An AI assistant writes the notes of a work meeting",
     "context": "It listens to the meeting and writes the notes, a summary and a task list."},
]
LOG: dict = {}


def draw(prompt: str, out: Path) -> str:
    start = time.time()
    try:
        got = mp._gradio("black-forest-labs/FLUX.1-schnell", prompt, out, width=864, height=1080)
        return f"OK {time.time() - start:.0f}s" if got else "no picture"
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__} {str(exc)[:120]}"


def main_kaggle() -> None:
    """All ten pictures in one Kaggle run (DRAWER=kaggle)."""
    prompts = {}
    for t in TOPICS:
        row = LOG.setdefault(t["key"], {"topic": t["topic"]})
        prompts[f"{t['key']}_old"] = f"{t['topic']}. {OLD_STYLE}"
        idea = mp.brief(t["topic"], t["context"])
        row.update(idea)
        if idea:
            prompts[f"{t['key']}_new"] = f"{idea['scene']}. {mp.STYLE}"
        else:
            row["new"] = "no idea from Claude"
    start = time.time()
    got = kaggle_draw.draw_batch(prompts, OUT)
    LOG["_kaggle"] = {"minutes": round((time.time() - start) / 60, 1)}
    for key, note in got.items():
        topic, kind = key.rsplit("_", 1)
        LOG[topic][kind] = note
    (OUT / "log.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1), encoding="utf-8")
    sheet()


def main() -> None:
    if os.getenv("DRAWER") == "kaggle":
        return main_kaggle()
    for t in TOPICS:
        row = LOG.setdefault(t["key"], {"topic": t["topic"]})
        row["old"] = draw(f"{t['topic']}. {OLD_STYLE}", OUT / f"{t['key']}_old.webp")
        idea = mp.brief(t["topic"], t["context"])
        row.update(idea)
        row["new"] = draw(f"{idea.get('scene', t['topic'])}. {mp.STYLE}", OUT / f"{t['key']}_new.webp") \
            if idea else "no idea from Claude"
        print(json.dumps(row, ensure_ascii=False), flush=True)
    (OUT / "log.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1), encoding="utf-8")
    sheet()


def sheet() -> None:
    w, h, cap = 432, 540, 90
    img = Image.new("RGB", (w * 2 + 30, 50 + len(TOPICS) * (h + cap + 20)), "white")
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    except OSError:
        big = small = ImageFont.load_default()
    d.text((10, 12), "ESKI (baslik + genel stil)", fill="black", font=big)
    d.text((w + 30, 12), "YENI (once fikir, sonra cizim)", fill="black", font=big)
    for i, t in enumerate(TOPICS):
        y = 50 + i * (h + cap + 20)
        for c, kind in enumerate(("old", "new")):
            x = c * (w + 30)
            p = OUT / f"{t['key']}_{kind}.webp"
            p = p if p.exists() else p.with_suffix(".png")
            if p.exists():
                with Image.open(p) as im:
                    img.paste(im.convert("RGB").resize((w, h)), (x, y))
            else:
                d.text((x + 20, y + h // 2), "yok", fill="red", font=big)
        d.text((10, y + h + 6), t["topic"][:48], fill="black", font=small)
        idea = LOG.get(t["key"], {}).get("idea", "")
        for k in range(0, min(len(idea), 135), 45):
            d.text((w + 30, y + h + 6 + (k // 45) * 22), idea[k:k + 45], fill="#c2421c", font=small)
    img.save(OUT / "sheet_brief.jpg", quality=88)


if __name__ == "__main__":
    main()
