"""07:30 guide Reel (D-31, user 2026-10-18): KAVAR as the guide to AI products people already use.

"insanların kafası çok karışık ... biz yol göstericisi olacağız, doğru kullanım, doğru amaçla kullanım
... henüz bilmedikleri özellikler ya da kullanım yerine göre farklı modlarda veya şekillerde kullanılıyor".
One concept only: a feature of a known AI product (ChatGPT, Gemini, Claude, Copilot, YouTube, Android,
WhatsApp...) and how to use it right: where it is, what to ask, which mode fits which job. Steps:
  1. candidates   the companies' own blogs (news_sources.json "feeds"), last GUIDE_DAYS, unused, ranked
                  by content_ranker inside the guide concept (usable today by a Turkish viewer)
  2. page         the company's own post is captured; facts and pictures come only from it (the
                  company's own press images, CLAUDE.md §1.9)
  3. Reel         guide script, silent draft voice, the same template and editor as every Reel; an
                  approved Reel is rebuilt with George (D-30). Writes output/temp and output/final like main.py.

    python src/guide_reel.py         # heavy (render): cloud only
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from article_capture import capture_article, informative  # noqa: E402
from carousel_writer import _ask, _revision_prompt  # noqa: E402
from content_ranker import rank  # noqa: E402
from distribution import build_post  # noqa: E402
from hyperframes_builder import FINAL_PATH, SHOT_NAMES, _fit_whole, _shot_frame, build_video_hyperframes  # noqa: E402
from media_capturer import CaptureError  # noqa: E402
from news_fetcher import SOURCES_PATH, _items, load_history, load_titles, mark_used, seen_story  # noqa: E402
from script_writer import (NO_PRICE_RULE, SYSTEM_PROMPT, ScriptDraft, VideoScript,  # noqa: E402
                           _load_history, _load_language, _save_history, _script_price_mentions, cta_rule,
                           judge_hooks, reel_rule_problems)
from tts_engine import reel_voice, voice_for  # noqa: E402
from voice_final import save_capture  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMP_DIR = ROOT / "output" / "temp"
WORK = ROOT / "output" / "guide"
GUIDE_DAYS = 14  # a feature stays worth explaining for weeks, unlike a news story
POOL = 100  # candidates sent to the ranker (D-65: six guide-only sources; at 60 the newest posts pushed them out)
PER_FEED = 5
GUIDE_FEED_POSTS = 15  # D-41: posts per guide-only source
TRIES = 6  # pages tried per morning: OpenAI refuses the cloud reader at times, Samsung times out (10-18 dry run)
WORDS = (32, 38)  # same as the other Reels: under 26 s

GUIDE_RULES = """

