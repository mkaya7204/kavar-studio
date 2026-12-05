"""Fetch the latest SaaS / AI tools for video scripts.

Primary source is Product Hunt's public Atom feed (no API token needed).
If the feed is unreachable or yields nothing, a static sample list is
returned so the rest of the pipeline can still run.
"""

import html
import json
import time
from datetime import date
from pathlib import Path
from claude_usage import record as record_usage  # noqa: E402  D-48: Claude usage per step
import os
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit, urlunsplit

import requests
from pydantic import BaseModel, HttpUrl

FEED_URL = "https://www.producthunt.com/feed"
ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}
HEADERS = {"User-Agent": "Mozilla/5.0 (saas-video-automation)"}
TIMEOUT = 15


class Tool(BaseModel):
    tool_name: str
    tag_line: str
    website_url: HttpUrl
    description: str
    # D-73: what real users / reviewers found when they tried it (src/experiences.py), source named
    experiences: list[dict] = []
    source: str = "Product Hunt"  # D-74: where the tool was found
    discussion_url: str = ""  # D-74: a page where people who tried it comment (Hacker News thread)
    page_text: str = ""  # Plan 1 (#10): the tool's own page, as a visitor reads it
    proof_shows: str = ""  # Plan 1 (#10): what the picture under the hook really shows


SAMPLE_TOOLS = [
    Tool(
        tool_name="Notion",
        tag_line="The connected workspace for docs, wikis and projects",
        website_url="https://www.notion.so",
        description="All-in-one workspace that combines notes, docs, "
        "project management and AI assistance for teams.",
    ),
    Tool(
        tool_name="Zapier",
        tag_line="Automate workflows across 7,000+ apps",
        website_url="https://zapier.com",
        description="No-code automation platform that connects business "
        "apps and runs AI-powered workflows without engineering help.",
    ),
    Tool(
        tool_name="Grammarly",
        tag_line="AI writing assistance wherever you type",
        website_url="https://www.grammarly.com",
        description="AI writing assistant that checks grammar, tone and "
        "clarity across email, docs and browser apps.",
    ),
]


# Physical-product signals. Ambiguous words appear only as phrases, since SaaS
# copy says "full screen reminders", "help desk", "use case", "monitor your apps".
HARDWARE_TERMS = [
    "hardware", "laptop", "laptops", "notebook pc", "keyboard", "keyboards",
    "mouse", "mice", "trackpad", "tablet", "tablets", "smartphone", "headphones",
    "earbuds", "headset", "smartwatch", "wearable", "wearables", "gadget",
    "gadgets", "webcam", "charger", "power bank", "battery pack", "cable",
    "usb hub", "docking station", "screen protector", "phone case",
    "laptop case", "standing desk", "desk mat", "desk setup", "monitor arm",
    "3d printer", "drone", "smart glasses", "motorized", "wheels", "e-reader",
    "console", "robot vacuum", "physical product",
]
SOFTWARE_TERMS = [
    "ai", "saas", "software", "app", "apps", "tool", "tools", "platform", "web",
    "extension", "plugin", "api", "sdk", "mcp", "agent", "agents", "agentic",
    "automation", "automate", "workflow", "workflows", "open-source",
    "open source", "cloud", "llm", "llms", "browser", "dashboard", "chrome",
    "no-code", "low-code", "crm", "analytics", "assistant", "chatbot", "bot",
    "workspace", "infrastructure", "integration", "integrations", "observability",
    "mac", "macos", "windows", "ios", "android", "download", "signup", "sign up",
    "subscription", "subscriptions", "free trial", "editor", "ide", "developer",
    "developers", "github", "model", "models", "transcribe", "transcription",
    "compliance", "notepad", "operating system",
]
HARDWARE_DESC_CHARS = 300  # long marketing copy uses words like "cable" metaphorically


