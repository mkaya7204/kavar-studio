"""D-93 (user 2026-11-29): the guide pool beyond Google / OpenAI, and the picture chain.

11-28 production 46102112300: the guide pool was Gemini Help 12/12, Google Search Help 12/12 fit, ElevenLabs 0/15,
Apple 0/5, GitHub 0/5; every guide topic died with "no usable picture on the company's page" and 07:30 / 18:00 stayed
empty. The user: "a b c ... biri olmazsa bulunmazsa diğerine geçer", "biz denedik olmasın"."""
import json
from pathlib import Path

from PIL import Image

import content_ranker
import guide_pictures as gp
import guide_reel
from help_centres import help_links

ROOT = Path(__file__).resolve().parent.parent
TOPIC = "Make calls & send messages on WhatsApp with the Gemini mobile app on Android"


def test_help_links_read_zendesk_and_intercom_centres():
    zendesk = '<a href="/hc/en-us/articles/360019898639-How-to-use-voice-design">Voice design</a>'
    intercom = '<a href="https://support.claude.com/en/articles/8114491-projects">Using projects</a>'
    assert help_links(zendesk, "https://help.elevenlabs.io/hc/en-us") == [
        ("https://help.elevenlabs.io/hc/en-us/articles/360019898639-How-to-use-voice-design", "Voice design")]
    assert help_links(intercom, "https://support.claude.com/en/")[0][1] == "Using projects"
    google = '<a href="/gemini/answer/15574928?hl=en&ref_topic=1">WhatsApp</a>'  # D-91 still read
    assert help_links(google, "https://support.google.com/gemini/?hl=en")[0][0] == \
        "https://support.google.com/gemini/answer/15574928?hl=en"


def test_the_guide_concept_counts_any_ai_product_not_only_big_tech():
    for concept in ("guide_reel", "guide_carousel"):
        text = content_ranker.CONCEPTS[concept]
        assert "ElevenLabs" in text and "Canva" in text and "never how famous" in text
    src = (ROOT / "src" / "content_ranker.py").read_text(encoding="utf-8")
    assert 'if concept.startswith("guide"):' in src  # the guide slots' brand penalty is doubled


def test_the_product_page_of_a_help_topic():
    assert gp.product_home("Google", "Gemini Help", TOPIC) == "https://gemini.google/overview/"
    assert gp.product_home("OpenAI", "ChatGPT Help", "Custom Instructions") == "https://chatgpt.com/features/"
    assert gp.product_home("ElevenLabs", "ElevenLabs", "Voice design") == "https://elevenlabs.io/"
    assert gp.product_home("", "Unknown", "a thing") is None


def test_the_source_is_written_on_a_users_screenshot(tmp_path):
    p = tmp_path / "u.png"
    Image.new("RGB", (800, 600), "white").save(p)
    gp.stamp(str(p), "Görsel: Reddit r/GeminiAI kullanıcısı")
    with Image.open(p) as img:
        assert img.size[1] > 600 and img.getpixel((5, 605))[0] < 40  # a dark strip under the screen, not over it
    line = gp.credit_line([{"source": "Reddit r/GeminiAI kullanıcısı", "post_url": "https://reddit.com/r/x/1"}])
    assert "Reddit r/GeminiAI kullanıcısı (https://reddit.com/r/x/1)" in line and "denedik" not in line


def _chain(monkeypatch, tmp_path, own=(), users=(), found=(), store=(), made=()):
    capture = {"pictures": [], "menu": [{"path": "x"}]}

    def frames(page, folder, topic=""):
        figs = [f["path"] for f in page.get("figures", [])]
        return {**capture, "pictures": figs} if figs else None  # the company page: no picture (11-28)

    monkeypatch.setattr(guide_reel, "_frames", frames)
    monkeypatch.setattr(guide_reel, "_place", lambda pictures, folder: None)
    monkeypatch.setattr(guide_reel, "WORK", tmp_path)
    monkeypatch.setattr(gp, "own_screens", lambda home, folder: list(own))
    monkeypatch.setattr(gp, "app_store_screens", lambda names, folder: list(store))
    import made_pictures
    monkeypatch.setattr(made_pictures, "make", lambda topic, folder, **k: list(made))
    monkeypatch.setattr(gp, "user_screens", lambda product, topic, folder: list(users))
    monkeypatch.setattr(gp, "experiences", lambda product, topic, url: list(found))
    import brand_picture
    monkeypatch.setattr(brand_picture, "brand_picture", lambda url, out: str(tmp_path / "brand.png"))
    c = {"title": TOPIC, "source": "Gemini Help", "url": "https://support.google.com/gemini/answer/15574928",
         "rank": {"company": "Google"}}
    return guide_reel.picture_chain(c, {"url": c["url"], "figures": [], "text": "x"}, "Google Gemini")


def test_our_own_capture_comes_after_the_company_page(monkeypatch, tmp_path):
    capture, chain = _chain(monkeypatch, tmp_path, own=["a.png"], users=[{"path": "u.png"}])
    assert chain["step"] == "own" and capture["pictures"] == ["a.png"]