THIS REEL IS DIFFERENT: it is KAVAR's 07:30 GUIDE Reel, not news and not a new tool. KAVAR shows people \
how to use AI products they already have, the right way: a feature they don't know yet, where it is, \
and which mode or way fits which job. The "tool" is the product the feature belongs to.
- hook: the viewer's goal or problem in plain words ("... yapmak istiyorsan", "... biliyor muydun?"), \
not the company's announcement. No "duyurdu", "tanıttı" in the hook.
- point1: names the product and the feature, and where to find it (~3 s).
- point2: how to use it: what to tap or ask, one concrete step.
- point3: when it is the right choice, or which mode fits which job, or one tip from the page.
- why: what the viewer gains. key_points follow point1-3 in the same order.
- Facts only from the COMPANY PAGE below: never add features, menus, steps or limits it doesn't state. \
If the page says the feature is rolling out, limited to some countries, in beta, or comes with a plan (e.g. Pro, Plus, a subscription) or uses credits, say so briefly (D-32): the viewer must know whether they can use it. Never amounts or free / paid.
- Only what an everyday user does in the app. If the page also covers developers (API, SDK, ADK, \
benchmarks), leave that out: "Kodun gece boyu hızlanıyor" overstated a developer kit (10-18 dry run).
- hashtags: the product and the feature first, one guide tag (#ipucu or #nasılyapılır), #yapayzeka only \
when the feature is AI."""


SECOND_CHANCE = ROOT / "state" / "guide_second_chance.json"


def returned_today() -> set[str]:
    """Guide posts given back today (daily.second_chance): they wait for tomorrow, so the same morning never
    renders the same rejected topic again."""
    try:
        given = json.loads(SECOND_CHANCE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    today = datetime.now().strftime("%Y-%m-%d")
    return {url for url, day in given.items() if day == today}


def fetch_guide(limit: int = POOL) -> list[dict]:
    """Unused posts of the companies' own blogs from the last GUIDE_DAYS, newest first, plus the guide-only
    sources (D-41: news_sources.json "guide_feeds", official feature announcements such as Workspace Updates)."""
    config = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    feeds = config["feeds"] + config.get("guide_feeds", [])
    guide_only = {f["name"] for f in config.get("guide_feeds", [])}
    since = datetime.now(timezone.utc) - timedelta(days=GUIDE_DAYS)
    used = set(load_history()) | returned_today()
    used_titles = load_titles()  # D-75: the same story told on another blog, in other words, is used too
    items = []
    for feed in feeds:
        try:
            items += _items(feed)
        except Exception as exc:  # noqa: BLE001  one dead feed never stops the morning
            print(f"[guide] {feed['name']} skipped: {type(exc).__name__}")
    seen: set[str] = set()  # D-65: "Google Blog" carries the same posts as the Gemini / Workspace / Android feeds
    fresh = [i for i in items if i["date"] and i["date"] >= since and i["url"] not in used
             and not seen_story(i["title"], used_titles)
             and not (i["url"] in seen or seen.add(i["url"]))
             and not re.search(r"weekly recap", i["title"], re.I)]  # Workspace's weekly lists are no single feature
    fresh.sort(key=lambda i: i["date"], reverse=True)
    # at most PER_FEED posts per blog: OpenAI's customer stories and NVIDIA filled the whole pool, and the
    # Gemini app post never reached the ranker (10-18 dry run)
    per_feed: dict[str, list[dict]] = {}
    for i in fresh:
        per_feed.setdefault(i["source"], []).append(i)
    # a guide-only source posts many small features a week (Workspace: 22 in 14 days), most for admins: more of
    # them reach the ranker, which keeps the ones a viewer can use
    fresh = sorted((i for src, posts in per_feed.items()
                    for i in posts[:GUIDE_FEED_POSTS if src in guide_only else PER_FEED]),
                   key=lambda i: i["date"], reverse=True)
    for i in fresh:
        i["date"] = i["date"].isoformat()
    # D-91 (user 11-27): the official help centres' how-to pages join the pool after the blog posts, so the guide
    # slots never run dry (100 posts, 0 fit on 11-25..11-27); each page is used once (history), like a post
    return fresh[:limit] + help_topics(config.get("guide_pages", []), used, used_titles)


HELP_PER_PAGE = 12  # unused how-to pages per help centre offered each morning, in the centre's own order
from help_centres import HELP_HEADERS, HELP_LINK, help_links  # noqa: E402,F401  D-93: shared with probe.yml


def help_topics(pages: list[dict], used: set[str], used_titles: list[str]) -> list[dict]:
    """Unused how-to pages of the help centres in news_sources.json "guide_pages" (D-91), as pool items."""
    import requests

    now = datetime.now(timezone.utc).isoformat()
    items = []
    for page in pages:
        try:
            r = requests.get(page["url"], headers=HELP_HEADERS, timeout=20)
            r.raise_for_status()
        except Exception as exc:  # noqa: BLE001  one dead help centre never stops the morning
            print(f"[guide] {page['name']} skipped: {type(exc).__name__}")
            continue
        free = [(u, t) for u, t in help_links(r.text, page["url"])
                if u not in used and not seen_story(t[:110], used_titles)]
        # a different slice each day: pages the ranker never keeps (privacy, sign-in) don't hold the same 12 places
        start = (datetime.now().timetuple().tm_yday * HELP_PER_PAGE) % len(free) if free else 0
        for url, text in (free[start:] + free[:start])[:HELP_PER_PAGE]:
            items.append({"title": text[:110], "url": url, "source": page["name"], "summary": text[:300],
                          "date": now, "help_page": True})
    return items


def _video_frames(videos: list[str], folder: Path) -> list[str]:
    """One still from each of the page's own videos (feature demos), taken 40% in, past the title card."""
    out = []
    for n, src in enumerate(videos, 1):
        still = folder / f"video_{n}.png"
        try:
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    src], capture_output=True, text=True, timeout=60)
            at = float(probe.stdout.strip() or 0) * 0.4
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", src, "-frames:v", "1",
                            str(still)], capture_output=True, timeout=120)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        if still.exists():
            out.append(str(still))
    return out


