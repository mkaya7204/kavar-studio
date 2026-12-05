"""D-94 (user 11-29): a post with no picture of its own gets one made for it, in the user's order
("flux, Claude çizimi, kendi modelimiz, hazır görsel, sonrası kafana göre"), labelled on the picture."""
from pathlib import Path

from PIL import Image

import made_pictures

ROOT = Path(__file__).resolve().parent.parent


def test_the_users_order():
    # #60 (user 12-05 "onay veriyorum"): Cloudflare first, then the 11-29 order
    assert made_pictures.ROUTES[:5] == ("cloudflare", "flux", "claude", "cpu", "openverse")


def _png(path, color="white"):
    Image.new("RGB", (400, 500), color).save(path)
    return path


def test_the_first_route_that_works_wins_and_is_labelled(monkeypatch, tmp_path):
    tried = []

    def fails(topic, out):
        tried.append("flux")
        raise RuntimeError("Space asleep")

    def works(topic, out):
        tried.append("claude")
        return _png(out)

    monkeypatch.setattr(made_pictures, "cloudflare", lambda topic, out: None)
    monkeypatch.setattr(made_pictures, "flux", fails)
    monkeypatch.setattr(made_pictures, "claude", works)
    monkeypatch.setattr(made_pictures, "_usable", lambda path, folder, topic: True)
    got = made_pictures.make("Gemini: calls on WhatsApp", tmp_path)
    assert tried == ["flux", "claude"] and got[0]["route"] == "claude" and got[0]["label"] == "Temsili görsel"
    with Image.open(got[0]["path"]) as im:
        assert im.size[1] > 500  # the label strip under the picture


def test_a_picture_with_a_logo_or_money_goes_to_the_next_route(monkeypatch, tmp_path):
    monkeypatch.setattr(made_pictures, "flux", lambda t, out: _png(out))
    monkeypatch.setattr(made_pictures, "claude", lambda t, out: _png(out, "blue"))
    monkeypatch.setattr(made_pictures, "_usable", lambda path, folder, topic: "claude" in path)
    assert made_pictures.make("x", tmp_path)[0]["route"] == "claude"


def test_a_free_licence_photo_names_its_photographer(monkeypatch, tmp_path):
    for r in ("cloudflare", "flux", "claude", "cpu"):
        monkeypatch.setattr(made_pictures, r, lambda t, out: None)
    monkeypatch.setattr(made_pictures, "openverse", lambda t, out: (_png(out), "Görsel: Debs, BY lisansı"))
    monkeypatch.setattr(made_pictures, "_usable", lambda path, folder, topic: True)
    assert made_pictures.make("x", tmp_path)[0]["label"] == "Görsel: Debs, BY lisansı"


def test_nothing_works_gives_nothing(monkeypatch, tmp_path):
    for r in made_pictures.ROUTES:
        monkeypatch.setattr(made_pictures, r, lambda t, out: None)
    assert made_pictures.make("x", tmp_path) == []


def test_every_producer_makes_a_picture_before_giving_up():
    """fix every path: the tool Reel, the guide Reel, every carousel; the editors know the label."""
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "made_pictures.make(f\"{tool['tool_name']}" in main and '"proof_kind": "illustration"' in main
    assert 'tool.get("proof_kind") in ("brand", "illustration")' in main
    assert "made_pictures.make(" in (ROOT / "src" / "guide_reel.py").read_text(encoding="utf-8")
    assert "made_pictures.make(" in (ROOT / "carousel.py").read_text(encoding="utf-8")
    assert "Temsili görsel" in (ROOT / "src" / "editor_review.py").read_text(encoding="utf-8")
    skill = (ROOT / ".claude" / "skills" / "reel-retention-editor" / "SKILL.md").read_text(encoding="utf-8")
    assert '"proof_kind": "illustration"' in skill


