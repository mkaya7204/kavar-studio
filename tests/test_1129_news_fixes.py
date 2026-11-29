"""11-29 production (run 46219659998): both news carousels of 11-30 were rejected and 12:30 stayed empty.

1. Google DeepMind: the footer said "Kaynak: Google, 28 Kasım" (the date of the channel article that FOUND the story),
   the company's page said 24 Kasım. The night's dry run wrote "Apple, 28 Kasım'da iOS 27'yi duyurdu" the same way.
2. NVIDIA Nemotron: the writer chose figure 1 for the cover, the template drew the article's cover (a speed chart).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_a_found_story_never_carries_the_channels_date():
    src = (ROOT / "daily.py").read_text(encoding="utf-8")
    i = src.index('"found_via": item["source"]')
    assert '"date": None' in src[i:i + 300]


def test_the_cover_shows_the_figure_the_writer_chose():
    import carousel_renderer as cr

    article = {"cover_path": "cover.jpg", "figures": [{"n": 1, "path": "fig_1.png"}, {"n": 4, "path": "fig_4.png"}]}
    chose = {"slides": [{"role": "cover", "visual": "figure", "visual_index": 1}]}
    assert cr.cover_path(chose, article) == "fig_1.png"
    assert cr.cover_path({"slides": [{"role": "cover", "visual": "cover", "visual_index": 0}]}, article) == "cover.jpg"
    assert cr.cover_path({"slides": [{"role": "cover", "visual": "figure", "visual_index": 9}]}, article) == "cover.jpg"
    assert cr.cover_path({}, article) == "cover.jpg"