def _frames(page: dict, folder: Path, topic: str = "") -> dict | None:
    """proof.png and the two shots, all from the company's own page: the feature's own pictures first
    (the article's figures and stills from its videos, usually the product's screen), the cover last.
    The page itself is never used: shrunk or cropped, its text was unreadable (editor, 10-18 dry runs,
    twice), and an abstract cover (a big "4") proved nothing, so it only fills in when nothing else exists.
    D-90: every picture is inspected first (src/picture_gate.py); only usable ones (a product screen, an output, a
    diagram or readable text, no money) are proof or shots, best first. Until 11-23 pictures[0] was the proof unseen
    (video stills, header photos and faces went under the hook: Google 10-30, 11-11, 11-14, 11-17). None usable =
    None (the topic is dropped before a script is written)."""
    import picture_gate

    folder.mkdir(parents=True, exist_ok=True)
    pictures = [f["path"] for f in page.get("figures", [])] + _video_frames(page.get("videos", []), folder)
    if page.get("cover_path") and informative(page["cover_path"]):  # D-40: never an abstract cover (the "4")
        pictures.append(page["cover_path"])
    if not pictures:
        return None
    infos = picture_gate.inspect(pictures, folder, topic or page.get("title", ""))
    if infos is None:
        print("   [gate] no picture check (no answer): the page's order is kept")
        menu = []
    else:
        menu = picture_gate.order(infos)
        if refused := picture_gate.reasons(infos):
            print(f"   [gate] refused pictures: {refused}")
        if not menu:
            return None
        pictures = [m["path"] for m in menu]
    _place(pictures, folder)
    domain = (urlsplit(page["url"]).hostname or "").removeprefix("www.")
    return {"screenshot_path": str(folder / SHOT_NAMES[0]), "fullpage_path": str(folder / SHOT_NAMES[1]),
            "proof_path": str(folder / "proof.png"), "logo_path": None, "domain_label": domain,
            "pictures": pictures,  # src/reel_fixer.py may choose others when the editor rejects the draft
            "picture_check": infos or [], "menu": menu}  # D-90: agent_tools refuses the refused ones


def _place(pictures: list[str], folder: Path) -> None:
    _fit_whole(pictures[0]).save(folder / "proof.png")  # D-38: whole, never cropped (10-21: cut on the left)
    # every shot is a whole picture; with too few pictures one comes back whole. The "closer look" crop
    # (the middle 64 %) cut the text at its edges: "in Google Mee" rejected on 10-23 (D-42)
    for i, name in enumerate(SHOT_NAMES, 1):
        with Image.open(pictures[i % len(pictures)]) as img:
            img = img.convert("RGB")
            if img.width < 960:
                img = img.resize((960, round(img.height * 960 / img.width)), Image.LANCZOS)
            img.thumbnail((960, 1300), Image.LANCZOS)
            _shot_frame(img, folder / name)


