"""KAVAR's daily autopilot: produce in the morning, publish at fixed times.

    python daily.py produce        # 06:30: 2 news carousels + 1 Reel, each reviewed by the editor
    python daily.py publish 1      # 12:30 / 18:00 / 20:30: publish queue item 1 / 2 / 3
    python daily.py status         # what is queued / published today
    python daily.py fetch          # download today's cloud production (GitHub Actions) to this PC
    python daily.py check          # Instagram login, quota and tunnel smoke test (publishes nothing)
    python daily.py reserve [keep HH:MM | used N]   # approved posts kept for empty slots (D-37)

Windows Task Scheduler runs these (setup_tasks.ps1). Only content the editor review
(src/editor_review.py) passes is queued; a carousel the editor wants fixed is rewritten,
re-rendered and reviewed once more. Story frames that need a poll / link sticker are not
published (the API can't add stickers). Everything is logged to output/logs/<date>.log.
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from brand_picture import BRAND_ENV  # noqa: E402  D-77
from carousel import produce_news  # noqa: E402
from carousel_renderer import RenderError  # noqa: E402
from content_ranker import rank  # noqa: E402
from editor_review import review_carousel, review_reel  # noqa: E402
from media_capturer import CaptureError  # noqa: E402
from news_fetcher import fetch_news, load_history, mark_used, unmark  # noqa: E402
from discovery import company_page, discover  # noqa: E402
from model_trial import testable_first  # noqa: E402
from news_writer import NewsScript, revise_for_editor  # noqa: E402
from reel_metrics import log_reel  # noqa: E402
from reel_metrics import update as update_metrics  # noqa: E402
from reel_qa import cut_frames, first_frame_report, make_cover, pacing_report  # noqa: E402
import claude_usage  # noqa: E402
import failures  # noqa: E402
import made_watch  # noqa: E402  #60 watch: only records
import recent_posts  # noqa: E402
import reserve  # noqa: E402
from tts_engine import DRAFT_ENV  # noqa: E402
from script_writer import SHORT_ENV, reel_seconds  # noqa: E402

SCHEDULE_PATH = ROOT / "schedule.json"
QUEUE_DIR = ROOT / "output" / "queue"
LOG_DIR = ROOT / "output" / "logs"
REELS_DIR = ROOT / "output" / "reels"
SURPLUS_DIR = ROOT / "output" / "reserve"
MAX_NEWS_TRIES = 6


def log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:  # 11-09: Windows cp1254 console vs "GPT‑6" (U+2011) stopped fetch half way
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(enc, "replace").decode(enc), flush=True)
    with open(LOG_DIR / f"{date.today().isoformat()}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def schedule() -> dict:
    return json.loads(SCHEDULE_PATH.read_text(encoding="utf-8"))


def publish_lag() -> int:
    """D-56 (user 2026-11-03): a run makes the NEXT day's posts; the morning "yükle" schedules what the
    day before made and keeps the new run for tomorrow. schedule.json publish_lag_days (0 = old same-day flow)."""
    try:
        return int(schedule().get("publish_lag_days", 0))
    except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return 0


def queue_day() -> date:
    """The day a production run's queue is for (D-56: production day + publish_lag_days)."""
    return date.today() + timedelta(days=publish_lag())


_PRODUCING = False  # set by produce(): its queue is the one for queue_day(), not today's posts


def queue_path(day: date | None = None) -> Path:
    return QUEUE_DIR / f"{(day or (queue_day() if _PRODUCING else date.today())).isoformat()}.json"


def load_queue(day: date | None = None) -> list[dict]:
    try:
        return json.loads(queue_path(day).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _rel(path: Path) -> str:
    """Queue paths are relative to the project, so a queue made in the cloud works on the PC."""
    return Path(path).resolve().relative_to(ROOT).as_posix()


def save_queue(items: list[dict], day: date | None = None) -> None:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    queue_path(day).write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- produce

def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3}


def _same_story(a: str, b: str) -> bool:
    """Two feeds covering one event (Verge + TechCrunch on Nadella) must not both run."""
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.4


