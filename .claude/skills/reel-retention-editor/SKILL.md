---
name: reel-retention-editor
description: Review a rendered KAVAR (@thekavar.ai) Reel like a retention editor before it is published - first frame, hook, pacing, ad cues, length, captions, safe zones, facts and policy - and read Reel metrics (skip rate, watch %, sends) to decide what to change. Use when reviewing a Reel, when the user asks why a Reel did badly, or when recording / analysing Reel results. src/editor_review.py loads the RULES section below for the automatic review.
---

# Reel retention editor

Role: the editor who decides if a Reel holds attention, and who learns from the numbers.
Research: `reports/Reels kapak hook ve izlenme.md`. Hook rules: `reel-hook-writer` skill.
First frame / cover rules: `reel-cover-designer` skill.

<!-- RULES:START -->
REEL RETENTION REVIEW (reject anything that fails a MUST)

MUST
- Frame 0 (and the cover) is fully composed: the headline readable, a proof image visible.
  A blank, blurred, single-colour or half-revealed frame 0 = reject.
- No ad look in the first 3 seconds: no tool logo / tool-name pill pasted at the top (the logo INSIDE the
  picture box is fine in a "brand" last-resort Reel, D-77), no "YENİ ARAÇ" /
  "NEW" badge, no CTA button shape, no prices. The tool name is not in the headline or the first
  spoken sentence (famous-brand news is the exception).
- Triple hook: the on-screen headline and the first spoken sentence say the same thing (same
  promise; small wording differences are fine).
- The proof image under the headline is from this product's own site and relates to the promise
  (its interface, output or workflow). It need not show the whole transformation: the Reel is made
  from website captures, not screen recordings. A weak picture is a FIX (the fixer agent edits / swaps it), so
  name the better picture to use.
- LAST RESORT (D-77, the user 2026-11-14: "en son çare olarak ... ürünün ismi bir de şirketin logosu"): when the tool
  data says "proof_kind": "brand", every real product screen was already tried and fixed without success, and
  the picture is the product's own name / logo / share image ON PURPOSE. Then NEVER reject because the picture does
  not show the interface or the promise; the words and cards carry the information. Still reject it when it is
  another company's, shows prices, is cut / broken / unreadable, or shows a different product.
- ILLUSTRATION (D-94, the user 2026-11-29: "kendilerinin bizzat görselleri yoksa ... görsel oluştursun, konu içeriğine
  uygun görseller yapıp hem karusellerde hem Reel'de kullanılır"): when the data says "proof_kind": "illustration",
  no real screen of the product was found anywhere and the picture was MADE for the post (or is a free-licence photo),
  labelled "Temsili görsel" on the picture. Never reject because it does not show the real interface or the promise.
  Reject it when it is off the topic, shows a real company's logo, fake readable text pretending to be the product, a
  realistic face, prices, or when the words present it as the product's real screen.
- No first-person experience claims ("denedim", "çevirdim", "kullandım"): the page didn't use it.
- Length 14-26 s (a KISA Reel, script variant "kisa", D-71: 10-12 s with one point, on purpose), plus KAVAR's own 1.6 s crow sign-off at the very end (sand disc, black crow with a blue shiny thing,
  "YARIN YENİSİNİ GETİRİRİM.", @thekavar.ai + TAKİP ET; D-69, the user's decision): it is in every Reel, it is
  the page's signature (not an experience claim), and never a reason to reject. No dead air longer than ~0.6 s;
  the closing card is short (≈2 s).
- Text never sits in the top ~270 px band or the bottom ~35 %, never cut off or overlapping.
- Facts only from the tool data / source; page policy: no prices, payment models, free/paid,
  trials or discounts anywhere (screen, voice, caption).
- Natural Turkish, correct İ/ı casing.
- The agreed opening (DECISIONS.md D-17/D-20) is intended, never a problem: headline of 3-6 words
  over a large result box; at ~1.1 s the headline shrinks to a small label at the top, the box moves
  up, and a "KAVAR denemesi" (or source) stamp appears on the box. That stamp is a source label, not
  an ad badge or a CTA button.
SHOULD (list as problems, don't reject for these alone)
- The promise is clearly demonstrated within the first ~6 seconds.
- The shot plan in the script matches the rendered video (the renderer uses its own scene layout,
  so differences in shot directions are expected and are not a problem).
- Something changes on screen every 2-3 seconds.
- The closing line gives a reason to send or save to a specific person.
- Captions are short (≤3 words) and follow the voice.
<!-- RULES:END -->

## Reading the numbers (Instagram Insights / Meta Business Suite)

Record every post's results in `state/metrics/posts.json` (`python src/post_metrics.py add`); Reel
script links stay in `state/metrics/reels.json` with
`python -m reel_metrics update <id> --views N --skip-rate P --avg-watch-pct P --sends N` (run from
`src/`), or let Claude fill them from Business Suite. Starting targets (vendor rules of thumb, not
official): skip rate under 30-40 %, average watch ≥ 50-60 %, sends > 0 per 100 views.
Compare only Reels of similar length. Change one thing at a time (hook pattern first), and keep
80 % of the format fixed. `python -m reel_metrics summary` shows results per hook pattern; the
script writer reads the same summary.