def _frames_from(capture: dict, first: int, folder: Path) -> dict:
    """D-90: the claim check found the headline proven by another usable picture: that one goes under the hook."""
    menu = capture["menu"]
    menu = [menu[first]] + [m for i, m in enumerate(menu) if i != first]
    pictures = [m["path"] for m in menu]
    _place(pictures, folder)
    print(f"   [gate] the headline is proven by picture {first}: it goes under the headline")
    return {**capture, "pictures": pictures, "menu": menu}


CHAIN_KINDS = {  # D-93: what the editor and the writer must know about where the pictures came from
    "company": "the pictures are the company's own.",
    "own": "the pictures are screens of the product's public page captured by KAVAR (never say 'denedik').",
    "users": "the pictures are real users' public screenshots, their source written on each picture and in the caption "
             "(the user's D-93 exception for guide posts).",
    "made": "no real screen exists anywhere: the picture was MADE for the topic and says 'Temsili görsel' on it (D-94); "
            "never present it as the product's real screen.",
    "experiences": "no screen exists: the picture is the product's own name / logo (D-77 brand), the post leads with "
                   "what real users reported (summarised, source named).",
}


def chain_note(chain: dict) -> str:
    """D-93: the writer's note on the pictures' source (never 'denedik'), with the users' findings for step 4."""
    step = chain["step"]
    if step == "company":
        return ""
    note = "\n\nNOTE ON THE PICTURES: " + CHAIN_KINDS[step]
    if step in ("own", "users"):
        note += (" Never write that we (KAVAR) tried it. You may say 'kullanıcıların paylaştığı ekran' only for "
                 "users' screenshots.") if step == "users" else " Never write that we (KAVAR) tried it."
    if found := chain.get("experiences"):
        note += ("\nWHAT REAL USERS REPORTED (summarised; name the source when you use one, e.g. 'Reddit'te "
                 "kullananlar ... diyor'; never 'denedik'):\n"
                 + "\n".join(f"- {e['source']}: {e['finding']}" for e in found))
    return note


