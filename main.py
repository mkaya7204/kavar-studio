"""Run the whole pipeline: fetch tool -> script -> voiceover -> site capture -> final video.

    python main.py              # latest SaaS/AI tool from Product Hunt
    python main.py --sample     # use the built-in sample tools (offline-friendly fetch)
    python main.py --script output/temp/script.json
                                # use a ready-made script (e.g. written in a Claude Code
                                # session); tool and URL come from the script, steps 1 and 3 skipped
    python main.py --renderer ffmpeg
                                # old FFmpeg slideshow instead of the HyperFrames composition

Candidates are tried in order; if a tool's website can't be captured, the next
one is used. Outputs:
    output/final/final_video.mp4   the video
    output/final/post.json         caption, hashtags and tool info for uploading
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from brand_picture import BRAND_ENV, brand_picture  # noqa: E402  D-77
from distribution import build_post  # noqa: E402
from fetcher import fetch_latest_tools, resolve_site  # noqa: E402

SITE_LOOKUPS = 4  # Plan 5 (#14): Claude site searches per Reel attempt, only for candidates actually tried
from hyperframes_builder import BuildError as HFBuildError  # noqa: E402
from hyperframes_builder import best_proof_crop, build_video_hyperframes  # noqa: E402
from media_capturer import CaptureError, capture_site  # noqa: E402
from product_images import collect as collect_product_images  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from script_writer import VideoScript, generate_script, used_tools  # noqa: E402
from experiences import find_experiences  # noqa: E402  D-73
from tts_engine import TTSError, reel_voice, voice_for  # noqa: E402
from video_builder import FINAL_PATH, build_video  # noqa: E402
from voice_final import save_capture  # noqa: E402

TEMP_DIR = ROOT / "output" / "temp"
CANDIDATES = 8  # tools fetched; non-AI ones are dropped (ai_tools_first), one without a clean proof is skipped
LANGUAGE = json.loads((ROOT / "config.json").read_text(encoding="utf-8")).get("language", "en")


class Step:
    """Prints a clear start / done / failed line around each pipeline step."""

    def __init__(self, number: int, title: str):
        self.number, self.title = number, title

    def __enter__(self):
        print(f"\n▶ [{self.number}/5] {self.title}...", flush=True)
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        elapsed = time.perf_counter() - self.t0
        if exc_type is None:
            print(f"✔ [{self.number}/5] {self.title} done ({elapsed:.1f}s)", flush=True)
        else:
            print(f"✖ [{self.number}/5] {self.title} failed after {elapsed:.1f}s: {exc}", flush=True)
        return False  # never swallow the exception


def ai_tools_first(tools: list[dict]) -> list[dict]:
    """The tool Reel's candidates ranked by content_ranker inside its concept; tools with no AI in them are
    dropped before any capture (10-18: MeetPaw and Tower, a meeting launcher and a git client, were rendered
    and rejected). The input order is kept if the ranker fails.
    D-42 (10-23): the ranker put 5 of 6 AI tools OFF (Claude Duet, Bits, Playad...) and only Notif was tried,
    so all three Reel slots stayed empty. An OFF tool whose own listing says AI is tried last, not dropped;
    the editor gate still decides. The reason is logged."""
    from content_ranker import rank

    listing = [{"title": f"{t['tool_name']}: {t.get('tag_line', '')}", "summary": t.get("description", ""),
                "source": t.get("source") or "Product Hunt", "tool": t} for t in tools]  # D-74: or Hacker News
    ranked = rank(listing, "tool_reel", kind_prefix="reel")
    fits, fallback = [], []
    for c in ranked:
        r = c.get("rank") or {}
        print(f"   rank {r.get('score', '-'):>2} {'' if r.get('fits', True) else 'OFF '}{c['title'][:70]}"
              f" ({str(r.get('reason', ''))[:100]})")
        if r.get("fits", True):
            fits.append(c["tool"])
        elif AI_WORDS.search(f"{c['title']} {c['summary']}"):
            # D-87 (user 2026-11-21 "Yapılsın, ölçelim"): an OFF tool may still fill the slot; it is marked so its
            # numbers can be compared with the ranker's picks (Hako 11-19, OFF, was the best Reel of that week)
            fallback.append({**c["tool"], "ranker_off": True})
    return fits + fallback


AI_WORDS = re.compile(r"\bAI\b|\bagents?\b|\bGPT|ChatGPT|Claude|Gemini|\bLLM|yapay zeka", re.I)


def gated_script(tool: dict) -> dict:
    """D-90 (user 11-23 "notlarla dikkat edilmesini beklemek büyük bir hata ... kodla"): the script passes the picture
    and claim gate (src/picture_gate.py) before George or a render is spent, or the tool is skipped (CaptureError).
    No AI in the tool's own words = skipped before writing (papermark 10-26, savorapp 10-28, mo 11-01)."""
    import picture_gate

    source = "\n".join(str(tool.get(k) or "") for k in ("tool_name", "tag_line", "description", "page_text"))
    source += "\n" + "\n".join(e.get("finding", "") for e in tool.get("experiences") or [])
    if tool.get("proof_kind") != "brand" and not picture_gate.AI_WORDS.search(source):
        raise CaptureError("no AI in the tool's own words (D-90): skipped before writing")
    pictures = [{"shows": tool["proof_shows"]}] if tool.get("proof_shows") else []
    feedback = ""
    for attempt in (1, 2):
        script = generate_script(tool, feedback=feedback) if feedback else generate_script(tool)
        script = picture_gate.drop_ai_tags(script, source)
        if script.get("source") == "mock" or tool.get("proof_kind") in ("brand", "illustration"):
            return script  # D-77 / D-94: a name / logo or a made picture proves no promise by design; the editor knows
        problems, _ = picture_gate.check(script, pictures, source)
        if not problems:
            return script
        print(f"   [gate] script {attempt} refused before voicing: {'; '.join(problems)[:600]}")
        feedback = "; ".join(problems)
    raise CaptureError("the script still promises what the picture / the source don't show (D-90)")