# #52 (user 12-04 "başla"; 11-29: made pictures let the reader picture the topic): the idea comes before the drawing
def test_the_drawing_routes_draw_the_art_directors_scene_and_the_photo_route_searches_the_topic(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(made_pictures, "_ask_claude", lambda prompt: '{"idea": "Notların sese dönüşüyor", '
                        '"scene": "a stack of paper notes whose top pages curl into sound waves around headphones"}')
    monkeypatch.setattr(made_pictures, "flux", lambda t, out: seen.setdefault("flux", t) and None)
    monkeypatch.setattr(made_pictures, "openverse", lambda t, out: seen.setdefault("openverse", t) and None)
    made_pictures.make("Gemini Notebook: Generate Audio Overview", tmp_path, routes=("flux", "openverse"))
    assert seen == {"flux": "a stack of paper notes whose top pages curl into sound waves around headphones",
                    "openverse": "Gemini Notebook: Generate Audio Overview"}


def test_any_scene_is_drawn_and_no_answer_falls_back_to_the_topic(monkeypatch, tmp_path):
    """User 12-05: no extra bans on made pictures, the scene Claude gives is drawn."""
    monkeypatch.setattr(made_pictures, "_ask_claude", lambda prompt: '{"idea": "x", "scene": "a white robot with a '
                        'glowing brain types on a laptop"}')
    assert made_pictures.brief("Qwen4 on device")["scene"].startswith("a white robot")
    monkeypatch.setattr(made_pictures, "_ask_claude", lambda prompt: "")
    assert made_pictures.brief("Qwen4 on device") == {}


def test_only_money_refuses_a_made_picture(monkeypatch, tmp_path):
    import importlib

    import picture_gate
    real = importlib.reload(made_pictures)._usable  # conftest stubs _usable for the other tests
    monkeypatch.setattr(picture_gate, "inspect", lambda *a, **k: [{"kind": "logo", "money": False}])
    assert real("x.png", tmp_path, "t")
    monkeypatch.setattr(picture_gate, "inspect", lambda *a, **k: [{"kind": "mascot", "money": True}])
    assert not real("x.png", tmp_path, "t")


def test_the_brief_asks_for_one_picture_that_recalls_the_topic():
    p = made_pictures.BRIEF_PROMPT
    assert "ONE simple picture" in p and "No prices" in p and "robots" not in p
    assert "#f7f7f5" in made_pictures.STYLE and "#ff6b3d" in made_pictures.STYLE


# #60 (user 12-05: "o sürede adı geçen birşeyi ... görseller üretip koymalısın"): a picture per sentence / slide
def test_each_sentence_gets_its_own_picture_and_a_missing_one_takes_the_one_before(monkeypatch, tmp_path):
    drawn = []

    def draw(topic, out):
        drawn.append(topic)
        return None if "iki" in topic else _png(out)

    monkeypatch.setattr(made_pictures, "cloudflare", draw)
    got = made_pictures.for_lines(["bir **belge** dinle", "iki", "üç mikrofon"], tmp_path, "Gemini")
    assert drawn[0] == "bir belge dinle" and len(got) == 3 and got[1] == got[0] and got[2] != got[0]


def test_a_reels_picture_lines_are_the_hook_and_the_two_points():
    script = {"hook": "H", "key_points": [{"title": "A", "detail": "a"}, {"title": "B", "detail": "b"},
                                          {"title": "C", "detail": "c"}]}
    assert made_pictures.reel_lines(script) == ["H", "A. a", "B. b"]


def test_every_reel_and_the_carousel_use_the_sentence_pictures():
    for f in ("main.py", "src/guide_reel.py"):
        src = (ROOT / f).read_text(encoding="utf-8")
        assert "made_pictures.for_lines(made_pictures.reel_lines(script)" in src and "place_reel(" in src, f
    assert "_slide_pictures(" in (ROOT / "carousel.py").read_text(encoding="utf-8")


def test_a_made_storys_empty_news_slides_get_their_own_pictures(monkeypatch, tmp_path):
    from test_guide_carousel_1130 import _carousel_functions

    ns = _carousel_functions("chain_figure", "_slide_pictures")
    monkeypatch.setattr(made_pictures, "cloudflare", lambda topic, out: _png(out))
    script = {"slides": [{"role": "cover", "visual": "cover"}, {"role": "news", "title": "T", "body": "b",
                                                                "visual": "none", "visual_index": 0},
                         {"role": "news", "title": "U", "body": "c", "visual": "page", "visual_index": 0}]}
    article = {"figures": [], "title": "x", "proof_kind": "illustration"}
    ns["_slide_pictures"](script, article, tmp_path)
    s = script["slides"][1]
    assert s["visual"] == "figure" and s["visual_index"] == 1 and article["figures"][0]["credit"] == "Temsili görsel"
    assert script["slides"][2]["visual"] == "page"
    real = {"slides": [{"role": "news", "visual": "none"}]}
    ns["_slide_pictures"](real, {"figures": []}, tmp_path)  # a story with its own pictures is left alone
    assert real["slides"][0]["visual"] == "none"


# #60 (user 12-05: "etiketi kaldırılmış şekilde ... ilerde de böyle"): a made picture never says "KAYNAK <site>",
# and the voiced render (daily._keep_for_voice copies only proof / screenshot / fullpage) shows the same made pictures
def test_placed_reel_pictures_are_what_every_later_render_reads(tmp_path):
    from hyperframes_builder import SHOT_NAMES

    pics = [str(_png(tmp_path / f"p{i}.png", c)) for i, c in enumerate(("red", "green", "blue"))]
    keys = made_pictures.place_reel(pics, tmp_path / "lines" / "proof.png")
    assert keys["made"] is True and keys["pictures"] == pics
    assert keys["screenshot_path"].endswith(SHOT_NAMES[0]) and keys["fullpage_path"].endswith(SHOT_NAMES[1])
    for k in ("proof_path", "screenshot_path", "fullpage_path"):
        assert Path(keys[k]).exists()


def test_a_made_picture_carries_no_source_tag_in_the_reel():
    builder = (ROOT / "src" / "hyperframes_builder.py").read_text(encoding="utf-8")
    assert '"made": bool(capture.get("made"))' in builder
    tpl = (ROOT / "templates" / "hyperframes_news" / "index.html").read_text(encoding="utf-8")
    assert '"id":"made"' in tpl and 'querySelectorAll(".shot-tag, #hook-stamp")' in tpl
    guide = (ROOT / "src" / "guide_reel.py").read_text(encoding="utf-8")
    assert '"menu": [], "made": True}' in guide  # the topic picture alone, when the sentences got none
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "or [capture[\"proof_path\"]]" in main and "**made_pictures.place_reel(" in main