def picture_chain(c: dict, page: dict, product: str) -> tuple[dict | None, dict]:
    """D-93 (user 11-29: "biri olmazsa bulunmazsa diğerine geçer"): the company's page, then our own capture of the
    product's public page, then real users' public screenshots, then users' words with the product's own name /
    logo picture. Every picture still goes through picture_gate (D-90)."""
    import guide_pictures as gp

    folder, topic = TEMP_DIR / "guide_frames", c.get("title", "")
    if capture := _frames(page, folder, topic):
        return capture, {"step": "company"}
    print("   [pictures] no usable picture on the company's page: trying the next source (D-93)")
    home = gp.product_home((c.get("rank") or {}).get("company", ""), c.get("source", ""), topic, product)
    # 2a: the company's own screens on its App Store page (no sign-in; probe 46198910626: 8-9 for each AI app)
    if files := gp.app_store_screens([c.get("source", ""), product], WORK / "chain"):
        if capture := _frames({"url": "https://apps.apple.com/", "figures": [{"path": f} for f in files]}, folder,
                              topic):
            print("   [pictures] step 2a: the company's own App Store screens")
            return capture, {"step": "own", "home": home or "https://apps.apple.com/"}
    if home and (files := gp.own_screens(home, WORK / "chain")):
        if capture := _frames({"url": home, "figures": [{"path": f} for f in files]}, folder, topic):
            print(f"   [pictures] step 2: our own capture of {gp.host(home)}")
            return capture, {"step": "own", "home": home}
    users = gp.user_screens(product, topic, WORK / "chain")
    if users and (capture := _frames({"url": users[0]["post_url"], "figures": [{"path": u["path"]} for u in users]},
                                     folder, topic)):
        kept = [u for u in users if u["path"] in capture["pictures"]]
        print(f"   [pictures] step 3: users' screenshots ({', '.join(u['source'] for u in kept)})")
        return capture, {"step": "users", "users": kept, "credit": gp.credit_line(kept)}
    # D-94 (user 11-29): a picture made for the topic, in the user's order (FLUX, Claude's drawing, our own model, a
    # free-licence photo ...), labelled "Temsili görsel" on the picture; the words carry the facts
    import made_pictures
    import made_watch

    made_pictures.ATTEMPTS.clear()
    made_watch.record("start", kind="guide_reel", topic=f"{product}: {topic}", url=page.get("url", ""),
                      why=f"no usable picture: company page, App Store / own capture "
                          f"({gp.host(home) if home else 'no product page'}), users' screenshots {len(users)}")
    made = made_pictures.make(f"{product}: {topic}", WORK / "chain" / "made", context=c.get("summary", ""))
    if not made:
        made_watch.record("drawn", kind="guide_reel", topic=product, wanted=1, made=0,
                          routes="; ".join(made_pictures.ATTEMPTS), next="users' words + name / logo, else skipped")
    if made:
        _place([made[0]["path"]], folder)
        print(f"   [pictures] step 4: a picture made for the topic ({made[0]['route']})")
        return ({"screenshot_path": str(folder / SHOT_NAMES[0]), "fullpage_path": str(folder / SHOT_NAMES[1]),
                 "proof_path": str(folder / "proof.png"), "logo_path": None, "domain_label": "",
                 "pictures": [made[0]["path"]], "picture_check": [], "menu": [], "made": True},
                {"step": "made", "route": made[0]["route"], "home": home})
    found = gp.experiences(product, topic, page["url"])
    if found and home:
        from brand_picture import brand_picture

        if proof := brand_picture(home, folder / "brand"):
            _place([proof], folder)
            print(f"   [pictures] step 4: {len(found)} users' reports, the product's own name / logo picture")
            return ({"screenshot_path": str(folder / SHOT_NAMES[0]), "fullpage_path": str(folder / SHOT_NAMES[1]),
                     "proof_path": str(folder / "proof.png"), "logo_path": None, "domain_label": gp.host(home),
                     "pictures": [proof], "picture_check": [], "menu": []},
                    {"step": "experiences", "experiences": found, "home": home})
    print(f"   [pictures] nothing usable: own capture {'none' if not home else 'refused'}, users' screenshots "
          f"{len(users)}, users' reports {len(found)}")
    return None, {}


def _gated_script(product: str, page: dict, tool: dict, capture: dict) -> dict | None:
    """D-90 layer 4: write, judge the hook, then check it against the pictures and the source; the problems go back to
    the writer once. Still failing = None: the topic is dropped before George, a render or the editor are spent."""
    import picture_gate

    menu, feedback = capture.get("menu") or [], ""
    source = page["text"][:8000]
    for attempt in (1, 2):
        script = write_script(product, page, menu, feedback)
        if script is None:
            print("   no valid script")
            return None
        script = picture_gate.drop_ai_tags(judge_hooks(script, tool), source)
        problems, proof = picture_gate.check(script, menu, source)
        if not problems:
            return {**script, "_proof": proof}
        print(f"   [gate] script {attempt} refused before voicing: {'; '.join(problems)[:600]}")
        feedback = "; ".join(problems)
    print("   [gate] the script still promises what the pictures / the source don't show: skipped")
    return None


