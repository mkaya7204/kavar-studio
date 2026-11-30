"""11-30 production 46346105226 lost both 18:00 guide carousels (the slot went to news):
- Gemini Help "Connect your Google apps": App Store screens joined the article without "size";
  news_writer crashed with KeyError: 'size'.
- Claude Help "Visual and interactive content": the footer said "Kaynak: support.claude.com, 30 Kasım 2026"
  (the feed's date = the day we found the page) under a page dated 16 March 2026; the editor rejected it twice."""
import ast
from pathlib import Path

from PIL import Image

import guide_pictures as gp
import news_writer

ROOT = Path(__file__).resolve().parent.parent


def _carousel_functions(*names):
    # carousel.py imports the render stack; load only these functions
    src = (ROOT / "carousel.py").read_text(encoding="utf-8")
    fns = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns: dict = {"Path": Path}
    exec(compile(ast.Module(fns, []), "carousel.py", "exec"), ns)
    return ns


def _screens(tmp_path, n):
    paths = []
    for i in range(n):
        p = tmp_path / f"store_{i}.png"
        Image.new("RGB", (392, 696), "white").save(p)
        paths.append(str(p))
    return paths


def test_app_store_screens_become_full_figures(monkeypatch, tmp_path):
    ns = _carousel_functions("chain_figure", "_guide_picture_chain")
    files = _screens(tmp_path, 3)
    monkeypatch.setattr(gp, "product_home", lambda *a: "https://gemini.google/overview/")
    monkeypatch.setattr(gp, "app_store_screens", lambda names, folder: files)
    item = {"title": "Connect your Google apps to personalize your Gemini experience", "source": "Gemini Help",
            "url": "https://support.google.com/gemini/answer/16598406", "rank": {"company": "Google"}}
    article = {"figures": [], "publisher": "Gemini Help"}
    ns["_guide_picture_chain"](item, article, tmp_path)
    assert article["cover_path"] == files[0] and len(article["figures"]) == 2
    for f in article["figures"]:
        assert f["size"] == [392, 696] and f["alt"] == "" and f["caption"] == ""
    assert "figure 1: 392x696" in news_writer._user_message(_article(article))


def test_users_screenshots_keep_their_credit(monkeypatch, tmp_path):
    ns = _carousel_functions("chain_figure", "_guide_picture_chain")
    files = _screens(tmp_path, 2)
    monkeypatch.setattr(gp, "product_home", lambda *a: None)
    monkeypatch.setattr(gp, "app_store_screens", lambda names, folder: [])
    monkeypatch.setattr(gp, "user_screens", lambda product, topic, folder: [
        {"path": p, "source": "Reddit r/GeminiAI kullanıcısı", "post_url": "https://reddit.com/r/x/1"} for p in files])
    article = {"figures": [], "publisher": "Gemini Help"}
    ns["_guide_picture_chain"]({"title": "t", "source": "Gemini Help", "url": "u"}, article, tmp_path)
    assert article["figures"][0]["credit"] == "Reddit r/GeminiAI kullanıcısı"
    assert article["figures"][0]["size"] == [392, 696]


def _article(article):
    return {"publisher": "Gemini Help", "domain": "support.google.com", "published": "", "title": "t",
            "videos": [], "text": "x", **article}


def test_the_writer_never_crashes_on_a_figure_without_size():
    msg = news_writer._user_message(_article({"figures": [{"n": 1, "path": "a.png"}]}))
    assert "figure 1: size unknown, alt: -, caption: -" in msg


def test_a_guide_carousel_carries_no_feed_date():
    src = (ROOT / "carousel.py").read_text(encoding="utf-8")
    i = src.index('guide = item.get("concept") == "guide"  # D-72')
    assert 'if guide:' in src[i:i + 300] and 'article["published"] = ""' in src[i:i + 300]
    # the news carousel keeps the feed date (10-17 rule)
    assert 'article["published"] = feed_published(item, article["published"])' in src