def _match(terms: list[str], text: str) -> list[str]:
    return [t for t in terms if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", text, re.I)]


def classify_tool(name: str, tag_line: str, description: str = "") -> tuple[bool, str]:
    """Decide if a product is a digital SaaS / AI tool. Hardware signals always win.

    Hardware is checked against the name, tag line and the opening of the
    description only; software signals may come from anywhere.
    """
    if hw := _match(HARDWARE_TERMS, f"{name} {tag_line} {description[:HARDWARE_DESC_CHARS]}"):
        return False, f"hardware: {', '.join(hw)}"
    if sw := _match(SOFTWARE_TERMS, f"{name} {tag_line} {description}"):
        return True, f"software: {', '.join(sw)}"
    return False, "no software signal"


def _strip_tags(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def _clean_url(url: str) -> str:
    """Drop query/fragment (e.g. ?ref=producthunt) from a resolved URL."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))


def _meta_description(page_html: str) -> str | None:
    for attr in ("og:description", "description"):
        tag = re.search(
            rf'<meta[^>]+(?:name|property)=["\']{attr}["\'][^>]*>', page_html, re.I
        )
        if tag:
            content = re.search(r'content=["\']([^"\']*)["\']', tag.group(0), re.I)
            if content and content.group(1).strip():
                return html.unescape(content.group(1).strip())
    return None


def _resolve_site(redirect_url: str) -> tuple[str, str | None]:
    """Follow Product Hunt's /r/p/ link to the real site; return (url, meta description)."""
    resp = requests.get(redirect_url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    return _clean_url(resp.url), _meta_description(resp.text)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in text if not unicodedata.combining(c)).lower())


SITES_PATH = Path(__file__).resolve().parent.parent / "state" / "tool_sites.json"
SITE_MISS_DAYS = 3  # a product whose site was not found is looked up again after this many days
SITE_KEEP_DAYS = 30


def _find_site(name: str, tag_line: str) -> tuple[str, str | None] | None:
    """D-68 (user 11-12: approved "araç aramasını ucuzlat"): the Product Hunt feed lists a product for days and
    every run looked every product up again with a Claude web search (212 searches in 8 days, 38 % of the
    cloud's Claude spend). A found site is kept in state/tool_sites.json; a miss is asked again after 3 days."""
    today, key = date.today(), _fold(name)
    try:
        sites = json.loads(SITES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        sites = {}
    hit = sites.get(key)
    if hit and (today - date.fromisoformat(hit["date"])).days < (SITE_KEEP_DAYS if hit["url"] else SITE_MISS_DAYS):
        return (hit["url"], hit.get("description")) if hit["url"] else None
    found = _find_site_with_claude(name, tag_line)
    sites[key] = {"url": found[0] if found else "", "description": found[1] if found else None,
                  "date": today.isoformat()}
    sites = {k: v for k, v in sites.items() if (today - date.fromisoformat(v["date"])).days < SITE_KEEP_DAYS}
    SITES_PATH.parent.mkdir(parents=True, exist_ok=True)
    SITES_PATH.write_text(json.dumps(sites, indent=1, ensure_ascii=False), encoding="utf-8")
    return found


def resolve_site(tool: dict) -> dict | None:
    """Plan 5 (#14): the official site of a ranked candidate that still points at Product Hunt, looked up only when
    the pipeline is about to try it (cached in state/tool_sites.json, D-68). None = no site found, skip it."""
    if "producthunt.com" not in str(tool.get("website_url", "")):
        return tool
    found = _find_site(tool["tool_name"], tool.get("tag_line", ""))
    if not found:
        return None
    url, description = found
    return {**tool, "website_url": url, "description": description or tool.get("description", "")}


def _find_site_with_claude(name: str, tag_line: str) -> tuple[str, str | None] | None:
    """Product Hunt answers 403 to cloud machines (GitHub Actions), so its /r/p/ redirect can't be
    followed there. Ask Claude Code (web search only) for the product's official site, then accept it
    only if the page loads and names the product."""
    exe = None if os.getenv("SCRIPT_WRITER_NO_CLI") else shutil.which("claude")
    if not exe:
        return None
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    schema = {"type": "object", "additionalProperties": False, "required": ["url"],
              "properties": {"url": {"type": "string"}}}
    prompt = (f'Find the official website of the software product "{name}" ("{tag_line}"), launched on '
              f"Product Hunt this week. Return its homepage URL, or \"\" if you are not sure it is this "
              f"exact product (not a similarly named one). Never return a producthunt.com, social media or "
              f"app store URL.")
    try:
        proc = subprocess.run([exe, "-p", "--output-format", "json", "--json-schema", json.dumps(schema),
                               "--tools", "WebSearch", "--allowedTools", "WebSearch", "--no-session-persistence"],
                              input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=180, env=env)
        record_usage("tool_site_search", proc.stdout)
        url = (json.loads(proc.stdout).get("structured_output") or {}).get("url", "").strip()
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return None
    if not url.startswith("http") or "producthunt.com" in url:
        return None
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException:
        return None
    if _fold(name)[:12] not in _fold(resp.text[:200_000]):
        return None  # the page doesn't even mention the product: wrong site
    return _clean_url(resp.url), _meta_description(resp.text)


def _parse_entry(entry: ET.Element) -> tuple[Tool | None, str]:
    """Return (tool, reason); tool is None when the entry is skipped."""
    name = (entry.findtext("a:title", "", ATOM_NS)).strip()
    content = html.unescape(entry.findtext("a:content", "", ATOM_NS))
    page_url = entry.find("a:link[@rel='alternate']", ATOM_NS)
    if not name or page_url is None:
        return None, "malformed entry"

    # Content is "<p>tagline</p><p><a>Discussion</a> | <a href=/r/p/..>Link</a></p>"
    paragraphs = re.findall(r"<p>(.*?)</p>", content, re.S)
    tag_line = _strip_tags(paragraphs[0]) if paragraphs else ""

    # Reject obvious hardware before spending a request on the product site.
    is_software, reason = classify_tool(name, tag_line)
    if not is_software and reason.startswith("hardware"):
        return None, reason

    redirect = re.search(r'href="(https://www\.producthunt\.com/r/p/[^"]+)"', content)
    website_url, description = page_url.get("href"), None
    if redirect:
        try:
            website_url, description = _resolve_site(redirect.group(1))
        except requests.RequestException:
            # blocked (cloud IPs get 403). Plan 5 / COMMITMENTS #14 (user-approved 11-12): the site is NOT looked up
            # here any more: every listed product got a Claude web search (34-45 % of production's Claude spend,
            # 11-12..11-18). The Product Hunt page stays; resolve_site() looks it up only for a candidate the
            # ranker chose and the pipeline actually tries.
            pass

    # Re-check with the site's own description, which often reveals what it is.
    is_software, reason = classify_tool(name, tag_line, description or "")
    if not is_software:
        return None, reason

    tool = Tool(
        tool_name=name,
        tag_line=tag_line,
        website_url=website_url,
        description=description or tag_line,
    )
    return tool, reason


def already_used(title: str, used_folded: set[str]) -> bool:
    """Same tool under a longer or shorter name counts too: "Nemotron 3.5 Super VL" after the
    "Nemotron 3.5" Reel (10-17). Names under 5 letters only match exactly ("Kai" vs "Kaiju")."""
    t = _fold(title)
    return bool(t) and any(t == u or (min(len(t), len(u)) >= 5 and (u in t or t in u)) for u in used_folded)


# D-74 (user 2026-11-14: "başka kaynaklardan da baksan, tek bir kaynakta sürekli olmayabilir veya başka kaynaklarda
# daha iyi kaliteli içerik yakalarsın"): Product Hunt lists this week's launches, which nobody has tried yet (D-73
# found no reports for them). Hacker News "Show HN" posts that people voted up over the last weeks come with a comment
# thread of people who tried the tool: a second source, and the place the experiences search starts.
HN_SEARCH = "https://hn.algolia.com/api/v1/search"
HN_DAYS = 45
HN_MIN_POINTS = 40
HN_MIN_COMMENTS = 10
HN_TOOLS = 4  # Show HN candidates added next to Product Hunt's
AI_WORDS = re.compile(r"\b(ai|llms?|gpt\w*|claude|gemini|agents?|agentic|chatbot|copilot|assistant|transcri\w*|"
                      r"voice|speech|image gen\w*|video gen\w*|diffusion|rag|ml|model|summari\w*)\b", re.I)


def _show_hn_tool(hit: dict) -> Tool | None:
    title = re.sub(r"^\s*Show HN:\s*", "", hit.get("title") or "", flags=re.I).strip()
    url = hit.get("url") or ""
    if not title or not url.startswith("http") or not AI_WORDS.search(title):
        return None
    parts = re.split(r"\s+[–—-]\s+|:\s+", title, maxsplit=1)  # "Name – what it does"
    name, tag = parts[0].strip(), (parts[1] if len(parts) > 1 else title).strip()
    is_software, _ = classify_tool(name, tag)
    if not is_software or len(name) > 40 or re.match(r"(i|we|made|built|my|a|an)\b", name, re.I):
        return None
    return Tool(tool_name=name, tag_line=tag, website_url=_clean_url(url), description=tag, source="Hacker News",
                discussion_url=f"https://news.ycombinator.com/item?id={hit.get('objectID')}")


def fetch_show_hn(limit: int = HN_TOOLS, skip: set[str] | None = None, now: float | None = None) -> list[Tool]:
    """Show HN AI tools of the last HN_DAYS with real attention (points and a comment thread), most discussed first."""
    if limit <= 0:
        return []
    since = int((now or time.time()) - HN_DAYS * 86400)
    params = {"tags": "show_hn", "hitsPerPage": 100,
              "numericFilters": f"created_at_i>{since},points>={HN_MIN_POINTS},num_comments>={HN_MIN_COMMENTS}"}
    try:
        resp = requests.get(HN_SEARCH, params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
    except (requests.RequestException, ValueError) as exc:
        print(f"[fetcher] Hacker News search failed ({exc}); Product Hunt only.")
        return []
    out = []
    for hit in sorted(hits, key=lambda h: h.get("num_comments") or 0, reverse=True):
        tool = _show_hn_tool(hit)
        if tool and not already_used(tool.tool_name, skip or set()) and \
                all(_fold(t.tool_name) != _fold(tool.tool_name) for t in out):
            out.append(tool)
        if len(out) >= limit:
            break
    return out


# D-82 / COMMITMENTS #26 (user 11-14 "bütün o haber kaynaklarından beslensek", 11-15 "Reel kaynağı yapalım"): tool
# Reels also come from GitHub (new AI projects people starred) and from the news channels (D-76) when they report a
# new AI app or assistant people can use. The ranker (content_ranker) still decides what a viewer can try.
GH_SEARCH = "https://api.github.com/search/repositories"
GH_DAYS = 30
GH_MIN_STARS = 300
GH_TOOLS = 3
GH_SKIP = re.compile(r"\b(awesome|list|tutorial|course|paper|papers|dataset|benchmark|book|interview|roadmap|"
                     r"prompts?|cheatsheet|examples?|learning|lessons?|curated|resources?)\b", re.I)
NEWS_TOOLS = 2  # Claude look-ups per run for a launch found on the news channels
LAUNCH_WORDS = re.compile(r"\b(launch\w*|introduc\w*|unveil\w*|releas\w*|debut\w*|rolls? out|now available|new app|"
                          r"tanıttı|duyurdu|yayınladı|kullanıma sundu|piyasaya)\b", re.I)


def _github_tool(repo: dict) -> Tool | None:
    desc = (repo.get("description") or "").strip()
    name = (repo.get("name") or "").strip()
    topics = " ".join(repo.get("topics") or [])
    if not desc or not name or repo.get("fork") or repo.get("archived"):
        return None
    if GH_SKIP.search(f"{name.replace('-', ' ')} {desc}") or not AI_WORDS.search(f"{desc} {topics}"):
        return None
    if not classify_tool(name, desc)[0]:
        return None
    home = (repo.get("homepage") or "").strip()
    site = home if home.startswith("http") and "github.com" not in home else repo.get("html_url", "")
    if not site.startswith("http"):
        return None
    return Tool(tool_name=name, tag_line=desc[:200], website_url=_clean_url(site), description=desc,
                source="GitHub", discussion_url=repo.get("html_url", ""))


def fetch_github(limit: int = GH_TOOLS, skip: set[str] | None = None, now: float | None = None) -> list[Tool]:
    """AI projects made in the last GH_DAYS that many people starred, most starred first."""
    if limit <= 0:
        return []
    since = time.strftime("%Y-%m-%d", time.gmtime((now or time.time()) - GH_DAYS * 86400))
    headers = dict(HEADERS, Accept="application/vnd.github+json")
    if token := os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    out: list[Tool] = []
    for topic in ("ai", "llm", "ai-agents"):
        params = {"q": f"topic:{topic} created:>{since} stars:>={GH_MIN_STARS}", "sort": "stars", "order": "desc",
                  "per_page": 30}
        try:
            resp = requests.get(GH_SEARCH, params=params, headers=headers, timeout=TIMEOUT)
            resp.raise_for_status()
            repos = resp.json().get("items", [])
        except (requests.RequestException, ValueError) as exc:
            print(f"[fetcher] GitHub search failed ({exc}).")
            continue
        for repo in repos:
            tool = _github_tool(repo)
            if tool and not already_used(tool.tool_name, skip or set()) and \
                    all(_fold(t.tool_name) != _fold(tool.tool_name) for t in out):
                out.append(tool)
            if len(out) >= limit:
                return out
    return out


NEWS_TOOL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["product", "url"],
                    "properties": {"product": {"type": "string"}, "url": {"type": "string"}}}
NEWS_TOOL_PROMPT = """A tech news channel ran this story:
title: {title}
summary: {summary}
channel article: {url}

Is it the launch of an AI app, assistant, agent or tool that an ordinary person can use now (not a model only \
developers call, not a deal, lawsuit, funding or research result)? If yes, return the product's name and the URL of \
its OWN page (the product's site or the company's announcement on its own domain; open it with WebFetch and check). \
Never a news site, social media, Reddit, YouTube or an app store. Otherwise return product "" and url ""."""


def launch_candidates(stories: list[dict]) -> list[dict]:
    """News-channel stories that look like a product launch, most channels first (discovery already sorts)."""
    return [s for s in stories if LAUNCH_WORDS.search(s.get("title", ""))]


def _news_tool(story: dict) -> Tool | None:
    exe = None if os.getenv("SCRIPT_WRITER_NO_CLI") else shutil.which("claude")
    if not exe:
        return None
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        proc = subprocess.run([exe, "-p", "--output-format", "json", "--json-schema", json.dumps(NEWS_TOOL_SCHEMA),
                               "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch,WebFetch",
                               "--no-session-persistence"],
                              input=NEWS_TOOL_PROMPT.format(title=story["title"], summary=story.get("summary", ""),
                                                            url=story["url"]),
                              capture_output=True, text=True, encoding="utf-8", timeout=240, env=env)
        record_usage("tool_from_news", proc.stdout)
        out = json.loads(proc.stdout).get("structured_output") or {}
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return None
    return news_tool_from(out, story)


def news_tool_from(out: dict, story: dict) -> Tool | None:
    """The answer only when it names a product and its own page loads and names it (never a news site)."""
    from discovery import _media, media_hosts
    product, url = (out.get("product") or "").strip(), (out.get("url") or "").strip()
    if not product or not url.startswith("http") or _media(url, media_hosts()) or "producthunt.com" in url:
        return None
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException:
        return None
    if _fold(product)[:12] not in _fold(resp.text[:300_000]):
        return None
    desc = _meta_description(resp.text) or story.get("summary") or story["title"]
    return Tool(tool_name=product, tag_line=story["title"][:200], website_url=_clean_url(resp.url),
                description=desc, source=story.get("source") or "News")  # a news article is no users' thread


NEWS_TOOLS_PATH = Path(__file__).resolve().parent.parent / "output" / "temp" / "news_tools.json"


def fetch_news_tools(limit: int = NEWS_TOOLS, skip: set[str] | None = None) -> list[Tool]:
    """Asked once a day: every Reel attempt runs the pipeline as its own process, so an in-memory cache made 6
    look-ups on 11-19 (run 44450359526) instead of 2. The day's answer is kept in output/temp/news_tools.json."""
    if limit <= 0:
        return []
    today = date.today().isoformat()
    try:
        kept = json.loads(NEWS_TOOLS_PATH.read_text(encoding="utf-8"))
        if kept.get("date") == today:
            return [t for t in (Tool(**x) for x in kept["tools"]) if not already_used(t.tool_name, skip or set())]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    out: list[Tool] = []
    try:
        from discovery import discover
        stories = launch_candidates(discover(30))
    except Exception as exc:  # noqa: BLE001  the channels are extra; Product Hunt still works
        print(f"[fetcher] news channels failed ({type(exc).__name__}).")
        stories = []
    for story in stories[:limit]:
        tool = _news_tool(story)
        if tool and not already_used(tool.tool_name, skip or set()) and \
                all(_fold(t.tool_name) != _fold(tool.tool_name) for t in out):
            out.append(tool)
    try:
        NEWS_TOOLS_PATH.parent.mkdir(parents=True, exist_ok=True)
        NEWS_TOOLS_PATH.write_text(json.dumps({"date": today, "tools": [t.model_dump(mode="json") for t in out]},
                                              ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return out


# D-94 (user 11-29: "bir sürü AI araçları var, sen sadece birkaç tanesini takibe alıyorsun ... niş konularda veya özel
# alanlarda"): measured open from the cloud (probe 46199838696): Product Hunt's AI topic feed (more than the front page)
# and Hugging Face's trending Spaces (new, often niche AI demos anyone can run in the browser).
PH_AI_FEED = "https://www.producthunt.com/feed?category=artificial-intelligence"
HF_SPACES = "https://huggingface.co/api/spaces"
HF_TOOLS = 3
HF_SKIP = re.compile(r"face ?swap|nsfw|undress|nude|deepfake|porn|leaderboard|arena|benchmark|duplicate|template",
                     re.I)


def _hf_space_tool(space: dict) -> Tool | None:
    sid = space.get("id") or ""
    card = space.get("cardData") or {}
    name = (card.get("title") or sid.split("/")[-1]).strip()
    desc = (card.get("short_description") or "").strip()
    text = f"{sid} {name} {desc}"
    if not sid or not name or HF_SKIP.search(text) or space.get("disabled"):
        return None
    return Tool(tool_name=name[:40], tag_line=(desc or name)[:200], website_url=f"https://huggingface.co/spaces/{sid}",
                description=desc or name, source="Hugging Face Spaces",
                discussion_url=f"https://huggingface.co/spaces/{sid}/discussions")


def fetch_hf_spaces(limit: int = HF_TOOLS, skip: set[str] | None = None) -> list[Tool]:
    """The week's trending Hugging Face Spaces (AI demos people run in the browser), most trending first."""
    if limit <= 0:
        return []
    try:
        resp = requests.get(HF_SPACES, params={"sort": "trendingScore", "limit": 40, "full": "true"},
                            headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        spaces = resp.json()
    except (requests.RequestException, ValueError) as exc:
        print(f"[fetcher] Hugging Face Spaces failed ({exc}).")
        return []
    out: list[Tool] = []
    for space in spaces if isinstance(spaces, list) else []:
        tool = _hf_space_tool(space)
        if tool and not already_used(tool.tool_name, skip or set()) and                 all(_fold(t.tool_name) != _fold(tool.tool_name) for t in out):
            out.append(tool)
        if len(out) >= limit:
            break
    return out


def fetch_latest_tools(limit: int = 3, use_sample: bool = False, verbose: bool = False,
                       exclude: set[str] | None = None) -> list[dict]:
    """Return up to `limit` recent SaaS / AI tools as JSON-serialisable dicts.

    Keys: tool_name, tag_line, website_url, description.
    Hardware and other non-software launches are filtered out. If the feed
    fails or yields fewer than `limit` tools, SAMPLE_TOOLS fill the gap.
    """
    tools: list[Tool] = []
    if not use_sample:
        try:
            skip = {_fold(n) for n in exclude or ()}
            feeds: list[list] = []
            for feed in (FEED_URL, PH_AI_FEED):  # D-94: the AI topic feed adds launches the front page misses
                try:
                    resp = requests.get(feed, headers=HEADERS, timeout=TIMEOUT)
                    resp.raise_for_status()
                    feeds.append(ET.fromstring(resp.content).findall("a:entry", ATOM_NS))
                except (requests.RequestException, ET.ParseError) as exc:
                    if feed == FEED_URL:
                        raise
                    print(f"[fetcher] Product Hunt AI feed failed ({exc}).")
            # one from each feed in turn, so the AI feed is not cut off when the front page fills the limit
            entries = [e for group in __import__("itertools").zip_longest(*feeds) for e in group if e is not None]
            seen_titles: set[str] = set()
            for entry in entries:
                if _fold(entry.findtext("a:title", "", ATOM_NS)) in seen_titles:
                    continue
                seen_titles.add(_fold(entry.findtext("a:title", "", ATOM_NS)))
                if already_used(entry.findtext("a:title", "", ATOM_NS), skip):
                    continue  # already made into a video
                tool, reason = _parse_entry(entry)
                if verbose:
                    name = entry.findtext("a:title", "?", ATOM_NS).strip()
                    print(f"[fetcher] {'KEEP' if tool else 'SKIP'} {name} ({reason})")
                if tool:
                    tools.append(tool)
                if len(tools) >= limit:
                    break
        except (requests.RequestException, ET.ParseError) as exc:
            print(f"[fetcher] Product Hunt feed failed ({exc}); using sample data.")
        # D-74: a second source with people who tried the tool
        tools += fetch_show_hn(HN_TOOLS, {_fold(n) for n in exclude or ()} | {_fold(t.tool_name) for t in tools})
        # D-82 (#26): GitHub and the news channels too
        tools += fetch_github(GH_TOOLS, {_fold(n) for n in exclude or ()} | {_fold(t.tool_name) for t in tools})
        tools += fetch_news_tools(NEWS_TOOLS, {_fold(n) for n in exclude or ()} | {_fold(t.tool_name) for t in tools})
        tools += fetch_hf_spaces(HF_TOOLS, {_fold(n) for n in exclude or ()} | {_fold(t.tool_name) for t in tools})

    if len(tools) < limit:
        if not use_sample:
            print(f"[fetcher] Only {len(tools)} SaaS tools in feed; filling with sample data.")
        tools += SAMPLE_TOOLS[: limit - len(tools)]
    return [t.model_dump(mode="json") for t in tools]


def fetch_latest_tools_json(limit: int = 3, use_sample: bool = False) -> str:
    return json.dumps(fetch_latest_tools(limit, use_sample), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    # Hardware pre-filter on real feed wording; software mentioning "screen" / "desk"
    # / "monitor" must not be mistaken for hardware.
    is_hardware = {
        ("Microsoft Surface Laptop Ultra", "Run 120B AI models locally on Microsoft's new Surface"): True,
        ("Amazon Alexa Tablets", "Full Google Play, Alexa+ and a Kindle reading mode"): True,
        ("Moonwalkers Dusk", "Strap-on motorized wheels that let you walk twice as fast"): True,
        ("Ahem!", "Full screen reminders for ADHD, time-blind & focused brains"): False,
        ("Cakie", "Turn screen recordings into prompts for AI agents"): False,
        ("Deskly", "AI help desk platform for support teams"): False,
        ("ProcBoss", "Run, deploy, monitor, and manage your apps across servers"): False,
    }
    for (name, tag), expected in is_hardware.items():
        _, reason = classify_tool(name, tag)
        assert reason.startswith("hardware") == expected, f"classify_tool({name!r}) -> {reason}"
    # A hardware word deep in long marketing copy must not reject real software.
    clippo_desc = "Orchestrate AI agents on a canvas. " + "x " * 200 + "Connect a cable from any note."
    assert classify_tool("Clippo", "Orchestrate AI agent teams", clippo_desc)[0]
    print(f"=== classify_tool: {len(is_hardware)} hardware/software cases OK ===")

    required = {"tool_name", "tag_line", "website_url", "description"}
    for label, sample in (("Product Hunt (live)", False), ("Sample fallback", True)):
        tools = fetch_latest_tools(limit=3, use_sample=sample, verbose=not sample)
        assert tools, f"{label}: no tools returned"
        for t in tools:
            missing = required - t.keys()
            assert not missing, f"{label}: missing keys {missing}"
            assert all(t[k] for k in required), f"{label}: empty field in {t}"
            ok, reason = classify_tool(t["tool_name"], t["tag_line"], t["description"])
            assert ok, f"{label}: non-SaaS tool selected: {t['tool_name']} ({reason})"
            print(f"  ✔ {t['tool_name']} is a SaaS/AI tool ({reason})")
        print(f"=== {label}: {len(tools)} tools OK ===")
        print(json.dumps(tools, indent=2, ensure_ascii=False))