def write_script(product: str, page: dict, menu: list[dict] | None = None, feedback: str = "") -> dict | None:
    import picture_gate

    language = _load_language()
    low, high = WORDS
    prompt = (f"Write the Reel in language code '{language}', voiceover {low}-{high} words (hard limit: under "
              f"26 seconds).\n\nProduct / company: {product}\n\nCOMPANY PAGE ({page['url']}, published "
              f"{page.get('published') or '?'}):\n{page['text'][:6000]}"
              + (f"\n\n{picture_gate.menu(menu)}" if menu else "")  # D-90: the writer sees the pictures first
              + f"\n\n{cta_rule(_load_history())}"  # #13: the guide Reel's closing rotates too (fix every path)
              + (f"\n\nAn earlier script for this page was refused before voicing: {feedback} Write it again so "
                 "that none of these problems is left." if feedback else ""))
    system = SYSTEM_PROMPT + GUIDE_RULES
    fallback = None
    for attempt in range(1, 4):
        draft, used_model, source = _ask(prompt, system, ScriptDraft)
        if draft is None:
            return fallback.model_dump(mode="json") if fallback else None
        try:
            script = VideoScript(**draft, tool_name=product, website_url=page["url"], source=source, model=used_model)
        except ValueError as exc:
            problems = str(exc)[:600]
        else:
            if script.voiceover_words > high:
                problems = f"voiceover has {script.voiceover_words} words; max {high}: cut a sentence"
            elif bad := _script_price_mentions(script):
                problems = f"remove every price mention ({', '.join(bad)}). {NO_PRICE_RULE}"
            elif rules := reel_rule_problems(script):
                fallback = fallback or script
                problems = "; ".join(rules)
            else:
                return script.model_dump(mode="json")
        print(f"[guide_reel] draft {attempt} rejected: {problems[:400]}")
        prompt = _revision_prompt(prompt, draft, problems).replace("carousel", "Reel script")
    return fallback.model_dump(mode="json") if fallback else None


def make_guide_reel() -> int:
    if url := os.getenv("KAVAR_GUIDE_URL"):  # remake one post's Reel by hand (produce.yml guide_url, dry runs)
        print(f"▶ Rehber Reel from {url} (guide_url)", flush=True)
        return _make_from([{"url": url, "title": url, "source": urlsplit(url).hostname or "?"}])
    fresh = fetch_guide()
    # A product we posted news about is still a guide topic ("haberi verdik, şimdi nasıl kullanılır"): the same
    # post is never reused (history), but a "repeat" product is kept, after the fresh ones (10-18: Gemini 4
    # Argon in the Gemini app was dropped as a repeat of the news carousel).
    scored = rank(fresh, "guide_reel", kind_prefix="guide_reel")
    ranked = [c for c in scored if (c.get("rank") or {}).get("fits", True)]
    candidates = sorted(ranked, key=lambda c: bool((c.get("rank") or {}).get("repeat")))
    print(f"▶ Rehber Reel: {len(fresh)} company posts, {len(candidates)} fit the guide concept", flush=True)
    _log_pool(fresh, scored)
    for c in candidates[:10]:
        r = c.get("rank") or {}
        print(f"   rank {r.get('score', '-'):>2} [{c['source']}] {c['title'][:70]} ({str(r.get('reason', ''))[:80]})")
    return _make_from(candidates[:TRIES])


def _log_pool(fresh: list[dict], scored: list[dict]) -> None:
    """11-27: '100 company posts, 0 fit' three mornings running (8 fit on 11-12, when the 18:00 guide carousel
    started sharing this pool) and the log never said why. Now it says: per source how many posts, how many the
    ranker kept, and the best-scored posts it put off concept with its reason."""
    by_source: dict[str, list[int]] = {}
    for c in scored:
        r = c.get("rank") or {}
        n = by_source.setdefault(c.get("source", "?"), [0, 0])
        n[0] += 1
        n[1] += bool(r.get("fits", True))
    print("   [pool] " + ", ".join(f"{s} {k}/{n}" for s, (n, k) in sorted(by_source.items())), flush=True)
    off = sorted((c for c in scored if not (c.get("rank") or {}).get("fits", True)),
                 key=lambda c: -(c.get("rank") or {}).get("score", 0))
    for c in off[:8]:
        r = c["rank"]
        print(f"   [pool] OFF {r.get('score', '-'):>2} [{c.get('source', '?')}] {c['title'][:70]} "
              f"({str(r.get('reason', ''))[:110]})", flush=True)
    unscored = sum(1 for c in scored if not c.get("rank"))
    if unscored:
        print(f"   [pool] {unscored} posts got no score from the ranker", flush=True)


