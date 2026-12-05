"""D-36 (2026-10-19): a tool Reel's proof can be the product's own screens, not only the top of its home page."""
import inspect
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace

import requests
from PIL import Image, ImageDraw

import product_images


def _png(size, color="white", lines=True) -> bytes:
    img = Image.new("RGB", size, color)
    if lines:  # detail, like a real screenshot
        draw = ImageDraw.Draw(img)
        for y in range(0, size[1], 24):
            draw.line((0, y, size[0], y + 12), fill="black", width=3)
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


WEB = {
    "https://tool.ai/img/app-screen.png": _png((1200, 800)),
    "https://tool.ai/img/tiny.png": _png((300, 200)),
    "https://tool.ai/img/flat.png": _png((1200, 800), lines=False),
    "https://tool.ai/bulk-unsubscribe": '<meta property="og:image" content="/og/bulk.png">',
    "https://tool.ai/og/bulk.png": _png((1200, 630), "red"),
    "https://tool.ai/pricing": '<meta property="og:image" content="/og/pricing.png">',
    "https://raw.githubusercontent.com/me/tool/HEAD/README.md":
        "![build](https://img.shields.io/badge/build-ok.svg)\n![screen](docs/screen.png)",
    "https://raw.githubusercontent.com/me/tool/HEAD/docs/screen.png": _png((1400, 900), "blue"),
}


def _fake_get(url, **kw):
    if url not in WEB:
        raise requests.HTTPError(url)
    body = WEB[url]
    data = body if isinstance(body, bytes) else body.encode()
    return SimpleNamespace(raise_for_status=lambda: None, text=data.decode("latin-1"),
                           raw=SimpleNamespace(read=lambda n, decode_content=True: data[:n]))


MEDIA = {"imgs": [{"src": "https://tool.ai/img/tiny.png", "w": 300, "h": 200},
                  {"src": "https://tool.ai/img/flat.png", "w": 1200, "h": 800},
                  {"src": "https://tool.ai/img/app-screen.png", "w": 1200, "h": 800}],
         "pages": ["https://tool.ai/pricing", "https://tool.ai/bulk-unsubscribe"],
         "github": "https://github.com/me/tool"}


def test_the_products_own_screens_are_collected(monkeypatch, tmp_path):
    monkeypatch.setattr(product_images.requests, "get", _fake_get)
    files = product_images.collect(MEDIA, tmp_path)
    colors = []
    for f in files:
        with Image.open(f) as img:
            colors.append(img.convert("RGB").getpixel((5, 5)))
    # the app screen on the page, the README screenshot, the feature page's picture; no tiny / flat image,
    # no pricing page, no badge
    assert len(files) == 3
    assert colors[1] == (0, 0, 255) and colors[2] == (255, 0, 0)


def test_a_repo_behind_the_sites_own_redirect_is_found(monkeypatch):
    # 10-19: Inbox Zero links its repo as getinboxzero.com/github
    monkeypatch.setattr(product_images.requests, "head",
                        lambda url, **kw: SimpleNamespace(url="https://github.com/elie222/inbox-zero"))
    pages = ["https://tool.ai/pricing", "https://tool.ai/github"]
    assert product_images.repo_behind(pages) == "https://github.com/elie222/inbox-zero"


def test_no_page_media_means_no_screens(tmp_path):
    assert product_images.collect(None, tmp_path) == []


