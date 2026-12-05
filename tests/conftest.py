"""Invariant tests: the user's locked decisions (CLAUDE.md §1) as code.

Offline: no network, no Claude, no renders. A failing test means a locked decision broke;
fix the code, not the test, unless the user changed the decision.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
os.environ["SCRIPT_WRITER_NO_CLI"] = "1"  # never reach Claude from a test
os.environ.pop("ANTHROPIC_API_KEY", None)

import json  # noqa: E402

import pytest  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _ledger_in_tmp(monkeypatch, tmp_path):
    """D-39: tests never write the real failure ledger (state/failures.json, state/self_correct.json)."""
    import failures

    monkeypatch.setattr(failures, "LEDGER", tmp_path / "_ledger" / "failures.json")
    monkeypatch.setattr(failures, "ACTIONS", tmp_path / "_ledger" / "self_correct.json")
    import claude_usage  # D-48: nor the real usage log

    monkeypatch.setattr(claude_usage, "LOG", tmp_path / "_ledger" / "claude_usage.jsonl")
    import made_watch  # #60: nor the real made-picture watch

    monkeypatch.setattr(made_watch, "LOG", tmp_path / "_ledger" / "made_watch.jsonl")
    # D-74/D-75/D-76: no news channel or Show HN request, and no write to the real record of recent posts
    import discovery
    import fetcher
    import recent_posts

    monkeypatch.setattr(discovery, "channels", lambda: [])
    monkeypatch.setattr(fetcher, "HN_TOOLS", 0)
    monkeypatch.setattr(recent_posts, "PATH", tmp_path / "_ledger" / "recent_posts.json")
    monkeypatch.setattr(recent_posts, "QUEUE_DIR", tmp_path / "_ledger" / "queue")
    # 11-28: test_d56 reached the real kept-Reel step, downloaded the ChatGPT kit and voiced it with George in the
    # cloud (D-46). No test lists the kept-reels release or runs src/voice_kept.py.
    import kept_reels

    def _no_george(kit):
        raise AssertionError("a test tried to voice a kept Reel with George (D-46)")

    monkeypatch.setattr(kept_reels, "_assets", lambda: [])
    monkeypatch.setattr(kept_reels, "voice", _no_george)
    monkeypatch.setattr(kept_reels, "USED", tmp_path / "_ledger" / "kept_used.json")
    import tts_engine  # and no test reaches ElevenLabs unless it mocks the call itself

    def _no_network(*a, **k):
        raise AssertionError("a test tried to call ElevenLabs (D-46)")

    monkeypatch.setattr(tts_engine.requests, "post", _no_network)
    # D-93 / D-94: no test makes a picture (FLUX Space, Claude, a CPU model) or asks the App Store / Reddit archive /
    # Bluesky / the web for one; a test that needs a route sets it itself
    import guide_pictures
    import made_pictures

    for route in made_pictures.ROUTES:
        monkeypatch.setattr(made_pictures, route, lambda topic, out: None)
    monkeypatch.setattr(made_pictures, "_usable", lambda path, folder, topic: True)
    monkeypatch.setattr(made_pictures, "_ask_claude", lambda prompt: "")  # #52: no test asks Claude for an idea
    monkeypatch.setattr(guide_pictures, "app_store_screens", lambda names, folder: [])
    monkeypatch.setattr(guide_pictures, "own_screens", lambda home, folder: [])
    monkeypatch.setattr(guide_pictures, "user_screens", lambda product, topic, folder: [])
    monkeypatch.setattr(guide_pictures, "experiences", lambda product, topic, url: [])


@pytest.fixture
def news_script() -> dict:
    """A real news carousel that passed the editor (FLUX.3 "Biz denedik", 2026-10-16)."""
    return json.loads((FIXTURES / "news_carousel.json").read_text(encoding="utf-8"))


@pytest.fixture
def trial_article() -> dict:
    """Its article.json: two of our test outputs, the second one is the cover."""
    return json.loads((FIXTURES / "trial_article.json").read_text(encoding="utf-8"))