def produce_video(tool: dict, script: dict | None = None, renderer: str = "hyperframes") -> dict:
    """Steps 2-5 for one tool.

    The site is captured first: if it is unreachable or blank, CaptureError is raised
    before any script (a Claude call) or voiceover is spent on it. If `script` is given
    (already validated), step 3 is skipped.
    """
    with Step(2, f"Checking and capturing {tool['website_url']}"):
        capture = capture_site(tool["website_url"], scroll_seconds=None)  # builder animates its own scenes
        print(f"   \"{capture['title']}\", cookie banner clicked={capture['cookie_accept_clicked']}, "
              f"overlays hidden={capture['overlays_hidden']}, logo={'yes' if capture['logo_path'] else 'no'}")

        # D-36: the product's own screens (images further down the page, feature pages, GitHub README)
        capture["product_images"] = collect_product_images(capture.get("page_media"), TEMP_DIR / "product")
        print(f"   product screens: {len(capture['product_images'])}")
        # D-77 (the user 2026-11-14): the product's name + its company's logo is the LAST RESORT ("en son çare").
        # First the real product screens (D-36), and a rejected picture goes to the fixer agent (D-45); only the
        # day's last Reel attempt (BRAND_ENV, set by daily.py) may fall back to the product's own name / logo.
        last_resort = bool(os.getenv(BRAND_ENV))
        proof = None
        if capture["product_images"]:
            # The hook's proof image must come from this site, without prices / logos / badges (the editor rejects
            # those).
            proof = best_proof_crop(Path(capture.get("fullpage_path") or capture["screenshot_path"]),
                                    TEMP_DIR / "proof.png", f"{tool['tool_name']}: {tool.get('tag_line', '')}",
                                    extra=capture["product_images"])
        if proof is None and script is None:
            # D-94 (user 11-29: "kendilerinin bizzat görselleri yoksa ... görsel oluştursun"): until 11-28 a tool with
            # no clean product screen was skipped (ChickyTutor, snibl); now a picture is made for it in the user's
            # order (FLUX, Claude's drawing, our own model, a free-licence photo), "Temsili görsel" on it
            import made_pictures
            import made_watch

            made_pictures.ATTEMPTS.clear()
            made_watch.record("start", kind="tool_reel", topic=tool["tool_name"], url=tool.get("website_url", ""),
                              why=f"no clean product screen ({len(capture.get('product_images') or [])} product "
                                  "images, page crops refused)")
            made = made_pictures.make(f"{tool['tool_name']}: {tool.get('tag_line', '')}", TEMP_DIR / "made",
                                      context=tool.get("description", ""))
            if not made:
                made_watch.record("drawn", kind="tool_reel", topic=tool["tool_name"], wanted=1, made=0,
                                  routes="; ".join(made_pictures.ATTEMPTS),
                                  next="name / logo on the last attempt, else this tool is skipped")
            if made:
                proof = Path(made[0]["path"])
                tool = {**tool, "proof_kind": "illustration"}
                print(f"   D-94: no clean product screen, a picture made for it ({made[0]['route']}): {proof}")
        if proof is None and last_resort:
            proof = brand_picture(tool["website_url"], TEMP_DIR / "brand", capture.get("logo_path"),
                                  capture.get("screenshot_path"))
            if proof:
                tool = {**tool, "proof_kind": "brand"}
                print(f"   D-77 last resort: no usable product screen, the picture is its own name / logo: {proof}")
        if proof is None:
            raise CaptureError("no clean proof image on the site (prices, logos or badges everywhere)")
        capture["proof_path"] = str(proof)

    # Plan 1 (#10): the writer reads the page itself and knows what the viewer's picture shows
    tool = {**tool, "page_text": (capture.get("page_text") or "")[:4000]}
    if proof is not None and not tool.get("proof_kind"):
        from hyperframes_builder import LAST_PROOF_SHOWS as _shows
        tool["proof_shows"] = _shows
    if script is None:  # D-73: what real users / reviewers found when they tried it, before the script
        tool = {**tool, "experiences": find_experiences(tool)}
        print(f"   experiences of people who tried it: {len(tool['experiences'])}"
              + "".join(f"\n     - [{e['tone']}] {e['source']}: {e['finding']}" for e in tool["experiences"]))
    # the tool data, so the editor review (daily.py) can check the script's facts against it
    (TEMP_DIR / "tool.json").write_text(json.dumps(tool, indent=2, ensure_ascii=False, default=str),
                                        encoding="utf-8")
    if script is None:
        with Step(3, f"Writing script for {tool['tool_name']}"):
            script = gated_script(tool)
            (TEMP_DIR / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"   source={script['source']}, hook: \"{script['hook']}\"")
            print(f"   voiceover: {script['voiceover_words']} words, {len(script['shots'])} shots")
            print(f"   opens: \"{script['voiceover'].split('. ')[0]}.\"")
    if tool.get("proof_kind") == "illustration":  # #60: each sentence under a picture gets the picture of what it says
        import made_pictures

        pics = made_pictures.for_lines(made_pictures.reel_lines(script), TEMP_DIR / "lines", tool["tool_name"],
                                       tool.get("description", "")) or [capture["proof_path"]]
        print(f"   a picture for each sentence: {len(pics)}")
        # the shots are made pictures too, never the site's refused capture; screenshot / fullpage point at them so
        # the voiced render (daily._keep_for_voice copies only these paths) and the fixer show the same pictures
        capture = {**capture, **made_pictures.place_reel(pics, TEMP_DIR / "lines" / "proof.png")}
        import made_watch

        made_watch.record("drawn", kind="tool_reel", topic=tool["tool_name"],
                          wanted=len(made_pictures.reel_lines(script)), made=len(set(pics)),
                          routes="; ".join(made_pictures.ATTEMPTS))

    with Step(4, "Generating voiceover (ElevenLabs / Azure / edge-tts)"):
        voice = reel_voice(script["voiceover"], voice=voice_for(LANGUAGE))
        print(f"   {voice['duration_sec']}s at rate {voice['rate']} ({voice['voice']}) -> {voice['audio_path']}")
    save_capture(capture)  # src/voice_final.py re-renders the approved Reel with the real voice

    if renderer == "hyperframes":
        with Step(5, "Rendering final video (HyperFrames)"):
            video = build_video_hyperframes(script, capture, voice["audio_path"], FINAL_PATH)
    else:
        with Step(5, "Rendering final video (FFmpeg)"):
            video = build_video(script["hook"], script["tool_name"], script["website_url"],
                                logo_path=capture["logo_path"])
    print(f"   {video['duration_sec']}s, {video['size_mb']} MB, {video['scenes']}, "
          f"rendered in {video['render_seconds']}s")

    post = build_post(script, video)  # affiliate link + per-platform captions (affiliates.json)
    (FINAL_PATH.parent / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False), encoding="utf-8")
    return post


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a 30s vertical SaaS tool video.")
    parser.add_argument("--sample", action="store_true", help="use built-in sample tools instead of Product Hunt")
    parser.add_argument("--script", type=Path, help="ready-made script JSON; skips fetching and script writing")
    parser.add_argument("--renderer", choices=["hyperframes", "ffmpeg"], default="hyperframes",
                        help="hyperframes: 30s HTML composition (default); ffmpeg: old slideshow")
    parser.add_argument("--live-only", action="store_true",
                        help="fail instead of falling back to the built-in sample tools (daily.py uses this)")
    args = parser.parse_args()

    t0 = time.perf_counter()
    print("=" * 60 + "\n saas-video-automation pipeline\n" + "=" * 60)

    if args.script:
        try:
            script = VideoScript.model_validate_json(args.script.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            print(f"✖ Invalid script file {args.script}: {exc}")
            return 1
        script = script.model_dump(mode="json")
        print(f"\nUsing script {args.script} (source={script['source']}): steps 1 and 3 skipped")
        print(f"   {script['tool_name']} — {script['website_url']}")
        print(f"   hook: \"{script['hook']}\", voiceover: {script['voiceover_words']} words "
              f"≈ {script['est_duration_sec']}s")
        tool = {"tool_name": script["tool_name"], "website_url": script["website_url"]}
        try:
            post = produce_video(tool, script, args.renderer)
        except (CaptureError, TTSError, HFBuildError) as exc:
            print(f"\n✖ Pipeline failed: {exc}")
            return 1
        return _report(post, t0)

    with Step(1, "Fetching latest SaaS/AI tools"):
        used = set(used_tools())  # every tool already turned into a Reel (state/used_tools.json)
        tools = fetch_latest_tools(limit=CANDIDATES, use_sample=args.sample, exclude=used)
        # Plan 5 (#14): a Product Hunt URL means the site is not looked up yet; it is, only for a candidate that is
        # actually tried (resolve_site below), after the ranker has put the list in order
        candidates = list(tools)
        for t in tools:
            later = "producthunt.com" in t["website_url"]
            print(f"   {'… ' if later else '  '}{t['tool_name']} — {t['website_url']}"
                  + ("  (site looked up only if tried)" if later else ""))
        if args.live_only:  # daily production: never post the built-in sample tools (Notion etc.)
            sample = {t["tool_name"] for t in fetch_latest_tools(limit=99, use_sample=True)}
            candidates = [t for t in candidates if t["tool_name"] not in sample]
            if not candidates:
                print("✖ No live tool from the feed (sample tools are not used in --live-only mode).")
                return 1
        if args.live_only and len(candidates) > 1:
            candidates = ai_tools_first(candidates)
            if not candidates:
                print("✖ No candidate is an AI tool.")
                return 1
        if not candidates:
            print("   no candidate has its own website; falling back to sample tools")
            candidates = fetch_latest_tools(limit=CANDIDATES, use_sample=True)

    lookups = 0
    for i, tool in enumerate(candidates, 1):
        print(f"\n--- Candidate {i}/{len(candidates)}: {tool['tool_name']} ---")
        if "producthunt.com" in tool["website_url"]:  # Plan 5 (#14): the site only now, and at most SITE_LOOKUPS
            if lookups >= SITE_LOOKUPS:
                print("   skipping: site look-ups for this run used up")
                continue
            lookups += 1
            resolved = resolve_site(tool)
            if resolved is None:
                print(f"   skipping {tool['tool_name']}: its own site was not found")
                continue
            tool = resolved
            print(f"   site: {tool['website_url']}")
        try:
            post = produce_video(tool, renderer=args.renderer)
            break
        except (CaptureError, TTSError) as exc:
            print(f"   skipping {tool['tool_name']}: {type(exc).__name__}: {str(exc)[:200]}")
    else:
        print("\n✖ Pipeline failed: no candidate could be turned into a video.")
        return 1
    return _report(post, t0)


def _report(post: dict, t0: float) -> int:
    print("\n" + "=" * 60)
    print(f"✅ Done in {time.perf_counter() - t0:.0f}s — {post['tool_name']}")
    print(f"   Video : {post['video_path']}")
    print(f"   Post  : {FINAL_PATH.parent / 'post.json'}")
    print(f"   Link  : {post['affiliate_link']}"
          + ("  (affiliate)" if post["is_affiliate"] else "  (no affiliate entry — add one in affiliates.json)"))
    print(f"   Script: {post['script_source']}" + ("  (mock — set ANTHROPIC_API_KEY in .env for Claude)"
                                                    if post["script_source"] == "mock" else ""))
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