def _apply_fixes(folder: Path, verdict: dict) -> bool:
    """D-40: the writer carries out the editor's "fix" inside every rule (slides, story, caption; wrong
    pictures dropped). Only if the writer can't, the editor's own slide text is pasted in, as before."""
    path = folder / "carousel.json"
    script = json.loads(path.read_text(encoding="utf-8"))
    try:
        article = json.loads((folder / "article" / "article.json").read_text(encoding="utf-8"))
        revised = revise_for_editor(script, verdict, article)
    except Exception as exc:  # noqa: BLE001  the old way below still runs
        log(f"   writer could not apply the editor's fixes: {type(exc).__name__}: {str(exc)[:200]}")
        revised = None
    if revised is not None:
        log(f"   the writer rewrote it for the editor (pictures dropped on slides {verdict.get('bad_visual_slides', [])})")
        script = revised
    else:
        for f in verdict.get("fixes", []):
            i = f["slide"] - 1
            if 0 <= i < len(script["slides"]):
                script["slides"][i]["title"] = f["title"]
                script["slides"][i]["body"] = f["body"]
        try:
            NewsScript.model_validate(script)
        except Exception as exc:  # the fix itself broke a rule: don't publish
            log(f"   editor fixes break the rules: {str(exc)[:200]}")
            return False
    path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([sys.executable, "carousel.py", "--rerender", str(folder)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode == 0


def _reviewed_news(folder: Path) -> tuple[bool, list[str]]:
    verdict = review_carousel(folder)
    log(f"   editor: {verdict['verdict']} {verdict['problems'][:4]}")
    for round_ in range(1, FIX_ROUNDS + 1):
        if verdict["verdict"] != "fix":
            break
        if not _apply_fixes(folder, verdict):
            return False, verdict["problems"]
        verdict = review_carousel(folder)
        log(f"   editor (after fixes {round_}): {verdict['verdict']} {verdict['problems'][:4]}")
    try:  # #60 watch: what the editor said about a carousel of made pictures (only recorded)
        made = json.loads((folder / "article" / "article.json").read_text(encoding="utf-8")).get("proof_kind")
    except (OSError, ValueError):
        made = None
    if made == "illustration":
        made_watch.record("verdict", kind="carousel", folder=folder.name, verdict=verdict["verdict"],
                          problems=verdict["problems"][:3])
    return verdict["verdict"] == "publish", verdict["problems"]


FIX_ROUNDS = 2  # 2026-10-15: two carousels died on small second-round fixes (one word, one date)


def _claude_limit() -> bool:
    """11-19 run 44450359526: after the weekly limit answered, 36 more calls failed. Stop trying for this run; a later
    run (cron-job.org / produce.yml backups) after the reset makes the day."""
    why = claude_usage.limit_reached()
    if why:
        log(f"Claude limit reached ({why[:90]}): no more tries in this run; a run after the reset makes the day")
    return bool(why)


def produce_news_items(count: int, taken: set[str] | None = None) -> list[dict]:
    """taken: companies the day's other carousels already carry (D-88: two carousels of one company never)."""
    items, chosen_titles, chosen_companies, tries, lookups = [], [], set(taken or ()), 0, 0
    blocked = set(failures.blocked_hosts())  # D-39: hosts that kept failing are skipped for 7 days
    # "Biz denedik" (agreed 2026-10-15): new models we can run ourselves come first; then the stories
    # that reach more people (D-29, src/content_ranker.py)
    # D-76: stories the news channels ran, also of companies we don't follow; written only from the company's page
    try:
        found = discover(20)
    except Exception as exc:  # noqa: BLE001  the channels are extra; the companies' own blogs still work
        log(f"discovery failed: {type(exc).__name__}: {str(exc)[:200]}")
        found = []
    candidates = rank(testable_first(fetch_news(20)) + found, "news_carousel")  # 20: more sources since D-29
    log(f"news: {len(candidates)} fresh candidates")
    for c in candidates:
        if r := c.get("rank"):
            log(f"   rank {r['score']:>2} {r['category']:<20} {'' if r['fits'] else 'off-concept '}"
                f"{'repeat ' if r['repeat'] else ''}{c['title'][:70]} ({r['reason'][:90]})")
    for item in candidates:
        if _claude_limit():  # 11-19: no more tries after the limit answered
            break
        if len(items) >= count or tries >= MAX_NEWS_TRIES:
            break
        r = item.get("rank") or {}
        # 11-14 dry run: a testable model the ranker marked as a repeat (Gemini 4 Hydrogen, already queued for
        # 11-15) was still written first; a tested model may be off-concept, never a repeat
        if r and (r["repeat"] or (not r["fits"] and not item.get("testable"))):
            # 10-17 dry run: a gaming promotion (DLSS on GeForce NOW) reached 18:00 because off-concept
            # stories were only moved down; now they are never used
            log(f"   skip ({'repeat' if r['repeat'] else 'off-concept'}): {item['title']}")
            continue
        # D-75: one story per brand family a day (Gemini, YouTube, Android ... are all Google)
        company = (r.get("brand") or r.get("company") or "").strip().lower()
        if company and company in chosen_companies:  # one story per company a day (3 of 4 were NVIDIA, 10-16)
            log(f"   skip (already a {company} story today): {item['title']}")
            continue
        host = urlsplit(item["url"]).hostname or ""
        if host in blocked:  # 10-17: openai.com answered 403 to the cloud three times, using half the tries
            log(f"   skip ({host} refuses this machine): {item['title']}")
            continue
        if any(_same_story(item["title"], t) for t in chosen_titles):
            log(f"   skip (same story): {item['title']}")
            continue
        if item.get("discovered"):  # D-76: to the company's own page, or not at all
            if lookups >= DISCOVERY_LOOKUPS:
                continue
            lookups += 1
            page = company_page(item)
            mark_used(item["url"])  # the channel's article is never looked up twice
            if not page or page["url"] in load_history():
                log(f"   skip (no own page of the company, found on {item['source']}): {item['title']}")
                continue
            log(f"   found on {item['source']} ({item['mentions']} channels); the company's own page: {page['url']}")
            # the channel's date is ITS article's date, not the company page's (11-29: "Apple 28 Kasım'da iOS 27'yi
            # duyurdu" from a 9to5-style list on apple.com/os/ios; DeepMind's footer said 28 Kasım, its page 24):
            # the date comes from the company's page, or none is written
            item = {**item, "url": page["url"], "found_via": item["source"], "source": page["company"] or item["source"],
                    "date": None}
            host = urlsplit(item["url"]).hostname or ""
            if host in blocked:
                continue
        log(f"news: {item['source']} - {item['title']}")
        tries += 1
        try:
            folder = produce_news(item)
            ok, problems = _reviewed_news(folder)
        except Exception as exc:  # one bad story never stops the day (any capture / write / render / review error)
            log(f"   failed: {type(exc).__name__}: {str(exc)[:300]}")
            if re.search(r"HTTP (401|403|429)\b", str(exc)):
                blocked.add(host)
                tries -= 1  # a refusal costs seconds, not a real try
            mark_used(item["url"])  # a failed story: its URL only, the same news elsewhere may still work
            failures.record("news", "news", item["title"], f"{type(exc).__name__}: {exc}", item["url"],
                            rendered=False)
            continue
        if ok:
            failures.ok("news", "news", item["title"], item["url"])
            tested = "trial_note" in json.loads((folder / "article" / "article.json").read_text(encoding="utf-8"))
            items.append({"kind": "carousel", "folder": _rel(folder), "title": item["title"], "tested": tested,
                          "category": (item.get("rank") or {}).get("category", ""), "style": _style(folder)})
            chosen_titles.append(item["title"])
            chosen_companies.add(company)
        else:
            # D-67 (RISKS.md, open since 10-24): the story is marked used when its carousel is rendered, before
            # the editor. With no answer from the editor (Claude usage limit, 11-10) a good story was used up.
            unanswered = any("gave no verdict" in p for p in problems)
            if unanswered:
                unmark(item["url"], item.get("title", ""))
                log(f"   the editor gave no answer, not queued; the story stays unused for the next run: {folder.name}")
            else:
                log(f"   rejected, not queued: {folder.name}")
            failures.record("news", "news", item["title"], "; ".join(problems), item["url"], rendered=not unanswered)
    # a carousel with our own test takes the day's first carousel slot
    return sorted(items, key=lambda i: not i["tested"])


def _style(folder: Path) -> str:
    """D-86: the carousel's style (E / F / G, "" for the old template), kept in the queue for the numbers."""
    try:
        script = json.loads((folder / "carousel.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    style = script.get("style", "")
    log(f"   style {style or 'old template'}: {script.get('style_reason', '')}")
    return style


GUIDE_CAROUSEL_TRIES = 2  # D-72: company pages tried for the 18:00 guide carousel


MONEY_TOPIC = re.compile(r"\b(shop\w*|shopping|buy\w*|purchas\w*|checkout|pric\w*|deals?|discounts?|coupons?|"
                         r"payments?|pay|wallet|cart|subscri\w*|billing|alışveriş|fiyat\w*|indirim\w*|ödeme\w*)\b", re.I)


def _morning_guide_topic() -> list[dict]:
    """The company post of this queue day's approved 07:30 guide Reel, as a guide carousel candidate (D-91)."""
    for q in load_queue(queue_day()):
        if q.get("kind") == "reel" and q.get("concept") == "guide" and q.get("status") == "ready" and q.get("post_url"):
            return [{"url": q["post_url"], "title": q.get("post_title") or q.get("title", ""),
                     "source": q.get("post_source") or q.get("title", ""), "summary": "", "morning_topic": True}]
    return []


def produce_guide_carousel() -> dict | None:
    """D-72 (user 2026-11-12: "D onay veriyorum olsun"): the 18:00 carousel is a saveable guide to an AI feature of
    a known product, from the company's own page (the guide Reel's sources, D-31/D-41), ranked for saving."""
    from guide_reel import fetch_guide
    # D-91 (user 11-27 "İkisi birlikte yapalım"): the morning's approved guide Reel's topic is tried first, so one
    # good guide topic serves both guide slots and the shared pool lasts (it ran dry 11-25..11-27)
    morning = _morning_guide_topic()
    candidates = morning + rank(fetch_guide(), "guide_carousel")
    log(f"guide carousel: {len(candidates)} company posts" + (f" (first the 07:30 Reel's topic: {morning[0]['title']})"
                                                            if morning else ""))
    tries = 0
    for item in candidates:
        if _claude_limit():  # 11-19: no more tries after the limit answered
            break
        if tries >= GUIDE_CAROUSEL_TRIES:
            break
        r = item.get("rank") or {}
        if r and (not r["fits"] or r["repeat"]):
            continue
        # 11-14 dry run 43571295790: a shopping guide (Edge) carried prices on its cover; a guide about buying or
        # paying can't be written without them (§1.1), so such pages are never chosen for the guide carousel
        if MONEY_TOPIC.search(f"{item['title']} {item.get('summary', '')}"):
            log(f"   skip (shopping / payment topic, §1.1): {item['title']}")
            continue
        tries += 1
        log(f"guide carousel: {item['source']} - {item['title']}")
        try:
            folder = produce_news({**item, "concept": "guide"})
            ok, problems = _reviewed_news(folder)
        except Exception as exc:  # noqa: BLE001  one bad page never stops the day
            log(f"   failed: {type(exc).__name__}: {str(exc)[:300]}")
            mark_used(item["url"])
            failures.record("news", "guide_carousel", item["title"], f"{type(exc).__name__}: {exc}", item["url"],
                            rendered=False)
            continue
        if ok:
            failures.ok("news", "guide_carousel", item["title"], item["url"])
            return {"kind": "carousel", "folder": _rel(folder), "title": item["title"], "tested": False,
                    "concept": "guide", "category": r.get("category", ""), "style": _style(folder),
                    "company": (r.get("brand") or r.get("company") or "").strip().lower()}
        if any("gave no verdict" in p for p in problems):
            unmark(item["url"], item.get("title", ""))
        log(f"   rejected, not queued: {folder.name}")
        failures.record("news", "guide_carousel", item["title"], "; ".join(problems), item["url"])
    return None


DISCOVERY_LOOKUPS = 4  # D-76: company-page searches per run for stories found on the news channels

REEL_TIMEOUT = 1800  # seconds per Reel run; the job has 120 min for everything
REEL_ATTEMPTS = 3  # rendered Reels per day; 1 in 7 passed the editor on 2026-10-13/14, so retry with the next tool
GUIDE_ATTEMPTS = 2  # 07:30 guide Reel drafts per morning (silent drafts cost no voice, D-30); the rest waits for it
# D-33 fixed a rejected silent draft twice (src/reel_fixer.py); D-38 (user 2026-10-22) switched it off: its fixes
# cropped the proof picture (cut text in 12 of 14 fix rounds, 10-19..10-21). D-42 (user 10-23: "düzeltilerek uygun
# hale getirilecek varsa yapmayıp boş denilmesinden bıktım") turns it on again: the crops are gone (whole pictures,
# windows end in a gap, shots never reach the frame's edge) and every fixed draft is measured for cuts first.
# D-45: the fixer is now our agent (src/reel_agent.py), which renders and looks up to 3 times inside one round;
# one round per draft keeps the morning inside the job's time.
REEL_FIX_ROUNDS = 1
# D-47 (user 10-23: "haftalık token yetersiz kalır ... yayın saatinde yayınlamak olan yetişmez"): the agent runs at
# most this many times per production run (each session is up to 12 min of Claude), on the first rejections
AGENT_SESSIONS_PER_RUN = 2
_agent_sessions = 0
GUIDE_EXTRA = 2  # D-42: guide Reel drafts the rest stage may make for a Reel slot that is still empty
REEL_SECONDS = (14.0, 27.6)  # the editor's 14-26 s rule + the crow's 1.6 s sign-off (D-69), checked again on the voiced Reel
# D-71: the KISA Reel has its own length (script_writer.reel_seconds); it is the second tool Reel, the 11:45 one


JOB_BUDGET = 105 * 60  # produce.yml gives the job 120 min; stop starting Reel renders after this
_STARTED = time.monotonic()


def _time_for_a_reel() -> bool:
    return time.monotonic() - _STARTED + REEL_TIMEOUT <= JOB_BUDGET + 15 * 60


def produce_reel(short: bool = False) -> dict | None:
    """short: a KISA Reel (D-71), 10-12 s with one point, marked variant \"kisa\" in the queue."""
    for attempt in range(1, REEL_ATTEMPTS + 1):
        if _claude_limit():  # 11-19: no more tries after the limit answered
            break
        if not _time_for_a_reel():
            log("reel: no time left in the job for another render")
            return None
        # D-77 (user 11-14): the product's name + logo picture only as the last resort, on the last attempt
        last = attempt == REEL_ATTEMPTS
        log(f"reel: running the video pipeline (attempt {attempt}/{REEL_ATTEMPTS})"
            + (" [last resort: name / logo picture allowed]" if last else "") + (" [KISA]" if short else ""))
        if last:
            os.environ[BRAND_ENV] = "1"
        try:
            item, rendered = _reel_attempt(short=short)
        except Exception as exc:  # noqa: BLE001  D-49: one broken attempt never ends the day's tool Reels
            log(f"   reel attempt failed: {type(exc).__name__}: {str(exc)[:300]}")
            continue
        finally:
            os.environ.pop(BRAND_ENV, None)
        if item or not rendered:  # queued, or the pipeline found nothing to film
            return item
    return None


def produce_trial_reel(news: list[dict]) -> dict | None:
    """"Biz denedik" Reel (agreed 2026-10-16) from the day's tested carousel; None if there is none
    or the editor rejects it (the tool Reel is made instead)."""
    tested = next((n for n in news if n.get("tested")), None)
    if not tested:
        return None
    if failures.paused("trial"):  # D-39
        log("reel: Biz denedik Reels are paused by the failure ledger (state/self_correct.json)")
        return None
    log(f"reel: Biz denedik Reel from {tested['folder']}")
    try:
        item, _ = _reel_attempt([sys.executable, "src/trial_reel.py", str(ROOT / tested["folder"])])
    except Exception as exc:  # the tool Reel is still made
        log(f"   Biz denedik Reel failed: {type(exc).__name__}: {str(exc)[:300]}")
        return None
    return item


def _voice_approved_reel(out: Path) -> bool:
    """D-30 (the user, 2026-10-18): the editor approved the silent draft, so George speaks now, once.
    The voiced Reel replaces the draft in `out` and must pass the measured first-frame and length checks."""
    try:
        proc = subprocess.run([sys.executable, "src/voice_final.py"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=REEL_TIMEOUT)
    except subprocess.TimeoutExpired:
        log(f"   voiced render timed out after {REEL_TIMEOUT}s")
        return False
    for line in proc.stdout.splitlines()[-4:]:
        log("   " + line)
    if proc.returncode != 0:
        log("   no voice for the approved Reel (both ElevenLabs accounts refused?): Reel not made")
        return False
    final = ROOT / "output" / "final"
    for name in ("final_video.mp4", "post.json", "reel_qa.json"):
        if (final / name).exists():
            shutil.copy(final / name, out / name)
    make_cover(out / "final_video.mp4", out)
    first, dur = first_frame_report(out / "final_video.mp4", out), pacing_report(out / "final_video.mp4")["duration_sec"]
    low, high = reel_seconds(_script_variant(out))
    if not first["ok"] or not low <= dur <= high:
        log(f"   voiced Reel failed the measured checks: first frame ok={first['ok']}, {dur:.1f}s")
        return False
    if cut := cut_frames(out / "final_video.mp4", out):
        # D-49 (10-24 gerty: approved, voiced, then dropped for a cut at 11.25 s): rebuilt still on the same
        # George audio (voice_final keeps it), never voiced again
        log(f"   voiced Reel: a picture runs off the frame at {cut[:6]} s; rebuilding it still on the same voice")
        if cut := _voiced_still_rebuild(out):
            log(f"   voiced Reel still cut at {cut[:6]} s after the still rebuild; not queued")
            return False
    log(f"   voiced with George: {dur:.1f}s")
    return True


def _script_variant(out: Path) -> str:
    try:
        return json.loads((out / "script.json").read_text(encoding="utf-8")).get("variant", "")
    except (OSError, json.JSONDecodeError):
        return ""


def _voiced_still_rebuild(out: Path) -> list[float]:
    """The approved Reel again without the shot zoom, on the George audio already made (REUSE_VOICE_ENV);
    returns the seconds still cut ([] = clean, files in `out` replaced)."""
    from voice_final import REUSE_VOICE_ENV

    capture_path = ROOT / "output" / "temp" / "capture.json"
    try:
        capture = json.loads(capture_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [-1.0]
    if capture.get("still"):
        return cut_frames(out / "final_video.mp4", out)
    capture_path.write_text(json.dumps({**capture, "still": True}, indent=2, ensure_ascii=False), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != DRAFT_ENV}
    try:
        proc = subprocess.run([sys.executable, "src/voice_final.py"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=REEL_TIMEOUT,
                              env={**env, REUSE_VOICE_ENV: "1"})
    except subprocess.TimeoutExpired:
        return [-1.0]
    if proc.returncode != 0:
        log("   voiced still rebuild failed: " + (proc.stderr or proc.stdout or "").strip()[-300:])
        return [-1.0]
    final = ROOT / "output" / "final"
    for name in ("final_video.mp4", "post.json", "reel_qa.json"):
        if (final / name).exists():
            shutil.copy(final / name, out / name)
    make_cover(out / "final_video.mp4", out)
    return cut_frames(out / "final_video.mp4", out)


DRY_ENV = "KAVAR_DRY"  # produce.yml dry=yes (D-46)
VOICE_KIT = "_voice"  # inside a Reel's folder: what voice.yml needs to voice it later


def _keep_for_voice(out: Path) -> None:
    """D-46 (the user, 10-23: "deneme veya işte reel ararken yada reel de düzenleme ekleme yapılırken seslendirme
    kullanılmayacak"): an approved Reel of a test run stays silent. Its words, facts and the exact pictures are
    kept in <reel>/_voice, so voice.yml can voice the same Reel once, if it is chosen to go out."""
    temp = ROOT / "output" / "temp"
    kit = out / VOICE_KIT
    shutil.rmtree(kit, ignore_errors=True)
    kit.mkdir(parents=True)
    for name in ("script.json", "tool.json"):
        if (temp / name).exists():
            shutil.copy(temp / name, kit / name)
    try:
        capture = json.loads((temp / "capture.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        capture = {}
    for key in ("proof_path", "screenshot_path", "fullpage_path", "logo_path"):
        src = Path(capture[key]) if capture.get(key) else None
        if src and src.exists():
            dst = kit / f"{key}{src.suffix}"
            shutil.copy(src, dst)
            capture[key] = _rel(dst)
    capture.pop("pictures", None)  # the fixer's choices are made; the voiced Reel shows exactly these
    (kit / "capture.json").write_text(json.dumps(capture, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def _still_if_cut(out: Path) -> list[float]:
    """D-42: the draft is measured before the editor sees it. A picture running off the frame (the cut text
    the editor rejected on 10-19, 10-21, 10-22 and 10-23) rebuilds the same Reel without the shot zoom, on
    the silent voice; returns the seconds still cut ([] = clean)."""
    cut = cut_frames(out / "final_video.mp4", out)
    if not cut:
        return []
    log(f"   measured: a picture runs off the frame at {cut[:6]} s; rebuilding it without the zoom")
    capture_path = ROOT / "output" / "temp" / "capture.json"
    try:
        capture = json.loads(capture_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cut
    if capture.get("still"):
        return cut
    capture_path.write_text(json.dumps({**capture, "still": True}, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        proc = subprocess.run([sys.executable, "src/voice_final.py"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=REEL_TIMEOUT,
                              env={**os.environ, DRAFT_ENV: "1"})
    except subprocess.TimeoutExpired:
        log("   still rebuild timed out")
        return cut
    if proc.returncode != 0:
        log("   still rebuild failed: " + (proc.stderr or proc.stdout or "").strip()[-300:])
        return cut
    _copy_draft(out, json.loads((ROOT / "output" / "temp" / "script.json").read_text(encoding="utf-8")))
    cut = cut_frames(out / "final_video.mp4", out)
    log(f"   after the still rebuild: {f'still cut at {cut[:6]} s' if cut else 'no picture runs off the frame'}")
    return cut


def _review(out: Path, script: dict, tool: dict) -> dict:
    """The measured cut check first (a cut the rebuild can't remove is a reject the fixer works on), then the
    editor."""
    if cut := _still_if_cut(out):
        return {"verdict": "reject", "problems": [f"görsel kenardan kesik (ölçüldü: {cut[:6]} s); kesik yazı kabul "
                                                  f"edilmez, görseli bütün gösteren başka bir görsel seç"], "fixes": []}
    return review_reel(out / "final_video.mp4", script, tool)


def _copy_draft(out: Path, script: dict) -> None:
    """The rendered draft (output/final) and its script into the Reel's folder."""
    final = ROOT / "output" / "final"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("final_video.mp4", "post.json", "cover.jpg", "cover_grid.jpg", "reel_qa.json"):
        if (final / name).exists():
            shutil.copy(final / name, out / name)
    (out / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")


def _fix_draft(out: Path, verdict: dict, fix_round: int) -> dict | None:
    """D-33 (the user, 2026-10-18: "editör red derse sen devreye giriyorsun, düzeltilecek bir yanı varsa
    düzelt"). D-45: our fixing agent (src/reel_agent.py) works on the rejected silent draft: it finds the
    cause, changes words, pictures or layout, renders on the draft voice and looks at the result until it is
    clean. Returns the fixed script, or None when the topic itself can't be fixed."""
    (out / "_verdict.json").write_text(json.dumps(verdict, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"   fixing the rejected draft with the agent (round {fix_round}/{REEL_FIX_ROUNDS})")
    try:
        proc = subprocess.run([sys.executable, "src/reel_agent.py", str(out)], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=REEL_TIMEOUT,
                              env={**os.environ, DRAFT_ENV: "1"})
    except subprocess.TimeoutExpired:
        log(f"   fix timed out after {REEL_TIMEOUT}s")
        return None
    for line in [l for l in proc.stdout.splitlines() if l.strip()][-12:]:  # the agent's refusals and words too
        log("   " + line)
    if proc.returncode != 0:
        if proc.returncode != 3:
            log("   fix failed: " + proc.stderr.strip()[-300:])
        return None
    script = json.loads((ROOT / "output" / "temp" / "script.json").read_text(encoding="utf-8"))
    _copy_draft(out, script)
    return script


def _new_reel_folder(tool_name: str) -> Path:
    """Today's folder for a new Reel. 10-25: the empty-slot guide Reel was named after the same product as the
    07:30 one (Google Workspace) and overwrote it, and the queue listed one folder in two slots; a second Reel
    of the same name gets "-2", "-3"."""
    base = REELS_DIR / f"{date.today().isoformat()}_{re.sub(r'[^a-z0-9]+', '-', tool_name.lower()).strip('-')}"
    out, n = base, 2
    while out.exists():
        out, n = base.with_name(f"{base.name}-{n}"), n + 1
    return out


def _reel_attempt(cmd: list[str] | None = None, short: bool = False) -> tuple[dict | None, bool]:
    """One main.py run + editor review. Returns (queue item or None, whether a Reel was rendered).
    A rejected tool is in the script history, so the next run moves on to another tool.
    The run uses the silent draft voice (D-30); only an approved Reel is voiced. Every outcome goes to the
    failure ledger (D-39)."""
    kind = "trial" if cmd and any("trial_reel" in c for c in cmd) \
        else "guide" if cmd and any("guide_reel" in c for c in cmd) else "tool"
    try:
        proc = subprocess.run(cmd or [sys.executable, "main.py", "--live-only"], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=REEL_TIMEOUT,
                              env={**{k: v for k, v in os.environ.items() if k != SHORT_ENV}, DRAFT_ENV: "1",
                                   **({SHORT_ENV: "1"} if short else {})})
    except subprocess.TimeoutExpired:
        log(f"   video pipeline timed out after {REEL_TIMEOUT}s")
        return None, False
    lines = proc.stdout.splitlines()
    # 11-27: "skipping <tool>: CaptureError" and the guide pool's reasons never reached the log, so why the best
    # tool (iwantmy.app, rank 32) was passed over twice and why 0 guide posts fit could not be read
    picked = [l for l in lines if "fetcher" in l or "Candidate" in l or "✖" in l or "▶" in l or "   rank " in l
              or "skipping" in l or "[pool]" in l or "[gate]" in l or "[made-watch]" in l]  # #60 watch
    for line in picked[:40] + lines[-8:]:
        log("   " + line)
    if proc.returncode != 0:
        log("   video pipeline failed")
        if any("[made-watch] start" in l for l in lines):  # #60 watch: the error itself, only recorded
            tail = " | ".join((proc.stderr or "").strip().splitlines()[-4:])[-500:]
            log(f"   [made-watch] the Reel with made pictures stopped: {tail}")
            made_watch.record("crash", kind=f"{kind}_reel", error=tail)
        failures.record("reel", kind, "-", " ".join(l for l in lines if "✖" in l or "[" in l)[-600:], rendered=False)
        return None, False
    temp = ROOT / "output" / "temp"
    script = json.loads((temp / "script.json").read_text(encoding="utf-8"))
    tool = json.loads((temp / "tool.json").read_text(encoding="utf-8"))
    out = _new_reel_folder(script["tool_name"])
    _copy_draft(out, script)
    log(f"   hook [{script.get('hook_pattern', '?')}]: \"{script['hook']}\""
        + (f" (judge: {script['hook_judge']['reason']})" if script.get("hook_judge") else ""))
    verdict = _review(out, script, tool)
    log(f"   editor: {verdict['verdict']} {verdict['problems'][:4]}")
    global _agent_sessions
    for fix_round in range(1, REEL_FIX_ROUNDS + 1):  # D-33: a rejected draft is fixed before another is tried
        if verdict["verdict"] == "publish" or not _time_for_a_reel():
            break
        if _agent_sessions >= AGENT_SESSIONS_PER_RUN:
            log(f"   no agent session left in this run ({AGENT_SESSIONS_PER_RUN}, D-47): the next candidate is tried")
            break
        _agent_sessions += 1
        fixed = _fix_draft(out, verdict, fix_round)
        if fixed is None:
            break
        script = fixed
        verdict = _review(out, script, tool)
        log(f"   editor (after fix {fix_round}): {verdict['verdict']} {verdict['problems'][:4]}")
    if tool.get("proof_kind") == "illustration":  # #60 watch: what the editor said about a Reel of made pictures
        made_watch.record("verdict", kind=f"{kind}_reel", topic=script["tool_name"], folder=out.name,
                          verdict=verdict["verdict"], problems=verdict["problems"][:3])
    if verdict["verdict"] == "publish" and os.getenv(DRY_ENV):
        _keep_for_voice(out)
        log("   approved in a test run: kept silent for voice.yml (George only for a Reel going out, D-46)")
        failures.ok("reel", kind, script["tool_name"], script.get("website_url", ""))
        return {"kind": "reel", "folder": _rel(out), "title": script["tool_name"], "needs_voice": True,
                **_variant(script), **{k: tool[k] for k in ("post_url", "post_title", "post_source") if tool.get(k)}}, True
    if verdict["verdict"] == "publish":
        # 11-03: three approved Reels were lost in one day when every ElevenLabs key was out of quota. Keep the
        # silent Reel's words and pictures first, so voice.yml can voice it later instead of losing it.
        _keep_for_voice(out)
    if verdict["verdict"] == "publish" and not _voice_approved_reel(out):
        log(f"   approved Reel kept silent in {_rel(out)}/_voice: voice.yml run_id={os.getenv('GITHUB_RUN_ID', '-')} "
            f"reel={out.name} voices it once a key has credits")
        # D-49: logged before its status is set (10-24 gerty: update_metrics raised KeyError on an unlogged
        # Reel, which ended every tool Reel of the day)
        log_reel(out.name, script, 0.0, kind=kind)
        update_metrics(out.name, status="approved draft, but the voiced Reel failed")
        failures.record("reel", kind, script["tool_name"], "no voice / voiced Reel failed", rendered=False)
        return None, False  # no voice left (or a broken render): another attempt would fail the same way
    duration = json.loads((out / "reel_qa.json").read_text(encoding="utf-8"))["pacing"]["duration_sec"] \
        if (out / "reel_qa.json").exists() else 0.0
    log_reel(out.name, script, duration, kind=kind)
    if verdict["verdict"] != "publish":
        update_metrics(out.name, status=f"rejected: {'; '.join(verdict['problems'][:3])}")
        log("   reel not queued")
        failures.record("reel", kind, script["tool_name"], "; ".join(verdict["problems"]),
                        script.get("website_url", ""), rendered="no verdict" not in " ".join(verdict["problems"]))
        if kind == "guide" and tool.get("post_url"):
            second_chance(tool["post_url"], tool.get("post_title", ""))
        return None, True
    failures.ok("reel", kind, script["tool_name"], script.get("website_url", ""))
    if tool.get("ranker_off"):  # D-87: made although the ranker said OFF; marked for the comparison
        log(f"   ranker OFF tool queued (D-87, measured): {script['tool_name']}")
    return {"kind": "reel", "folder": _rel(out), "title": script["tool_name"], **_variant(script),
            **({"ranker_off": True} if tool.get("ranker_off") else {}),
            **{k: tool[k] for k in ("post_url", "post_title", "post_source") if tool.get(k)}}, True  # D-91


def second_chance(url: str, title: str = "") -> bool:
    """11-27: '100 company posts, 0 fit' three mornings running. Every guide post the morning rendered was used up,
    approved or not, so the best topics ('4 things you didn't know you could do with Gemini Canvas', 11-23) were
    lost to a picture or a sentence the editor refused, and the pool ran dry. A rejected guide post goes back to
    the pool ONCE, from tomorrow (guide_reel.returned_today); a second rejection uses it up for good."""
    from guide_reel import SECOND_CHANCE

    try:
        given = json.loads(SECOND_CHANCE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        given = {}
    if url in given:
        log(f"   guide post already had its second chance ({given[url]}): used up")
        return False
    given[url] = datetime.now().strftime("%Y-%m-%d")
    SECOND_CHANCE.parent.mkdir(parents=True, exist_ok=True)
    SECOND_CHANCE.write_text(json.dumps(given, indent=1, ensure_ascii=False), encoding="utf-8")
    unmark(url, title)
    log(f"   guide post back in the pool from tomorrow (one second chance): {title or url}")
    return True


def _variant(script: dict) -> dict:
    """D-71: a KISA Reel is marked in the queue, so every report and metrics row can name it."""
    return {"variant": script["variant"]} if script.get("variant") else {}


STAGES = ("morning", "rest")  # D-29/D-31: the 07:30 guide Reel first, the rest after it is scheduled


def _marker() -> Path:
    return ROOT / "state" / "last_produce.json"


def stages_done(day: date | None = None) -> list[str]:
    """Stages already produced for the queue day (D-56: the marker's date is the day the posts are for;
    an old marker without "stages" means the whole day)."""
    try:
        m = json.loads(_marker().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if m.get("date") != (day or queue_day()).isoformat():
        return []
    return m.get("stages", list(STAGES))


def _mark_done(stage: str) -> None:
    _marker().parent.mkdir(parents=True, exist_ok=True)
    _marker().write_text(json.dumps({"date": queue_day().isoformat(),
                                  "stages": sorted(set(stages_done()) | {stage}, key=STAGES.index)}), encoding="utf-8")


def produce_guide_reel() -> dict | None:
    """The guide Reel (D-31); None if no company post fit the concept, or the editor said no."""
    if failures.paused("guide"):  # D-39
        log("reel: guide Reels are paused by the failure ledger (state/self_correct.json)")
        return None
    for attempt in range(1, GUIDE_ATTEMPTS + 1):  # a rejected post is marked used, so the next try takes another
        if _claude_limit():  # 11-19: no more tries after the limit answered
            break
        log(f"reel: 07:30 Rehber Reel (attempt {attempt}/{GUIDE_ATTEMPTS})")
        try:
            item, rendered = _reel_attempt([sys.executable, "src/guide_reel.py"])
        except Exception as exc:  # noqa: BLE001  the rest of the day still runs
            log(f"   Rehber Reel failed: {type(exc).__name__}: {str(exc)[:300]}")
            return None
        if item or not rendered:
            return {**item, "concept": "guide"} if item else None
    return None


def produce(only: str = "") -> bool:
    """only: "" (both stages), "next" (the first stage not done today: cron-job.org 06:17 and 08:00),
    "morning" / "rest" (one stage), or "reel" / "news" for test runs (part of "rest").
    Returns whether the rest of the day (the non-morning slots) was made in this run."""
    global _PRODUCING
    _PRODUCING = True  # D-56: this run's queue is the one for queue_day()
    log(f"=== produce {only} ===".replace("  ", " ") + (f" (posts for {queue_day().isoformat()})" if publish_lag() else ""))
    forced = bool(os.getenv("KAVAR_FORCE"))
    if only == "next":
        todo = [s for s in STAGES if s not in stages_done()]
        if not todo:
            log("today's production already ran (state/last_produce.json); skipping")
            return False
        only = todo[0]
        log(f"next stage: {only}")
    elif not only and not forced:  # scheduled backups: only the stages not done yet
        done = stages_done()
        if len(done) == len(STAGES):
            log("today's production already ran (state/last_produce.json); skipping")
            return False
        if "morning" in done:
            only = "rest"
    elif only in STAGES and not forced and only in stages_done():
        # D-40: produce.yml runs the stages as two steps (the morning Reel is uploaded on its own); a backup
        # run must not make a stage again that an earlier run already made
        log(f"the {only} stage already ran today; skipping")
        return False
    cfg = schedule()
    slots = cfg["slots"]
    for line in failures.react():  # D-39: the last 7 days' failures change today's run by fixed rules
        log("self-correct: " + line)
    if only in ("", "morning"):
        wants_guide = cfg.get("guide_reel") or any(_guide_reel_slot(s) for s in slots)
        morning = produce_guide_reel() if wants_guide else None
        save_queue(_build_queue(slots, [], [], morning))
        log(f"guide Reel: {morning['title'] if morning else '-'} [{'ready' if morning else 'none'}]")
        _mark_done("morning")  # tried: the rest of the day starts even without a morning Reel
        if only == "morning":
            return False
    _produce_rest(slots, only)
    return True


def _produce_rest(slots: list[dict], only: str) -> None:
    """11:45, 12:30, 18:00 and 20:30 (only: "" / "rest" = all, "reel" / "news" = part of it)."""
    try:
        from ig_publisher import refresh_token
        log(f"token refresh: {'ok' if refresh_token() else 'not needed / failed'}")
    except Exception as exc:
        log(f"token refresh skipped: {exc}")
    news = []
    if only != "reel":
        carousels = [s for s in slots if s["kind"] == "carousel"]
        guide_slots = sum(s.get("concept") == "guide" for s in carousels)
        for _ in range(guide_slots):  # D-72: the 18:00 guide carousel; if none is made, news fills its slot
            try:
                if guide := produce_guide_carousel():
                    news.append(guide)
            except Exception as exc:
                log(f"guide carousel failed: {type(exc).__name__}: {str(exc)[:300]}")
        try:
            # D-88 (user 2026-11-21 "Biri reel biri de carousel olursa sorun olmaz"): one company may have a Reel
            # and a carousel the same day, never two carousels: the news carousel skips the guide carousel's company
            taken = {n["company"] for n in news if n.get("company")}
            wanted = len(carousels) - len(news)
            news = (produce_news_items(wanted, taken) if taken else produce_news_items(wanted)) + news
        except Exception as exc:
            log(f"news production failed: {type(exc).__name__}: {str(exc)[:300]}")
    # the morning stage's guide Reel stays in its slot when the rest is made in the same run
    morning = next((q for q in load_queue() if q.get("concept") == "guide" and q["kind"] == "reel"
                    and q["status"] == "ready"), None)
    save_queue(_build_queue(slots, list(news), [], morning))  # approved carousels survive a Reel crash or timeout
    reels: list[dict] = []  # best first: the "Biz denedik" Reel, then tool Reels
    wanted = sum(s["kind"] == "reel" and s.get("concept") != "guide" for s in slots)
    if wanted and only != "news":
        if trial := produce_trial_reel(news):
            reels.append(trial)
        while len(reels) < wanted and schedule().get("tool_reels", True) and not failures.paused("tool"):
            # D-71: the Reel for the noon slot (reels fill the slots from the last one back) is the KISA one
            short = wanted >= 2 and len(reels) == wanted - 1 and schedule().get("short_reel", True)
            try:
                tool_reel = produce_reel(short=short)
            except Exception as exc:
                log(f"reel production failed: {type(exc).__name__}: {str(exc)[:300]}")
                break
            if tool_reel is None:
                break
            reels.append(tool_reel)
            save_queue(_build_queue(slots, list(news), reels, morning))
    if only != "news":
        morning = _fill_empty_reel_slots(slots, news, reels, morning)
        morning = _fill_from_kept(slots, reels, morning)
    queue = _build_queue(slots, list(news), reels, morning)
    save_queue(queue)
    recent_posts.record(queue, queue_day())  # D-75: the next runs know what this day carries (stories, brands)
    queued = {q.get("folder") for q in queue}
    _save_surplus([i for i in news + reels + ([morning] if morning else []) if i.get("folder") not in queued])
    for q in queue:
        log(f"queued {q['time']}: {q['kind']} {q.get('title', '-')} [{q['status']}]" + (" KISA" if q.get("variant") else ""))
    # the rest counts as done only when something is ready: a crashed or empty run leaves room for
    # the later runs (08:00 cron-job.org, produce.yml backups) to try again
    # 11-14: the 07:30 guide Reel alone made the rest look done, so no later run refilled 4 empty slots; only a
    # post of the rest's own slots counts
    morning_times = {s["time"] for s in slots if s.get("concept") == "guide" and s["kind"] == "reel"}
    if only in ("", "rest") and any(q["status"] == "ready" and q["time"] not in morning_times for q in queue):
        _mark_done("rest")


def _fill_empty_reel_slots(slots: list[dict], news: list[dict], reels: list[dict], morning: dict | None) -> dict | None:
    """D-42 (user 10-23: "reel boş deyip ... boş denilmesinden bıktım"): a Reel slot the trial and tool Reels
    left empty is not given up. The guide Reel (its own concept, the next unused company post each time) is
    made for it: first for an empty 07:30 guide slot (it goes out later that morning), then for the other
    Reel slots. `reels` grows in place; returns the guide slot's Reel."""
    cfg = schedule()
    has_guide_slot = any(_guide_reel_slot(s) for s in slots)
    if not (cfg.get("guide_reel") or has_guide_slot):
        return morning
    open_slots = sum(s["kind"] == "reel" and s.get("concept") != "guide" for s in slots) - len(reels) \
        - (1 if morning and not has_guide_slot else 0)
    tries = GUIDE_EXTRA
    if has_guide_slot and morning is None and tries and _time_for_a_reel():
        log("reel: the 07:30 guide slot is empty; making a guide Reel for it now")
        tries -= 1
        if extra := produce_guide_reel():
            morning = extra
            save_queue(_build_queue(slots, list(news), reels, morning))
    while open_slots > 0 and tries and _time_for_a_reel():
        log(f"reel: {open_slots} Reel slot(s) still empty; trying a guide Reel for it")
        tries -= 1
        extra = produce_guide_reel()
        if extra is None:
            continue
        if morning is None and not has_guide_slot:
            morning = extra  # D-38 day: the guide Reel is the last choice for a Reel slot
        else:
            reels.append(extra)
        open_slots -= 1
        save_queue(_build_queue(slots, list(news), reels, morning))
    return morning


def _open_reel_slots(slots: list[dict], reels: list[dict], morning: dict | None) -> tuple[bool, int]:
    """(the 07:30 guide slot is empty, how many other Reel slots are empty)."""
    has_guide_slot = any(_guide_reel_slot(s) for s in slots)
    others = sum(s["kind"] == "reel" and s.get("concept") != "guide" for s in slots) - len(reels) \
        - (1 if morning and not has_guide_slot else 0)
    return has_guide_slot and morning is None, max(0, others)


KEPT_VOICINGS = 4  # George runs at most this many times for kept Reels in one production run


def _fill_from_kept(slots: list[dict], reels: list[dict], morning: dict | None) -> dict | None:
    """User 11-27 ("Bunu öyle sözle falan değil gerçek kodla davranışla yap"): a Reel slot still empty takes an
    approved Reel that never went out (src/kept_reels.py), voiced once with George; a test run only says which.
    `reels` grows in place; returns the 07:30 guide slot's Reel."""
    import kept_reels

    guide_open, others = _open_reel_slots(slots, reels, morning)
    if not (guide_open or others):
        return morning
    found = kept_reels.candidates(kept_reels._assets())
    log(f"kept Reels: {len(found)} approved, never posted, made in the last {kept_reels.KEEP_DAYS} days"
        + (f" ({', '.join(c['name'] for c in found[:6])})" if found else ""))
    voicings = 0
    for c in found:
        if not (guide_open or others):
            break
        kit = kept_reels.download(c)
        if kit is None:
            continue
        guide = kept_reels.is_guide(kit)
        if not others and not guide:
            continue  # only the 07:30 guide slot is open, and this is a tool Reel (D-31: the slot's concept)
        slot = "07:30 guide" if guide and guide_open else "Reel"
        if os.getenv(DRY_ENV):
            log(f"   kept Reel for the {slot} slot: {c['name']} (test run: not voiced, D-46)")
        else:
            if not _time_for_a_reel() or voicings >= KEPT_VOICINGS:
                break
            voicings += 1
            if not kept_reels.voice(kit):
                # 11-28: Onset failed its checks and the step stopped with 4 candidates left; 11:45 stayed empty
                log(f"   kept Reel {c['name']}: George failed or the voiced Reel failed its checks; trying the next")
                kept_reels.mark_taken(c["name"], c["tool_slug"])  # never voiced again on a later day
                continue
            script = json.loads((kit / "_voice" / "script.json").read_text(encoding="utf-8"))
            out = kept_reels.into_today(kit, _new_reel_folder(script["tool_name"]))
            kept_reels.mark_taken(c["name"], c["tool_slug"])
            from script_writer import remember_tool
            remember_tool(script["tool_name"])
            item = {"kind": "reel", "folder": _rel(out), "title": script["tool_name"], "kept_from": c["name"],
                    **_variant(script), **({"concept": "guide"} if guide else {})}
            log(f"   kept Reel voiced with George for the {slot} slot: {c['name']} -> {_rel(out)}")
            if guide and guide_open:
                morning = item
            else:
                reels.append(item)
        if guide and guide_open:
            guide_open = False
        else:
            others -= 1
    return morning


def empty_day() -> bool:
    """Nothing in today's queue is ready (D-38: 10-22 made 0/5 and the run still showed success)."""
    return not any(q["status"] in ("ready", "published") for q in load_queue())


def _save_surplus(items: list[dict]) -> None:
    """D-37: approved posts that found no slot today are named for the reserve; `fetch` keeps their files."""
    if not items:
        return
    SURPLUS_DIR.mkdir(parents=True, exist_ok=True)
    (SURPLUS_DIR / f"{date.today().isoformat()}.json").write_text(
        json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    for i in items:
        log(f"reserve: {i['kind']} {i.get('title', '-')} (approved, no slot today)")


def _guide_reel_slot(slot: dict) -> bool:
    return slot["kind"] == "reel" and slot.get("concept") == "guide"


def _carousel_for(slot: dict, news: list[dict]) -> dict | None:
    """D-72: the guide carousel goes to the carousel slot with concept guide (18:00), news to the others; a slot
    whose own kind is missing takes the other kind rather than stay empty. Takes the item out of `news`."""
    want = slot.get("concept") == "guide"
    pick = next((n for n in news if (n.get("concept") == "guide") == want), None) or (news[0] if news else None)
    if pick is not None:
        news.remove(pick)
    return pick


def _build_queue(slots: list[dict], news: list[dict], reels: list[dict], morning: dict | None = None) -> list[dict]:
    """Carousels fill their slots in order. Reels (best first) fill the reel slots from the LAST one
    back: the best Reel ("Biz denedik") goes out in the evening, a second one at noon (user, 2026-10-16).
    A slot with concept "guide" (D-31) takes only the guide Reel, and the guide Reel only that slot. Without
    such a slot (D-38) the guide Reel is the last choice for the Reel slots, after "Biz denedik" and tool Reels."""
    reel_slots = [i for i, s in enumerate(slots) if s["kind"] == "reel" and s.get("concept") != "guide"]
    has_guide_slot = any(_guide_reel_slot(s) for s in slots)
    by_slot = dict(zip(reversed(reel_slots), reels + ([morning] if morning and not has_guide_slot else [])))
    by_slot.update({i: morning for i, s in enumerate(slots) if _guide_reel_slot(s) and morning})
    queue = []
    for i, s in enumerate(slots):
        item = _carousel_for(s, news) if s["kind"] == "carousel" else by_slot.get(i)
        if item:
            queue.append({**item, "time": s["time"], "status": "ready"})
        else:
            queue.append({"kind": s["kind"], "time": s["time"], "status": "empty"})
    return queue


# ---------------------------------------------------------------- publish

def _carousel_payload(folder: Path) -> tuple[list[Path], str, list[str], list[Path]]:
    script = json.loads((folder / "carousel.json").read_text(encoding="utf-8"))
    files = sorted((folder / "carousel").glob("[0-9][0-9].*"))
    caption = script["caption"].strip() + "\n\n" + " ".join(script["hashtags"])
    alts = [s.get("alt_text", "") for s in script["slides"]]
    # story frames that need a sticker added by hand (poll, link) are skipped
    story = [p for p, f in zip(sorted((folder / "story").glob("*.jpg")), script["story"])
             if f["role"] in ("hook", "fact")]
    return files, caption, alts, story


def _reel_caption(folder: Path) -> str:
    post = json.loads((folder / "post.json").read_text(encoding="utf-8"))
    tags = " ".join(post["hashtags"][:5])
    return f"{post['caption'].strip()}\n\n{tags}"


def publish(index: int) -> None:
    from ig_publisher import permalink, publish_carousel, publish_reel, publish_story

    log(f"=== publish {index} ===")
    queue = load_queue()
    if not 1 <= index <= len(queue):
        log("nothing queued for this slot")
        return
    item = queue[index - 1]
    if item["status"] != "ready":
        log(f"slot {index} is {item['status']}; nothing to publish")
        return
    folder = ROOT / item["folder"]  # relative (absolute paths from older queues still work)
    try:
        if item["kind"] == "carousel":
            files, caption, alts, story = _carousel_payload(folder)
            media = publish_carousel(files, caption, alts)
            item["permalink"] = permalink(media)
            log(f"published carousel: {item['permalink']}")
            for frame in story:
                time.sleep(20)
                publish_story(frame)
                log(f"   story {frame.name} published")
        else:
            cover = folder / "cover.jpg"
            media = publish_reel(folder / "final_video.mp4", _reel_caption(folder),
                                 cover=cover if cover.exists() else None)
            item["permalink"] = permalink(media)
            log(f"published reel: {item['permalink']}")
            try:
                update_metrics(folder.name, status="published", permalink=item["permalink"])
            except KeyError:
                pass
        item["status"] = "published"
        item["published_at"] = datetime.now().isoformat(timespec="minutes")
    except Exception as exc:
        item["status"] = "failed"
        item["error"] = str(exc)[:300]
        log(f"publish failed: {exc}\n{traceback.format_exc()[-800:]}")
    save_queue(queue)


# ---------------------------------------------------------------- tools

def _gh() -> str:
    exe = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    if not Path(exe).exists() and not shutil.which("gh"):
        raise SystemExit("GitHub CLI (gh) not found")
    return exe


def _merge_queue(old: list[dict], new: list[dict]) -> list[dict]:
    """Slot by slot: a later run's ready item wins; otherwise what was already there stays."""
    by_time = {q["time"]: q for q in old}
    return [q if q.get("status") == "ready" or q["time"] not in by_time else by_time[q["time"]] for q in new]


def _unpack_keeping_today(archive: Path, day: date | None = None) -> None:
    """Unpack a cloud archive without losing an earlier run of the same day (10-17: a Reel-only run
    replaced the morning's queue and log, so the carousels showed "empty" and their editor verdicts
    were gone). The queue for `day` (default today) is merged slot by slot; the logs of today and of the
    run's production day get the new run appended."""
    day = day or date.today()
    made = day - timedelta(days=publish_lag())
    logs = {p: (p.read_text(encoding="utf-8") if p.exists() else "")
            for p in {LOG_DIR / f"{d.isoformat()}.log" for d in (date.today(), made)}}
    old_queue = load_queue(day)
    subprocess.run(["tar", "-xzf", str(archive), "-C", str(ROOT)], check=True)
    if old_queue:
        save_queue(_merge_queue(old_queue, load_queue(day)), day)
    for log_path, old_log in logs.items():
        new_log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        if old_log and new_log and not new_log.startswith(old_log[:200]):
            log_path.write_text(old_log + new_log, encoding="utf-8")


def _import_surplus(made: date | None = None) -> None:
    """Copy a production day's surplus (output/reserve/<date>.json) into the reserve, files and all (D-37)."""
    made = made or date.today()
    path = SURPLUS_DIR / f"{made.isoformat()}.json"
    if not path.exists():
        return
    for item in json.loads(path.read_text(encoding="utf-8")):
        if entry := reserve.add(item, made.isoformat()):
            log(f"reserve: kept {entry['kind']} {entry['title']}")


def reserve_cli(args: list[str]) -> None:
    if args[:1] == ["keep"]:  # a ready item of today's queue that was not posted
        item = next((q for q in load_queue() if q["time"] == args[1] and q["status"] == "ready"), None)
        if not item:
            raise SystemExit(f"no ready item at {args[1]} today")
        entry = reserve.add(item, date.today().isoformat())
        print(f"kept: {entry['title']}" if entry else "already kept, or its files are gone")
    elif args[:1] == ["used"]:
        print(f"dropped: {reserve.used(int(args[1]))['title']}")
    items = reserve.load()
    if not items:
        print("The reserve is empty.")
    for i, r in enumerate(items, 1):
        print(f"{i}. {r['made']} {r['kind']:8} {r['concept']:6} {'current' if reserve.current(r) else 'OLD    '} "
              f"{r['title']} -> {r['folder']}")


def morning_start_warning(runs: list[dict], now: datetime | None = None) -> str:
    """D-67 (RISKS.md, open since 10-24): cron-job.org starts the day at 03:17 UTC with its own GitHub token
    (D-25). When that token expires nothing fails: GitHub's own crons start the day ~7 h late (11-05: 13:54 TRT)
    and the morning slots are lost. So the newest production morning must show a workflow_dispatch run started
    in the 03:00 UTC hour; if it doesn't, `fetch` says so."""
    now = now or datetime.now(timezone.utc)
    day = (now if now.hour >= 4 else now - timedelta(days=1)).strftime("%Y-%m-%d")
    if any(r.get("event") == "workflow_dispatch" and r["createdAt"].startswith(f"{day}T03:") for r in runs):
        return ""
    return (f"WARNING: no run was started by cron-job.org at 03:17 UTC on {day}. Its GitHub token may have "
            f"expired or the job is off: the day then starts hours late. Tell the user to check cron-job.org.")


def fetch() -> None:
    """Bring today's cloud production (GitHub Actions, .github/workflows/produce.yml) to this PC:
    pull the state commits, download the run's archive and unpack it into output/."""
    log("=== fetch (cloud production) ===")
    subprocess.run(["git", "pull", "--rebase", "--autostash", "-q"], cwd=ROOT, check=False)
    runs = json.loads(subprocess.run(
        [_gh(), "run", "list", "--workflow", "produce.yml", "--branch", "main", "--limit", "12",
         "--json", "databaseId,status,conclusion,createdAt,event"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    if warning := morning_start_warning(runs):
        log(warning)
    # D-56: today's posts were made by yesterday's run, so look back one more day per day of lag
    since = datetime.now(timezone.utc) - timedelta(hours=20 + 24 * publish_lag())  # createdAt is UTC
    today = [r for r in runs if datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) >= since]
    if not today:
        log("no cloud run today yet")
        return
    # the newest finished run that actually made the queue (2026-10-14: a late run that skipped
    # the day overwrote the good log); runs still going are reported, never waited on
    for r in today:
        if r["status"] != "completed":
            log(f"cloud run {r['databaseId']} is still {r['status']}")
    # D-56: today's queue, if the "yükle" of yesterday didn't bring it already, then the queue the newest
    # run made for tomorrow (always: a later run of the same day may have filled more slots)
    for day in sorted({date.today(), queue_day()}):
        if day != queue_day() and queue_path(day).exists():
            continue
        _fetch_queue(today, day)
    log("today's posts:")
    status()
    for line in made_watch.report(days=2):  # #60 watch (user 12-06: never skip it, remind the user)
        log(line)


def _fetch_queue(runs: list[dict], day: date) -> None:
    want = f"output/queue/{day.isoformat()}.json"
    tmp = ROOT / "output" / "_download"
    # a finished run's whole day first; else (D-40) the morning guide Reel, uploaded on its own while the
    # rest of the day is still being made
    tries = [(r, "kavar-output") for r in runs if r["status"] == "completed"] + [(r, "kavar-morning") for r in runs]
    for run, name in tries:
        archive, error = _download_archive(run["databaseId"], name, tmp)
        listing = subprocess.run(["tar", "-tzf", str(archive)], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout if archive else ""
        if want not in listing.split():
            log(f"cloud run {run['databaseId']} ({run['conclusion'] or run['status']}) has no {name} for "
                f"{day.isoformat()}; skipping it" + ("" if archive else f": {error[:200]}"))
            continue
        log(f"cloud run {run['databaseId']}: {run['conclusion'] or run['status']} ({name}): posts for {day.isoformat()}")
        _unpack_keeping_today(archive, day)
        _import_surplus(day - timedelta(days=publish_lag()))
        shutil.rmtree(tmp, ignore_errors=True)
        if name == "kavar-morning" and run["status"] != "completed":
            log("only the morning guide Reel so far; the rest is still being made: fetch again later")
        if day != date.today():
            log(f"kept for {day.isoformat()} (D-56):")
            for i, q in enumerate(load_queue(day), 1):
                log(f"   {i}. {q['time']} {q['kind']:8} {q['status']:9} {q.get('title', '-')}" + (" [KISA]" if q.get("variant") else ""))
        return
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"no cloud run with the queue for {day.isoformat()} yet")


# D-49: where .github/deliver.sh puts an archive whose artifact upload failed (storage quota, 10-24)
RELEASE_TAG = "out-{run_id}"
RELEASE_FILES = {"kavar-output": "kavar-*.tgz", "kavar-morning": "morning-*.tgz"}


def _download_archive(run_id: int, name: str, tmp: Path) -> tuple[Path | None, str]:
    """The .tgz of one artifact of a run. `gh run download` first; for a run still going (D-40: the
    morning artifact) the artifacts API, which lists an artifact as soon as its upload step is done."""
    import zipfile

    shutil.rmtree(tmp, ignore_errors=True)
    proc = subprocess.run([_gh(), "run", "download", str(run_id), "-n", name, "--dir", str(tmp)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    if archives := list(tmp.rglob("*.tgz")):
        return archives[0], ""
    ids = subprocess.run([_gh(), "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/artifacts", "--jq",
                          f'.artifacts[] | select(.name == "{name}" and (.expired | not)) | .id'], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8").stdout.split()
    if not ids:
        # D-49: an archive whose artifact upload failed is a release of the run (.github/deliver.sh)
        subprocess.run([_gh(), "release", "download", RELEASE_TAG.format(run_id=run_id), "-p",
                        RELEASE_FILES[name], "--dir", str(tmp)], cwd=ROOT, capture_output=True)
        if archives := list(tmp.rglob("*.tgz")):
            return archives[0], ""
        return None, proc.stderr.strip()
    data = subprocess.run([_gh(), "api", f"repos/{{owner}}/{{repo}}/actions/artifacts/{ids[0]}/zip"], cwd=ROOT,
                          capture_output=True).stdout
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            z.extractall(tmp)
    except zipfile.BadZipFile:
        return None, "the artifact download was not a zip"
    archives = list(tmp.rglob("*.tgz"))
    return (archives[0], "") if archives else (None, "no .tgz in the artifact")


def status() -> None:
    queue = load_queue()
    if not queue:
        print("Nothing queued today.")
    for i, q in enumerate(queue, 1):
        print(f"{i}. {q['time']} {q['kind']:8} {q['status']:9} {q.get('title', '-')} {q.get('permalink', '')}"
              + (" [KISA]" if q.get("variant") else ""))


def check() -> None:
    from ig_publisher import account, publishing_quota
    from media_host import public_files

    info = account()
    print(f"Instagram: @{info.get('username')} ({info.get('account_type')}), {info.get('media_count')} posts")
    print(f"Quota: {publishing_quota()}")
    sample = next((ROOT / "brand" / "export").glob("*.png"))
    with public_files([sample]) as (url,):
        print(f"Tunnel OK: {url}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "produce":
        rest_ran = produce(sys.argv[2] if len(sys.argv) > 2 else "")
        try:  # D-89: the fixing agent's repeated fixes become rules the writers read in the next run
            import learning
            for title in learning.distil(queue_day()):
                log(f"learned: {title}")
        except Exception as exc:
            log(f"learning skipped: {type(exc).__name__}: {str(exc)[:200]}")
        for row in claude_usage.summary(days=1):  # D-48: what this morning cost of the Claude limit, per step
            log(f"claude usage today: {row['stage']}: {row['calls']} calls, {row['minutes']} min, "
                f"{row['tokens']} tokens, ~${row['cost_usd']}")
        for line in made_watch.report(days=1):  # #60 watch: every made picture of this run, in the day's log
            log(line)
        if rest_ran and empty_day():  # D-38: an empty day shows red in GitHub, never "success"
            log("nothing is ready today: exit 1")
            sys.exit(1)
    elif cmd == "publish":
        publish(int(sys.argv[2]))
    elif cmd == "fetch":
        fetch()
    elif cmd == "check":
        check()
    elif cmd == "reserve":
        reserve_cli(sys.argv[2:])
    elif cmd == "failures":  # D-39: the last 7 days per kind (approved / failed / categories) and active rules
        print(json.dumps({"last_7_days": failures.summary(), "paused": [k for k in ("guide", "trial", "tool")
                          if failures.paused(k)], "blocked_hosts": sorted(failures.blocked_hosts())},
                         indent=1, ensure_ascii=False))
    elif cmd == "learned":  # D-89: what the system taught itself lately (report it at every "yükle")
        import learning
        print("\n".join(learning.recent(int(sys.argv[2]) if len(sys.argv) > 2 else 3)) or "nothing new learned")
    elif cmd == "made":  # #60 watch: every post whose pictures were made, step by step (report it at every "yükle")
        print("\n".join(made_watch.report(int(sys.argv[2]) if len(sys.argv) > 2 else 7)))
    elif cmd == "usage":  # D-48: Claude usage per step, last 7 days (state/claude_usage.jsonl)
        for row in claude_usage.summary():
            print(f"{row['stage']:28} {row['calls']:4} calls {row['minutes']:7} min {row['tokens']:10} tokens "
                  f"~${row['cost_usd']}")
    else:
        status()