def _make_from(candidates: list[dict]) -> int:
    for c in candidates:
        print(f"\n--- {c['source']}: {c['title']}", flush=True)
        try:
            page = capture_article(c["url"], WORK / "page")
        except CaptureError as exc:
            print(f"   capture failed: {exc}")
            continue
        # a guide_url remake has no ranking: the page's own site name ("Meta"), never the host (about.fb.com)
        # ...and without "Newsroom" / "Blog": "Meta Newsroom" made the writer explain the site in the voiceover
        site = re.sub(r"\s+(Newsroom|News|Blog|Press|Stories)$", "", page.get("publisher") or "", flags=re.I)
        product = (c.get("rank") or {}).get("company") or site or c["source"]
        capture, chain = picture_chain(c, page, product)
        if capture is None:
            print("   no usable picture anywhere (company page, our own capture, users' screenshots, users' words; "
                  "D-90 / D-93): skipped before writing")
            continue
        page = {**page, "text": page["text"] + chain_note(chain)}
        tool = {"tool_name": product, "website_url": page["url"],
                "kind": "07:30 GUIDE Reel (D-31): how to use a feature of a known AI product the right way. "
                        "Facts and steps come only from the company's own page (article); " + CHAIN_KINDS[chain["step"]],
                "article": page["text"][:6000],
                "post_url": c["url"], "post_title": c.get("title", ""),  # daily.py: one second chance (11-27)
                "post_source": c.get("source", ""),  # D-91: the 18:00 guide carousel takes the same topic first
                "picture_source": chain["step"],  # D-93
                **({"proof_kind": "brand"} if chain["step"] == "experiences" else {}),
                **({"proof_kind": "illustration"} if chain["step"] == "made" else {}),
                **({"experiences": chain["experiences"]} if chain.get("experiences") else {})}
        script = _gated_script(product, page, tool, capture)
        if script is None:
            continue
        if credit := chain.get("credit"):  # D-93 step 3: the users' screenshots are credited in the caption
            script["caption"] = f"{script.get('caption', '').rstrip()}\n\n{credit}"
        if capture["menu"] and script.get("_proof") and script["_proof"] < len(capture["menu"]):
            capture = _frames_from(capture, script.pop("_proof"), TEMP_DIR / "guide_frames")
        script.pop("_proof", None)
        if chain["step"] == "made":  # #60: each sentence under a picture gets the picture of what it says
            import made_pictures

            if pics := made_pictures.for_lines(made_pictures.reel_lines(script), WORK / "chain" / "lines", product,
                                               c.get("summary", "")):
                capture = {**capture, **made_pictures.place_reel(pics, capture["proof_path"])}
                print(f"   [pictures] a picture for each sentence: {len(pics)}")
            import made_watch

            made_watch.record("drawn", kind="guide_reel", topic=product, wanted=len(made_pictures.reel_lines(script)),
                              made=len(set(pics)) if pics else 0, routes="; ".join(made_pictures.ATTEMPTS))
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        (TEMP_DIR / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        (TEMP_DIR / "tool.json").write_text(json.dumps(tool, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"   hook: \"{script['hook']}\", {script['voiceover_words']} words")
        voice = reel_voice(script["voiceover"], voice=voice_for(_load_language()))
        save_capture(capture)
        video = build_video_hyperframes(script, capture, voice["audio_path"], FINAL_PATH)
        print(f"   {video['duration_sec']}s, {video['scenes']}")
        _save_history(VideoScript.model_validate(script))
        mark_used(c["url"], c.get("title", ""))  # the news carousels never take the same post
        post = build_post(script, video)
        (FINAL_PATH.parent / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"✅ Reel: {FINAL_PATH}")
        return 0
    print("✖ no company post fit for a guide Reel this morning")
    return 1


if __name__ == "__main__":
    sys.exit(make_guide_reel())