def test_users_screenshots_when_our_capture_finds_nothing(monkeypatch, tmp_path):
    user = {"path": "u.png", "source": "Reddit r/GeminiAI kullanıcısı", "post_url": "https://reddit.com/r/x/1"}
    capture, chain = _chain(monkeypatch, tmp_path, users=[user])
    assert chain["step"] == "users" and "Reddit r/GeminiAI" in chain["credit"]
    note = guide_reel.chain_note(chain)
    assert "Never write that we (KAVAR) tried it" in note and "kullanıcıların paylaştığı ekran" in note


def test_users_words_and_the_brand_picture_last(monkeypatch, tmp_path):
    found = [{"source": "Reddit r/Android", "url": "https://reddit.com/r/a", "finding": "Mesajı hızlı gönderiyor.",
              "tone": "positive"}]
    capture, chain = _chain(monkeypatch, tmp_path, found=found)
    assert chain["step"] == "experiences" and capture["menu"] == []
    assert "Reddit r/Android: Mesajı hızlı gönderiyor." in guide_reel.chain_note(chain)


def test_nothing_anywhere_skips_the_topic(monkeypatch, tmp_path):
    assert _chain(monkeypatch, tmp_path) == (None, {})


def test_every_producer_takes_the_chain():
    """fix every path: the 07:30 guide Reel and the 18:00 guide carousel."""
    reel = (ROOT / "src" / "guide_reel.py").read_text(encoding="utf-8")
    carousel = (ROOT / "carousel.py").read_text(encoding="utf-8")
    assert "capture, chain = picture_chain(c, page, product)" in reel
    assert "credit = _picture_chain(item, article, out / \"article\", guide)" in carousel


def test_candidate_help_centres_are_measured_before_they_join():
    cfg = json.loads((ROOT / "news_sources.json").read_text(encoding="utf-8"))
    names = {p["name"] for p in cfg["guide_pages"] + cfg.get("guide_pages_candidates", [])}
    assert {"Claude Help", "ElevenLabs Help", "Perplexity Help"} <= names
    assert "guide_pages_candidates" in (ROOT / ".github" / "workflows" / "probe.yml").read_text(encoding="utf-8")


def test_a_refused_page_is_read_with_a_plain_request_when_the_reader_fails():
    """11-28 18:00: help.openai.com answered the browser 403 and the reader failed; a plain request got it (probe)."""
    src = (ROOT / "src" / "article_capture.py").read_text(encoding="utf-8")
    assert src.count("return _plain_html(url)  # D-93") == 2 and "else _plain_html(url)" in src


def test_claude_and_gamma_help_joined_the_guide_pool():
    cfg = json.loads((ROOT / "news_sources.json").read_text(encoding="utf-8"))
    assert {"Claude Help", "Gamma Help"} <= {p["name"] for p in cfg["guide_pages"]}


def test_the_app_store_screens_come_before_our_own_capture(monkeypatch, tmp_path):
    """probe 46198910626: the App Store gives 8-9 of the company's own screens for ChatGPT / Gemini / Claude."""
    capture, chain = _chain(monkeypatch, tmp_path, store=["store_0.png"], own=["a.png"])
    assert chain["step"] == "own" and capture["pictures"] == ["store_0.png"]


def test_feature_words_of_a_help_title():
    assert gp.keywords(TOPIC, "Google Gemini") == "calls send messages"
    assert gp.keywords("ChatGPT Record Capture and summarize meetings", "ChatGPT") == "record capture summarize"


class _Resp:
    def __init__(self, data):
        self.ok, self._data = True, data

    def json(self):
        return self._data


def test_users_image_posts_from_the_reddit_archive_and_bluesky(monkeypatch):
    """reddit.com answers the cloud 403; Arctic Shift and Bluesky answered 200 with image posts (probe 46198910626)."""
    import requests

    def get(url, params=None, **kw):
        if "arctic-shift" in url:
            assert params["subreddit"] == "GeminiAI"
            return _Resp({"data": [{"url": "https://i.redd.it/kkusqecu5jvh1.png", "permalink": "/r/GeminiAI/c/1/x/"},
                                   {"url": "https://www.youtube.com/watch?v=1", "permalink": "/r/GeminiAI/c/2/"}]})
        return _Resp({"posts": [{"author": {"handle": "ayse.bsky.social"}, "uri": "at://did/app.bsky.feed.post/3k",
                                 "embed": {"images": [{"fullsize": "https://cdn.bsky.app/img/1.jpg"}]}}]})

    monkeypatch.setattr(requests, "get", get)
    posts = gp.public_posts("Google Gemini", TOPIC)
    assert [p["source"] for p in posts] == ["Reddit r/GeminiAI kullanıcısı", "Bluesky kullanıcısı @ayse.bsky.social"]
    assert posts[0]["post_url"] == "https://www.reddit.com/r/GeminiAI/c/1/x/"
    assert posts[1]["post_url"] == "https://bsky.app/profile/ayse.bsky.social/post/3k"


def test_a_made_picture_comes_after_users_screenshots_and_before_the_logo(monkeypatch, tmp_path):
    """D-94 (user 11-29): the made picture ("Temsili görsel") before the product's name / logo."""
    found = [{"source": "Reddit", "url": "u", "finding": "f", "tone": "mixed"}]
    capture, chain = _chain(monkeypatch, tmp_path, found=found,
                            made=[{"path": "m.png", "route": "flux", "label": "Temsili görsel"}])
    assert chain["step"] == "made" and capture["pictures"] == ["m.png"] and capture["menu"] == []
    assert "Temsili görsel" in guide_reel.chain_note(chain)
