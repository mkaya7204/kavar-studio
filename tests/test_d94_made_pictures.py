"""D-94 (user 11-29): a post with no picture of its own gets one made for it, in the user's order
("flux, Claude çizimi, kendi modelimiz, hazır görsel, sonrası kafana göre"), labelled on the picture."""
from pathlib import Path

from PIL import Image

import made_pictures

ROOT = Path(__file__).resolve().parent.parent


def test_the_users_order():
    assert made_pictures.ROUTES[:4] == ("flux", "claude", "cpu", "openverse")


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
    for r in ("flux", "claude", "cpu"):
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
