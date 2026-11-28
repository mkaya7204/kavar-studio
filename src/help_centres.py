"""The article links of an official help centre's index page (D-91), in a module light enough for probe.yml.

D-93 (user 11-29): the guide pool reads more products' help centres than Google's and OpenAI's. Three link shapes:
Google support (/<product>/answer/<id>), Intercom (/en/articles/<id>-<slug>: OpenAI, Anthropic, Perplexity, Suno,
Gamma) and Zendesk (/hc/<lang>/articles/<id>: ElevenLabs, Grammarly, Midjourney, DeepL)."""
from __future__ import annotations

import html as html_lib
import re
from urllib.parse import urljoin, urlsplit

HELP_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                              "Chrome/130 Safari/537.36"}
HELP_LINK = re.compile(r'<a[^>]+href="((?:https://[a-z0-9.-]+)?/(?:[a-z]+/answer/\d+|(?:[a-z-]+/)?articles/\d+[^"?#]*'
                       r'|hc/[a-z-]+/articles/\d+[^"?#]*)[^"]*)"[^>]*>(.*?)</a>', re.S)


def help_links(html_text: str, index_url: str) -> list[tuple[str, str]]:
    """(url, text) of the articles an official help centre's page lists, cleaned and once each."""
    out: dict[str, str] = {}
    for href, inner in HELP_LINK.findall(html_text):
        url = urljoin(index_url, html_lib.unescape(href))
        parts = urlsplit(url)
        lang = re.search(r"(?:^|&)hl=([a-z-]+)", parts.query or "")
        url = f"{parts.scheme}://{parts.netloc}{parts.path}" + (f"?hl={lang.group(1)}" if lang else "")
        text = re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", inner))).strip()
        if text and url not in out:
            out[url] = text
    return list(out.items())