def test_the_proof_pick_offers_the_product_screens(monkeypatch, tmp_path):
    import hyperframes_builder as hb

    page = Image.new("RGB", (1080, 3000), "white")
    draw = ImageDraw.Draw(page)
    for y in range(0, 3000, 40):
        draw.line((0, y, 1080, y + 20), fill="black", width=3)
    page.save(tmp_path / "fullpage.png")
    Image.new("RGB", (1200, 800), (0, 200, 0)).save(tmp_path / "product_0.png")
    seen = {}

    def pick(sheet, hint, count):
        seen["count"] = count
        return [count - 1]  # Claude picks the product screen (the last candidate)

    monkeypatch.setattr(hb, "_ask_proof_choice", pick)
    out = hb.best_proof_crop(tmp_path / "fullpage.png", tmp_path / "proof.png", "hint",
                             extra=[str(tmp_path / "product_0.png")])
    with Image.open(out) as img:
        assert img.size == hb.PROOF_SIZE
        assert img.getpixel((hb.PROOF_SIZE[0] // 2, hb.PROOF_SIZE[1] // 2)) == (0, 200, 0)  # whole, not cut
    assert seen["count"] >= 2


def test_slogans_and_card_menus_are_not_proof():
    src = inspect.getsource(__import__("hyperframes_builder")._ask_proof_choice)
    assert "slogan" in src and "template/prompt card" in src and "customer logos" in src


def test_the_fixer_sees_the_product_screens_first(monkeypatch, tmp_path):
    import reel_fixer

    page = Image.new("RGB", (540, 4000), "white")
    draw = ImageDraw.Draw(page)
    for y in range(0, 4000, 40):
        draw.line((0, y, 540, y + 20), fill="black", width=3)
    page.save(tmp_path / "fullpage.png")
    Image.new("RGB", (1200, 800), (0, 200, 0)).save(tmp_path / "product_0.png")
    monkeypatch.setattr(reel_fixer, "WORK", tmp_path / "fix")
    found = reel_fixer.candidates({"fullpage_path": str(tmp_path / "fullpage.png"),
                                   "product_images": [str(tmp_path / "product_0.png")]})
    assert len(found) <= reel_fixer.MAX_CANDIDATES
    with Image.open(found[0]) as img:
        assert img.getpixel((5, 5)) == (0, 200, 0)


def test_a_live_tool_without_product_screens_is_skipped_before_any_script(monkeypatch, tmp_path):
    """D-38: 18 of 23 rejected Reels had no proof of the promise; tool sites showed slogans, mascots and
    sign-up buttons. D-94 (user 11-29, changing D-38: "kendilerinin bizzat görselleri yoksa ... görsel oluştursun"):
    with no product screen a picture is MADE first; only when no route gives one is the tool skipped, still before a
    script, a proof pick or a voice is spent (D-77: the name / logo only on the day's last attempt)."""
    import pytest

    import made_pictures
    import main

    monkeypatch.delenv("KAVAR_BRAND_OK", raising=False)
    monkeypatch.setattr(main, "capture_site", lambda url, scroll_seconds=None: {
        "title": "t", "cookie_accept_clicked": False, "overlays_hidden": 0, "logo_path": None, "page_media": {}})
    monkeypatch.setattr(main, "collect_product_images", lambda media, out: [])
    monkeypatch.setattr(main, "best_proof_crop", lambda *a, **k: pytest.fail("no proof pick without screens"))
    monkeypatch.setattr(main, "brand_picture", lambda *a: pytest.fail("the name / logo is the last resort only"))
    tried = []
    monkeypatch.setattr(made_pictures, "make", lambda topic, folder, **k: tried.append(topic) or [])
    with pytest.raises(main.CaptureError, match="no clean proof image"):
        main.produce_video({"tool_name": "T", "website_url": "https://t.example"})
    assert tried == ["T: "]  # D-94: a picture was asked for before giving up


def test_the_last_attempt_may_use_the_products_own_name_and_logo(monkeypatch, tmp_path):
    """D-77 (user 2026-11-14: "en son çare olarak ... ürünün ismi bir de logosu"): only with KAVAR_BRAND_OK (the
    day's last Reel attempt) a tool without a usable screen gets its own name / logo picture, marked in tool.json."""
    import pytest

    import main

    monkeypatch.setenv("KAVAR_BRAND_OK", "1")
    monkeypatch.setattr(main, "TEMP_DIR", tmp_path)
    monkeypatch.setattr(main, "capture_site", lambda url, scroll_seconds=None: {
        "title": "t", "cookie_accept_clicked": False, "overlays_hidden": 0, "logo_path": None, "page_media": {},
        "screenshot_path": str(tmp_path / "home.png")})
    monkeypatch.setattr(main, "collect_product_images", lambda media, out: [])
    monkeypatch.setattr(main, "best_proof_crop", lambda *a, **k: pytest.fail("no screen pick without screens"))
    monkeypatch.setattr(main, "brand_picture", lambda url, out, logo, page: str(tmp_path / "brand.png"))

    class Stop(Exception):
        pass

    def stop(tool):
        raise Stop(tool)
    monkeypatch.setattr(main, "generate_script", stop)
    with pytest.raises(Stop) as got:
        main.produce_video({"tool_name": "T", "website_url": "https://t.example"})
    assert got.value.args[0]["proof_kind"] == "brand"


def test_only_the_last_reel_attempt_allows_the_name_and_logo(monkeypatch):
    import os

    import daily

    seen = []
    monkeypatch.setattr(daily, "_time_for_a_reel", lambda: True)
    monkeypatch.setattr(daily, "_reel_attempt", lambda *a, **k: seen.append(os.getenv("KAVAR_BRAND_OK")) or (None, True))
    assert daily.produce_reel() is None
    assert seen == [None] * (daily.REEL_ATTEMPTS - 1) + ["1"] and os.getenv("KAVAR_BRAND_OK") is None


def test_the_share_image_is_read_from_the_products_own_page():
    from brand_picture import share_image_url
    html = '<head><meta property="og:image" content="/img/hob-card.png?a=1&amp;b=2"></head>'
    assert share_image_url(html, "https://hob.app/") == "https://hob.app/img/hob-card.png?a=1&b=2"
    assert share_image_url("<head></head>", "https://hob.app/") is None


def test_the_editor_never_rejects_a_name_and_logo_picture():
    root = Path(__file__).resolve().parents[1]
    assert "LAST RESORT (D-77" in (
        root / ".claude" / "skills" / "reel-retention-editor" / "SKILL.md").read_text(encoding="utf-8")
    assert "D-77" in (root / "rules" / "editor_lessons.md").read_text(encoding="utf-8")
