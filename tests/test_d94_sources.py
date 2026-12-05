"""D-94 (user 11-29: "bir sürü AI araçları var, sen sadece birkaç tanesini takibe alıyorsun ... niş konularda"):
more tool sources, each measured open from the cloud first (probe 46199838696)."""
import fetcher


class _Resp:
    def __init__(self, data=None, content=b""):
        self._data, self.content = data, content

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def test_trending_hugging_face_spaces_become_tool_candidates(monkeypatch):
    spaces = [{"id": "hugging-apps/bfs-best-face-swap", "cardData": {"title": "Best Face Swap"}},
              {"id": "MiniMaxAI/minimax-h3-image", "cardData": {"title": "MiniMax H3 Image",
                                                                 "short_description": "Text to image with MiniMax H3"}},
              {"id": "Lakonik/pi-H3", "cardData": {}}]
    monkeypatch.setattr(fetcher.requests, "get", lambda *a, **k: _Resp(spaces))
    tools = fetcher.fetch_hf_spaces(3, set())
    assert [t.tool_name for t in tools] == ["MiniMax H3 Image", "pi-H3"]  # never a face swap
    assert str(tools[0].website_url) == "https://huggingface.co/spaces/MiniMaxAI/minimax-h3-image"
    assert tools[0].source == "Hugging Face Spaces"


def test_the_product_hunt_ai_feed_is_read_next_to_the_front_page():
    src = (fetcher.Path(fetcher.__file__).read_text(encoding="utf-8")
           if hasattr(fetcher, "Path") else open(fetcher.__file__, encoding="utf-8").read())
    assert 'PH_AI_FEED = "https://www.producthunt.com/feed?category=artificial-intelligence"' in src
    assert "for feed in (FEED_URL, PH_AI_FEED):" in src and "zip_longest(*feeds)" in src
    assert "tools += fetch_hf_spaces(HF_TOOLS" in src
