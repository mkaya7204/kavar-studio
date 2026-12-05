"""#60 watch (user 12-06: "bu durumu takip eden ... sadece bilgi versin ... unutmasın"): every post whose pictures were
made is recorded step by step and shown at every fetch / production log; the watch only records."""
from pathlib import Path

import made_watch

ROOT = Path(__file__).resolve().parent.parent


def test_rows_are_recorded_and_reported():
    assert "none in the last 2 days" in made_watch.report(2)[0]
    made_watch.record("start", kind="tool_reel", topic="T", why="no clean product screen")
    made_watch.record("drawn", kind="tool_reel", topic="T", wanted=3, made=3, routes="cloudflare OK 6s")
    lines = made_watch.report(2)
    assert "2 events" in lines[0] and "kind=tool_reel" in lines[1] and "routes=cloudflare OK 6s" in lines[2]


def test_the_watch_never_stops_the_system(monkeypatch, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setattr(made_watch, "LOG", blocker / "cannot" / "made_watch.jsonl")  # a folder under a file
    made_watch.record("start", kind="x")  # no exception
    assert made_watch.rows() == []


def test_every_made_picture_path_and_the_reports_are_watched():
    src = {f: (ROOT / f).read_text(encoding="utf-8") for f in ("main.py", "src/guide_reel.py", "carousel.py",
                                                               "daily.py")}
    for f in ("main.py", "src/guide_reel.py", "carousel.py"):
        assert 'made_watch.record("start"' in src[f] and 'made_watch.record("drawn"' in src[f], f
    d = src["daily.py"]
    assert 'made_watch.record("verdict", kind=f"{kind}_reel"' in d and 'made_watch.record("verdict", kind="carousel"' in d
    assert 'made_watch.record("crash"' in d and '"[made-watch]" in l' in d
    assert d.count("made_watch.report(") == 3  # the production log, every fetch, `daily.py made`
