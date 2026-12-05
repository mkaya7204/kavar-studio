# KAVAR decision log (karar defteri)

One entry per decision: **when**, **who said what** (the user's own words where we have them),
**what was built**, and **where it lives / what guards it**. Newest at the bottom.

When you change how something works, add an entry here in the same commit. If a decision is
replaced, don't delete the old entry: add a new one that says "replaces D-xx". CLAUDE.md §1 lists
the decisions that are currently locked; this file explains why they exist and how they got there.

---

## D-01 · 2026-10-11 · No prices, ever
- **User:** pricing "doesn't concern us". The page informs, it doesn't sell. Paid brand collaborations are the only exception, announced by the user per post.
- **Built:** `PRICE_PATTERN` / `price_mentions` / `NO_PRICE_RULE` (src/script_writer.py) used by every writer, the editor, the proof-crop prompt and the "Biz denedik" judge. Extended 2026-10-16 to Kr, kuruş, TRY/GBP, "bin TL", freemium, hashtags, and the hook the judge picks.
- **Guarded by:** tests/test_policy.py. CLAUDE.md §1.1.

## D-02 · 2026-10-13 · Cloud production, editor gate
- **Decision:** production runs in GitHub Actions (produce.yml), not on the PC. Only content the editor (src/editor_review.py) marks "publish" is queued. Carousels get 2 fix rounds, Reels 3 attempts.
- **Guarded by:** tests/test_decisions.py (`FIX_ROUNDS`, `REEL_ATTEMPTS`, editor rejects when it can't review). CLAUDE.md §1.2.

## D-03 · 2026-10-14 (permanent 2026-10-16) · Rejected content is fixed by hand, then taught
- **User:** doesn't fully trust the editor's verdicts yet; real cases first, then teach the editor. 2026-10-16: make it permanent.
- **Built:** during "yükle" Claude reviews each rejection, fixes it in the cloud (rerender.yml, trial-rerender.yml, news-test.yml), shows it to the user, then writes a lesson in rules/editor_lessons.md, which the editor and writers load (`skill_rules.editor_lessons()`).
- **Guarded by:** CLAUDE.md §1.3. Lessons are never deleted without the user's approval.

## D-04 · 2026-10-15 · Cloud-first on a 4 GB PC
- **User:** "the PC ran out of memory" is not an acceptable answer; agreed things must not be re-decided alone.
- **Built:** `.claude/hooks/block_heavy.py` blocks ffmpeg, renders, main.py, carousel.py, trial_reel.py, `daily.py produce`, sleep and polling loops locally.
- **Guarded by:** the hook itself. CLAUDE.md §0.

## D-05 · 2026-10-15 · Free model access only
- **User:** "Sadece ücretsiz yollar". No paid AI APIs for model tests.
- **Built:** model_trial uses OpenRouter `:free` models and official Hugging Face Spaces only. The OpenRouter key was created 2026-10-16 with a 1 dollar limit and no credits.

## D-06 · 2026-10-15/16 · "Biz denedik": we run new models ourselves
- **User:** "kalıcı ... ilerde tekrar kavga etmeyelim".
- **Built:** `testable_first()` ranks runnable releases first; `run_trial()` runs the model (LLM via OpenRouter, image via official Spaces); `_judge` drops outputs with prices, logos, real people or unsafe content; news_writer leads with the test; src/trial_reel.py makes the 20:30 Reel from it.
- **Fixes the same day:** answers cut by our token limit are never shown (they blamed the model for our cap); answer cards are shown whole and stay inside what the hook zoom leaves visible (`PROOF_SAFE`).
- **Guarded by:** tests/test_biz_denedik.py. CLAUDE.md §1.4.

## D-07 · 2026-10-16 · Reel voice = ElevenLabs "George"
- **User:** "ses iyi, onu kullan". Don't propose another voice.
- **Built:** `ELEVENLABS_VOICE = "JBFqnCBsd6RMkjVDRZzb"`. Since the audit (D-14), ElevenLabs is the only provider: no fallback voice, no env override. If ElevenLabs fails, no Reel is made.
- **Guarded by:** tests/test_decisions.py (`test_voice_is_george`, `test_only_george_ever_speaks`). CLAUDE.md §1.6.

## D-08 · 2026-10-16 · Reel outro keeps @thekavar.ai + "TAKİP ET"
- **Why:** it was removed once without asking (2026-10-14) and brought back (11dcfdc).
- **Guarded by:** tests/test_decisions.py (`test_reel_outro_keeps_handle_and_follow_pill`). CLAUDE.md §1.8.

## D-09 · 2026-10-16 · Two Reels a day
- **User:** "Reel 11.45 de olsun carusel 12.30 bunu artık standart hale getirelim her gün olucak". Reason: "günde tek reels yeterince takipçi getirmiyor".
- **Built:** schedule.json has 11:45 Reel, 12:30 carousel, 18:00 carousel, 20:30 Reel. `_build_queue` puts the best Reel ("Biz denedik") at 20:30 and a tool Reel at 11:45. A job time budget stops new renders when time runs out.
- **Guarded by:** tests/test_decisions.py (`test_schedule_slots`), tests/test_daily.py. CLAUDE.md §1.7.
- **Open:** the ElevenLabs free quota (10,000 credits/month) can't carry two Reels a day; the user will decide later (D-15).

## D-10 · 2026-10-16 · Hooks: the model is the clear subject
- **User:** "çocuğa açıklattık" read as if something was done to a child.
- **Built:** the Nemotron Reel was fixed by hand to "Yapay zekâ atasözünü iki cümlede açıkladı" (rerender/2026-10-16_nemotron-3-5.json).
- **Made permanent (2026-10-16):** rule 12 in the reel-hook-writer RULES (loaded by the script writer and the hook judge) and a lesson in rules/editor_lessons.md.

## D-11 · 2026-10-16 · Browser uploads stay under 10 MB
- **Why:** the Chrome extension uploads at most 10 MB; the GLM Reel was 16 MB.
- **Built:** produce.yml writes `upload.mp4` (two-pass, about 9 MB) next to every Reel; shrink.yml does the same for hand-fixed Reels. "Yükle" uploads `upload.mp4` and cover.jpg.

## D-12 · 2026-10-16 · No press-site photos
- **User:** "Hayır, kendi görselimiz". Reason from the report: Instagram's 2026 originality rule and copyright (press photos are often Getty).
- **Built:** The Verge and TechCrunch were removed from news_sources.json. Qwen, Google Research and Microsoft Research were added. News now comes only from the companies' own blogs, whose images are their own press assets, or from our own test outputs.
- **Guarded by:** tests/test_policy.py (`test_no_press_sites_as_news_sources`). CLAUDE.md §1.9.

## D-13 · 2026-10-16 · The 940 followed accounts
- **User:** "Takibi yavaş yavaş azalt".
- **How:** the user unfollows by hand, slowly, below Instagram's limits. Claude never unfollows on the account's behalf.

## D-14 · 2026-10-16 · Status report and audit
- **What:** research on Instagram growth and on agent architecture, a full code audit, and live Business Suite numbers. Report: https://claude.ai/artifact/45e9rTLCApk6NfLAMzqREF. The user: "çok yerinde tespitler".
- **Agents:** no "manager + supervisor per agent" system. The pipeline already follows the recommended workflow + evaluator pattern. Use parallel candidates + a picker where it helps, and separate researchers for research like this report.
- **Built the same day:**
  - George only (D-07); voice capped at 23.5 s before any credits are spent.
  - The judged hook is price-checked.
  - Caption checks: no broken hashtags ("#İ#nvida" went live), no hashtag-only captions.
  - Claude Code CLI pinned to 2.1.301.
  - The test that wrote into the real day log now uses a sandbox.
  - Feedback loop: state/metrics/posts.json (src/post_metrics.py), seeded with 18 posts, filled at every "yükle". Trial Reels are logged as their own kind.
- **Guarded by:** tests/test_policy.py, tests/test_decisions.py, tests/test_metrics.py.

## D-15 · 2026-10-16 · Deferred by the user ("sonra ele alalım")
- The ElevenLabs quota: 17 of 10,000 credits left, so no Reel until it resets or the plan changes.
- The Instagram API setup.
- Labelling 40-60 past items to calibrate the editor.
- Collab outreach.
- **Rule:** don't push these. Mention the voice quota only when it blocks a Reel.

## D-16 · 2026-10-16 · Every change is logged here
- **User:** "Yaptıklarını kayıt altına alıyor musun ... şöyle karar aldık şunu uyguluyoruz".
- **Rule:** every decision, and every change to how the page works, gets an entry here in the same commit. CLAUDE.md points to this file.

## D-17 · 2026-10-16 · Openings and covers follow research, not trial and error
- **User:** "derinlemesine ... araştırmalara bakıp stratejimizi ona göre yapalım böyle deneme yanılma ile zaman kaybetmeyelim".
- **Research:** 30+ sources (Meta/Nielsen, TikTok Marketing Science, Google ABCD, YouTube, vidIQ/1of10, eye-tracking and curiosity studies). Strategy page: https://claude.ai/artifact/PjdHvauHUEz7Y1nS8HiRyz
- **Proposed spec (waiting for the user's approval):**
  - Frame 0 shows the result (our test output) on 60-70% of the screen.
  - The headline is 2 lines and 3-6 words.
  - The voice starts on frame 0, the first related change comes at 1.0-1.3 s, and the curiosity is answered at 2.5-3 s.
  - No logo or name chip in the opening.
  - Everything sits inside the 3:4 band.
  - Covers have 1-5 words; carousel slide 1 has at most 6 words plus a swipe cue.
- **Testing:** Trial Reels change only the first 3 s. Skip rate is the main metric. Each test is repeated 3-4 times because reach is small. It waits for the voice quota (D-15).
- **Status:** branch hook-motion has only the "first change at ~1.1 s" part; not merged.

## D-18 · 2026-10-16 · D-17 approved and built (branch hook-motion)
- **User:** "Tamam bunlara sadık kalınarak yap".
- **Built:**
  - Reel: headline 3-6 words / at most 32 characters on 2 lines (script_writer check, reel-hook-writer and reel-cover-designer skills).
  - Reel frame 0: the result box is 920x660 (`PROOF_SIZE`), the biggest thing in the frame. At ~1.1 s the headline becomes a small label, the result steps forward, and the source stamp appears on it.
  - Carousel cover: 3-6 words (`HEADLINE_WORDS = 6`), bigger type, "KAYDIR →" pill.
- **One deviation, told to the user:** the research asked for the result on 60-70% of the frame AND for safe zones. Instagram's caption overlay covers the bottom ~35% (also an editor rule), so the result box ends above it: about 1.4x the old box instead of 60-70%.
- **Before production:** silent design previews (trial-rerender `silent=yes`, news-test) are shown to the user. Merge only after the user's yes.

## D-20 · 2026-10-16 · Version A chosen for Reel openings
- **User:** "A daha iyi". About B: "B kötü duruyor".
- **Why B looked bad:** B followed the report. Its one difference was a 3-line headline instead of 2, because Turkish words don't fit 2 lines at 130 px. A tall result box around a wide answer card leaves empty space above and below the card. So the report's spec suits our content poorly; the implementation wasn't the problem.
- **Merged to main:** A (branch hook-motion), with the carousel cover (3-6 words, "KAYDIR →") and the silent-preview mode. B stays on branch hook-research and is not used.
- **Note:** A's headline also ran to 3 lines in the preview ("YAPAY ZEKÂ / ATASÖZÜNÜ / AÇIKLADI", 100 px). The user saw it like that and chose A.
- **Next:** test openings with Trial Reels once the voice quota allows Reels again (D-15, D-17).

## D-21 · 2026-10-16 · The editor knows the new design
- **User:** "Bunları editörde biliyor mu sonra çakışma olmasın".
- **Found:** two places where the editor could read the new design as a rule break. The Reel rule "no badge or button in the first 3 s" would hit the "KAVAR denemesi" stamp at ~1.3 s. The carousel cover's "KAYDIR →" pill could look like a CTA button.
- **Built:** the Reel editor rules (reel-retention-editor RULES) and the carousel editor SYSTEM now describe the agreed opening and cover as intended. A test keeps them there (`test_editor_knows_the_agreed_opening_and_cover`). The stale metrics path in the editor skill was also fixed.

## D-22 · 2026-10-16 · What is still open from the report (status check)
- **User:** "unuttuğumuz yapmadığımız herhangi bir şey kaldı mı".
- **Done today:**
  - measurement (D-14)
  - George-only voice, voice cap, hook price check, caption checks, CLI pin
  - press photos out (D-12)
  - new opening A and carousel cover (D-20); the editor knows both (D-21)
  - two Reels a day (D-09)
  - decision log (D-16)
  - the hook-subject rule and lesson (D-10)
- **Open, Claude can do them, in this order:**
  1. The editor's fixes reach the caption and story too. After a fix, the number check runs again, and a fresh review (not the same call) approves it.
  2. News ranking:
     - interest for Turkish readers
     - at most 1 story per company per day (3 of 4 carousels were NVIDIA)
     - no repeat of the same story from another site the next day
  3. Rotate the "Biz denedik" tests (a test bank; record which model got which test).
  4. Tool Reels: AI tools only, and a longer used-tool history (10 is too short).
  5. A later cron makes a missing Reel when the day is "done" with an empty Reel slot.
  6. Failing invariant tests stop or alert production (today they only log: `continue-on-error`).
  7. Phone notification when production ends or fails.
  8. One rules source with rule IDs. Clean up dead code (the old video path, Windows tasks, affiliate captions, unused libraries) and stale docs (RISKS.md D/A1, the daily.py docstring).
  9. A closing "send it to someone" line in carousels too. Reels already have one.
  10. Check that the official HF Space owner is on an explicit allow-list, not any word found in the article.
- **Waiting for the user (D-15):**
  - the ElevenLabs quota (no Reels until then)
  - the Instagram API setup
  - labelling 40-60 items for the editor
  - collab outreach
  - whether the 11:45 Reel goes out as a Trial Reel
  - unfollowing slowly (D-13, by hand)

## D-23 · 2026-10-16 · Voice quota, API, 11:45 Reel, unfollowing
- **ElevenLabs quota (user):** "başka hesabım da var onu da bağlarız, hangisi biterse diğerine geçersin ... sonra böyle yapıcaz". **Plan:** a second key (secret `ELEVENLABS_API_KEY_2`) with the same George voice, a premade voice available in every account. When one account's quota runs out, the next key is used. This is still George, so D-07 holds. Built when the user adds the key.
- **Instagram API (user):** "şimdi alamıyorum, en kısa sürede halledicem". It is the user's step; Claude doesn't push it.
- **11:45 Reel (user):** "bozmadan olduğu gibi olsun, zamanla karar veririz". It goes out as a normal Reel, not as a Trial Reel, until the user decides.
- **Unfollowing (user):** "takipten yavaş yavaş çıkıyorum". In progress, by hand (D-13).

## D-24 · 2026-10-16 · Editor calibration page
- **User:** "hazırla, bir not düşecek bir yer yap ... değerlendirmeye baktığında incelersin gerekçemi".
- **Built:** https://claude.ai/artifact/CWRtL7nPCKCBXi2nwaU2xY. It shows 42 posts from 10-12 to 10-16 (production and dry runs: 17 carousels, 25 Reels), each with the editor's verdict and reasons. The user marks "Olur / Olmaz" and can write a free note per post, plus a general note.
- **Where the answers live:** the artifact's database. Each post is a doc in collection `labels` ({item, ok, note, updatedAt}); the general note is `notes/general`. Claude reads them with ArtifactData `list labels`.
- **Next, when the user has marked them:** compare the editor with the user, per rule (false rejects vs. missed problems). Read every note as the user's reasoning. 13 production posts show no editor verdict: the 10-12/10-13 ones predate the editor, and some later ones are likely log-parse misses, so check the day logs first and run today's editor in the cloud only where no verdict exists. Then loosen or tighten rules, with the user's approval.
- **Kept for later sessions (user: "başka birşey anlayıp yanlış değerlendirme yapmayasin"):** `state/calibration/items.json` holds every item's id, verdict and review history (no images). Claude's memory note `editor-calibration` holds the why, the method and the traps.

## D-25 · 2026-10-17 · Production is started from outside, on the minute
- **User:** "hergün aynı şey üretim saatinde başlamıyor bunun temel sebebini öğren ve çözümü yap". Chosen option: "cron-job.org".
- **Root cause (gh run list):** GitHub's `schedule` trigger is best effort. Our runs started about 5 h late every day: 10-13 at 10:57, 10-14 at 08:58, 10-15 at 08:33 UTC. On 10-16 all three crons were late (03:17→08:09, 04:47→09:18, 06:17→11:34). On 10-17 none had started by 04:00 UTC. Manual `workflow_dispatch` runs start within seconds.
- **Built:** cron-job.org calls `POST /repos/mkaya7204/kavar-studio/actions/workflows/produce.yml/dispatches` (`{"ref":"main","inputs":{"auto":"yes"}}`) daily at 06:17 TRT. With `auto=yes` the run behaves like a scheduled one: the guard skips a day already produced (the first test without it started a second full production; Claude cancelled it). Manual runs still force. The user created the account and a fine-grained token (this repo only, Actions: read and write). The token stays with the user and cron-job.org, never in chat or the repo. The GitHub crons stay as backup; the guard step skips a day that is already produced.
- **Guarded by:** tests/test_guards.py (`test_cron_job_org_start_is_guarded`), RISKS.md A1. During "yükle", a missing run is still started by hand (CLAUDE.md §2.1).

## D-26 · 2026-10-17 · Second ElevenLabs account connected
- **User:** "yeni hesabı bağlıcam" (the D-23 plan: "hangisi biterse diğerine geçersin").
- **Built:** src/tts_engine.py tries `ELEVENLABS_API_KEY`, and on HTTP 401/402/403 (key or quota) `ELEVENLABS_API_KEY_2`. Both use the locked George voice, so D-07 holds. The user added the secret; the key needed the "Text to Speech: Access" permission (the first try returned "missing the permission text_to_speech"). All workflows that speak pass both keys. `probe.yml` makes George say one word per key and prints the first account's credits.
- **Verified (probe run 39012493164):** key 1 HTTP 200, 9,991 of 10,000 credits used; key 2 HTTP 200.
- **Guarded by:** tests/test_decisions.py (`test_second_elevenlabs_account_takes_over_with_george`).

## D-27 · 2026-10-17 · Rejected Reels fixed by hand, editor taught
- **User:** "diğer red edilen reel incele düzeltilecek doğru şekilde düzelt editörede öğret nasıl yapacağını ... kuralına göre doğru bizim istediğimiz şekilde".
- **Built:** templates/hyperframes_news lifts the hook's proof box only into the room the shrinking headline frees (`LIFT`, was a fixed 150 px), and the domain stamp sits under the box. rerender.yml now runs the editor and uploads its verdict. Four lessons in rules/editor_lessons.md (2.5 s overlap, empty card, proof that proves the hook, hashtag spelling).
- **Result:** Train with Pasta passed the editor after the hand fix; Claude checked the 2.5 s frame and the site (hands-free, Apple Intelligence and plans are on pppasta.com, no prices). Craft Agents (no clean proof on a fresh capture) and Ultracite v8 (same changelog proof, empty card) were dropped.
- **Open item closed (same day, user: "açık kalanı yapalım"):** there was no empty card. frames.yml (new: a cloud contact sheet of any stretch of a Reel) showed card 02 enters at 12.0 s and is full by 12.75 s; the editor's single middle frame (12.05 s) fell on the entrance. The editor now also sees the frame 1 s later, and the lesson was corrected.
- **Guarded by:** tests/test_biz_denedik.py (`test_hook_box_never_rises_into_the_headline`).
- **Also (user: "bak"):** Ultracite's cards ran one step ahead of the voice. The writer now rejects a draft whose card N doesn't match pointN (`card_voice_mismatch`, 0 false alarms on 18 past Reels; test `test_cards_must_match_the_voice_under_them`), and a lesson tells the editor to compare them.

## D-28 · 2026-10-17 · Audit: problems nobody had noticed
- **User:** "başka yerlerde de aklımıza gelmeyen birtakım sorunlar hatalar eksikler varmı diye derinlemesine kapsamlı inceleme yapsak".
- **Found and fixed (each with a test):**
  1. `daily.py fetch` unpacked a second run of the day over the first: the Reel-only run replaced the morning queue (carousels showed "empty") and the morning log with the editor's verdicts. Now the queue is merged slot by slot and the log appended (`_unpack_keeping_today`).
  2. The "Biz denedik" answer card cut long answers with an ellipsis, against the 2026-10-16 lesson. Now the font shrinks (38 to 27 px) and an answer that still doesn't fit is not shown (`_answer_card`).
  3. The price check missed "trial", "paid", "discount", "premium" and credit amounts ("500 kredi", "10,000 credits"). Added; no false alarm on past posts.
  4. Used tools were only the last 10 Reels, matched by exact name: a tool could come back after ~3 days, and "Nemotron 3.5 Super VL" was a candidate the day after the "Nemotron 3.5" Reel. Now `state/used_tools.json` keeps 500 names (seeded with all 19 past Reels) and a longer or shorter form of a name counts (`already_used`).
  5. openai.com refuses the cloud (HTTP 403): 3 of the 6 news tries on 10-17 went to OpenAI and failed. A site that refuses is now skipped for the rest of the run and the refusal doesn't use a try.
- **Carousel cover headline (found by the OpenAI test):** a long cover headline grew upward into a wide cover image at full size, and the layout check said "0 problems": the cover box is bottom-aligned, and the overflow check (scrollHeight) never sees text above the box. Now the box starts 12 px under the image, and the fit and the check both count overflow above the box (`tooTall` in templates/carousel/index.html). Verified on news-test run 39024571806: the headline sits under the image one size smaller; other slides unchanged. A lesson stops the writer from adding "no information about Turkey".
- **Checked, no problem:** feed dates without a time zone, rejected news marked used, sources are company blogs only, price check covers every text field, editor and trial judge drop unchecked output, free-model routes only.
- **OpenAI reader route (user: "başka bir yolla almak olsun"):** when a page answers 401/403/429, src/article_capture.py takes the same page's HTML from the reader service r.jina.ai and shows it to the browser under the article's own address, so text, cover, date and the page screenshot come out as usual. Only the public URL is sent; the images still come from OpenAI's own server (images.ctfassets.net). Verified in news-test run 39022883644 (Itaú article: 9,247 characters, OpenAI's own cover, the real page on slide 2, date 16 Oct). That carousel was rejected for a separate template fault: a 4-line cover headline runs into the cover image.
- **Guarded by:** tests/test_daily.py, tests/test_decisions.py, tests/test_biz_denedik.py.

## D-29 · 2026-10-17 · Morning Reel at 07:30 (Turkey), produced first; smarter selection for every slot
- **User:** "bizim zaten belli konseptimiz değişiklik yapmayacağız ... sabah saatinde de bir reel ekleyelim bu da sabah saatlerinde Türkiye'deki AI teknolojik gelişmeler konulu olsun ... 7:30 olsun ... keskin hatlarla belli olsun ... ilk sadece sabah reel çıkarılmaya çalışılacak, hazırlandı planlamaya alındıktan sonra diğerleri için çalışma başlatılacak ... kaynaklar olarak kurumların kendi siteleri ve sektörün önde gelen alakalı siteleri ... kaynak siteden haberi gördük, sistem hemen ilgili kurumun sitesinden baksın, aynı görseller kullanılmışsa hemen alıp kullansın ... hangi haberin daha fazla kitleye hitap ettiği, ilgi çekici olması ... daha akıllı seçim yapılması için uğraşıyoruz".
- **Decided:**
  1. The four existing slots and their concepts stay as they are (11:45 tool Reel, 12:30 / 18:00 news carousels, 20:30 "Biz denedik" Reel).
  2. New slot 07:30 Reel, one concept only: AI and technology developments in Turkey.
  3. Order: the morning Reel is produced first; the other posts start after it is scheduled (one thing at a time in a crisis). If nobody starts them, they start on their own (planned: 08:00).
  4. Sources for the 07:30 Reel: institutions' own sites and the leading Turkish tech news sites. A story found on a news site is followed to the institution's own page, and images come from there (the institution's own images). This widens rule 9 for this slot only; press photos stay banned.
  5. The main work: in every slot, pick the candidate that reaches more people and is more interesting, inside the slot's concept.
- **Pictures for the 07:30 Reel (user, same day):** "görseli kaynağına bakılır, eğer kurumdan geliyorsa o görseli kullanır, eğer değilse kurumdan başka görsel kullanılır ... kurumun olduğunu anımsatması bile yeterli, birebir o konuyu anlatan görsel olması şart değil". Built: the institution's page about the story first; if there is none, an image from the institution's own site (home or newsroom); the news site's picture only when it matches an image on the institution's site (compared, not guessed). Facts come from the institution's page, or from the news article when there is none.
- **Waiting for the user:** voice quota for three Reels a day (~30,000 characters a month; one account left this month with 10,000).

## D-30 · 2026-10-18 · Voice only for the Reel the editor approved
- **User:** "ilk anahtarlı hesap zaten kredisi bitmiş ... her denemede ses kullanma önce reel doğru yaptıktan sonra editör onay verince ses kullan ya da tekrar baştan doğru haliyle sesi kullan".
- **Built:** every Reel attempt (tool, "Biz denedik", 07:30 Turkey) is rendered on a silent draft voice with word timings estimated at George's measured pace (`tts_engine.draft_voice` / `reel_voice`; daily.py sets `KAVAR_DRAFT_VOICE`). The editor reviews that draft. Only when it says "publish", `src/voice_final.py` voices the same script and pictures with George once and re-renders; the voiced Reel must pass the measured first-frame and 14-26 s checks before it is queued. A rejected draft spends no voice. If the voice fails, no Reel is made and no further attempt runs (§1.6). Hand fixes (rerender.yml) still voice directly.
- **Guarded by:** tests/test_voice_last.py.
- **Note:** ElevenLabs account 1 is out of credits (HTTP 401 on 2026-10-18); account 2 carries the voice.
- **Not merged (user, same night):** "sabah çalıştırmak için henüz temiz reel çıkaramıyoruz ... önce temiz reel çıkar ondan sonra sabah reel çalışmasını ekleriz". Clarified: "onaylanan reel üzerine ses direk eklenmeyecek" - the approved Reel is rebuilt from scratch with the voice (as built: voice_final re-runs the whole build on the real timings). Dry run 39074237044: draft 19.5 s, voiced rebuild 20.2 s.

## D-31 · 2026-10-18 · Guide concept at 07:30 (Reel) and 18:00 (carousel); Turkey Reel cancelled
- **User:** "türkiye gelişmesini yapmayalım ... bilinen AI modelleri veya AI kurumlarının özelliklerinin anlatıldığı veya doğru kullanımlarla ilgili şeyler yapsak çünkü insanların kafası çok karışık ... (örnek: animasyon için Claude terminal + render mı, tarayıcıda artifact/HTML mi, hangisi daha kullanışlı, eklentilerle güçlendirme önerileri)". "ücretli ya da ücretsiz olmasının bir önemi yok ... biz yol göstericisi olacağız, doğru kullanım, doğru amaçla kullanım ... henüz bilmedikleri özellikler ya da kullanım yerine göre farklı modlarda veya şekillerde kullanılıyor ... reel olmasını tercih ederim ... sabah 7.30 koyarız, bir post olarak da birinin yerine kullanırız". Approved the proposal "07:30 Rehber Reel + 18:00 Rehber carousel": "tamam öyle yapalım".
- **Decided:** 07:30 Reel = guide; 18:00 carousel = guide (12:30 stays the news carousel, with "Biz denedik" first; 11:45 tool Reel and 20:30 best Reel unchanged). D-29's Turkey concept is cancelled (src/tr_reel.py is not merged). Facts come from the companies' official docs / help pages and our own tries, never from memory; no prices, plans, free/paid (§1.1).
- **Order:** first a hand-made sample shown to the user, then the pipeline; `main` keeps the old 4 slots until a clean guide Reel exists.
- **Built (same night, user: "sabaha üretime hazır olması için çalışmaya başla"):** src/guide_reel.py takes the place of the Turkey Reel in the morning stage: candidates are the companies' own blog posts of the last 14 days, ranked by content_ranker in the "guide_reel" concept (a feature a Turkish viewer can use today; research, business news, enterprise/developer-only off concept); facts and pictures only from the company's page; silent draft -> editor -> voiced rebuild (D-30). The 18:00 guide carousel comes next; until it exists 18:00 stays a news carousel.
- **Guarded by:** tests/test_decisions.py (schedule: 07:30 concept "guide"), tests/test_daily.py (morning stage, guide candidates), tests/test_voice_last.py.

## D-32 · 2026-10-18 · Price rule: plans, beta and credit use may be named
- **User:** "beta olayı elbette sınırlı kullanıcı için veya başka özel durumlar olursa da uygundur hatta ücretsiz değil paket söylesen de uygundur örnek veriyorum pro pakette bu özellik kullanılıyor ya da ... fable mesela kredi istiyor hatta onun böyle olmasının sebebi de bir konu olabilir". Proposed boundary accepted ("fable bir örnekti sadece sen daha değerli şeyleri bul ... çalışmaya başla").
- **Decided:** §1.1 stays, with a boundary. Allowed when the source says so: the plan / package a feature comes in (Pro, Plus, Premium, a subscription), beta or limited access, "kredi harcıyor / kullanım hakkından düşüyor" without amounts, and why it works that way. Still banned: amounts, currencies, discounts, campaigns, trials, "bedava / ücretsiz" / free vs paid as a selling line. Reason: the 10-18 guide dry run had to hide that Gemini 4 Argon is for subscribers, which made the Reel misleading.
- **Built:** `PRICE_PATTERN` no longer flags abonelik / subscription / premium (credit amounts stay flagged); `NO_PRICE_RULE` (all writers and the editor) names what is allowed; the guide Reel says when a feature is beta, plan-only or uses credits.
- **Guarded by:** tests/test_policy.py (SAFE list: plan, beta, credit-use phrases), tests/test_decisions.py (credit amounts, paid, discount, trial still caught).

## D-33 · 2026-10-18 · A rejected Reel draft is fixed, not thrown away
- **User:** "bir reel ses olmadan yapılacak editör vs red derse sen devreye giriyorsun düzeltilecek bir yanı varsa düzelt hatta sen de hata yapıyorsun sorun var editör haklı deyip düzeltmeden sen de reel iptal edip başka reel aramıyorsun ... hep aynı yerde dönüp duruyoruz ... kalıcı çözüm yapmıyorsun". Earlier the same day: "her seferinde neden benim söylememi bekliyorsun red edilenleri sen uygun hale getir sende yapamıyorsan başka reel baktır".
- **Why:** on 10-18, five tool Reels in a row were rejected and thrown away (proof picture not showing the promise, cut text, subtitles over picture text, overstated claims, a non-AI tool); each time a new tool was tried and the same faults came back.
- **Built:** daily._reel_attempt: when the editor rejects the silent draft (D-30), `src/reel_fixer.py` runs (REEL_FIX_ROUNDS = 2). One Claude call reads the editor's problems, the script, the tool's source, the rejected frames and a numbered sheet of every picture we have (guide Reels: the page's figures / video stills / cover; tool Reels: proof-shaped windows over the site's full page; "Biz denedik": text only, our outputs stay). It either fixes everything (claims, hook, cards, caption, hashtags, picks the pictures that show the promise or rewrites the promise to match the best picture) or says the topic can't be fixed (no AI, off concept, nothing honest to say, no usable picture). The fix passes the normal script checks, is rendered again on the draft voice and goes back to the editor. Only an approved draft is voiced. Unfixable → the next tool, as before.
- **Claude's own part (morning "yükle"):** a rejection is never answered with "editör haklı" and an empty slot: fix it by hand or get another Reel made, without asking (memory: fix-rejections-without-asking).
- **First cloud tests (same day):** the fixer sees up to 12 windows over the whole page (it saw one and gave up on Inbox Zero); its word limit is the writers' 42 (a stricter 38 refused valid scripts). Inbox Zero was fixed twice (claim cut to the source, the product's real reply-draft screen chosen) and still rejected for one template fault: captions sat on the site picture's text, as in most rejections of 10-18. The template now hides the captions during the two site shots (the voice goes on). MeetPaw was rightly "not fixable" (no AI): tool Reel candidates are now ranked by content_ranker in the tool concept and tools with no AI are dropped before any capture (ai_tools_first, 8 candidates fetched).
- **Guarded by:** tests/test_voice_last.py (fix then publish, unfixable moves on, fixes stay silent, script rules kept, whole-page candidates, captions hidden during shots, non-AI tools dropped).

## D-34 · 2026-10-18 · George says product names the Turkish way
- **User:** "11:45 reel instagramdan sildim çünkü seslendirme hatası var ... gemini yazıldığı gibi okuyor sanırım önceki reellerde ismi geçen AI isimlerini de yazıyla nasıl yazıldıysa öyle okuyor bu çok kötü bunu düzeltmemiz gerekiyor".
- **Built:** `tts_engine.spoken_text` sends George each name as a Turkish reader says it, from `rules/pronunciation.json` ("Gemini" -> "Cemini", "ChatGPT" -> "Çetcipiti", "Google" -> "Gugıl"...), one word for one word with Turkish suffixes kept. `written_words` puts the script's own spelling back on the word timings, so captions still read "Gemini". The silent draft is unchanged (it shows the written text). Names are added to the JSON file; never two words for one. `say.yml` speaks one test sentence to check a pronunciation (spends only its characters).
- **Made permanent for every name (user, same day, after listening to the say.yml sample: "doğru söylüyor ama bunu sadece bu bilinen isimler için değil tanıtılan hangi isimde bir ürün olursa onun söylenişi de doğru söyleyecek, ekranda yazılışı nasıl yazılıyorsa ismi olduğu gibi yazılsın, ilerde unutup böyle sorunlar olmaması için sistemde kalıcı hale getir"):** before George speaks, `tts_engine.learn_names` asks Claude for the Turkish way to say every foreign name, English word or abbreviation in the voiceover that isn't known yet (new tools too: "Openbroca", "SpeechFast"). Answers must be one word of Turkish letters (parts joined) and appear in the text; they are kept in `state/pronunciations.json` (committed by the cloud run), so a name is said the same way every time. The hand-checked list always wins. Screens, cards and captions always show the written name.
- **Guarded by:** tests/test_voice_last.py (spoken text, whole words only, one-for-one, captions keep the spelling, new names learned and remembered, bad answers refused).

## D-35 · 2026-10-19 · No fresh news: use the unused news of the last 7 days
- **User:** asked during the morning "yükle" after the day produced 0 of 5 posts, whether to add the fallback: "Olur test et ekle".
- **Why:** on Monday 10-19 no company blog had posted anything unused in 72 h (weekend), so `fetch_news` returned 0 candidates and both carousel slots stayed empty. The same stories (15 Oct FLUX.3 Klein, 14 Oct Meta AI glasses) were then made by hand and passed the editor.
- **Built:** `src/news_fetcher.fetch_news` keeps the 72 h window (`max_age_hours`); when it holds fewer than `min_fresh` (6) unused items, the unused items of the last `fallback_age_hours` (168) are added after the fresh ones (news_sources.json), logged as "[news] N unused in 72 h; adding M unused from the last 168 h". A first version that fell back only on an empty pool would not have helped on 10-19: a live check found one fresh item, a Samsung SSD ad. Ranking (content_ranker, repeats flagged) and the editor gate are unchanged.
- **Guarded by:** tests/test_daily.py (72 h window kept when enough fresh news exists; a thin pool is topped up from 7 days, fresh first, used and older items stay out).

## D-36 · 2026-10-19 · A tool Reel's proof is the product's own screens
- **User:** after the 10-19 report (3 tool Reels rejected 3 x 3 times for slogan cards; the "Biz denedik" Reel step crashed without a trial output), Claude proposed both fixes; the user: "İki içinde onay veriyorum".
- **Why:** the proof box was always cut from the top 4 screens of the home page, where tool sites show slogans, prompt cards and logo walls; the product's interface is further down, on its feature pages or in its README.
- **Built:** `src/product_images.py` + `media_capturer` (after the captures it scrolls the whole page and reads PAGE_MEDIA_JS): big images anywhere on the page, the GitHub README's screenshots (also behind the site's own /github redirect), the og:image of up to 5 of the site's feature pages (pricing, login, blog... skipped); badges, logos, svg, tiny and flat images are dropped, at most 6. The tool pipeline adds them to `best_proof_crop` (shown whole, letterboxed, never cut) and the Reel fixer sees them first. The proof picker now also refuses a slogan or marketing headline on its own, a menu of feature cards, a template/prompt card and a wall of customer logos. Test runs on 10-19 (rerender draft=yes, George not spent): Krea 3 and Popcraft got real outputs as proof (a knight render, a dragon, an avatar video) instead of prompt / menu cards; the editor's remaining objections were the old scripts' text. Inbox Zero had no allowed picture and was skipped before a script was spent; its README (behind getinboxzero.com/github) was added after that run.
- **Also:** `rerender.yml -f draft=yes` renders on the silent draft voice (D-30) to test pictures / templates; `news-test.yml reel=yes` logs "no Biz denedik Reel" instead of crashing when the trial gave no output.
- **Guarded by:** tests/test_product_images.py (collected and filtered, README behind a redirect, offered to the picker whole, slogans / card menus / logo walls refused, the fixer sees them first).


## D-37 · 2026-10-22 · Unposted approved posts are a reserve for empty slots
- **User:** after 10-22 was filled with the unposted posts of 10-21: "Yarın veya başka gün red birşey çıkarsa bunkikanilmayanlari boş olan saatlere yerine kullanırız hem boşa gitmez hemde token harcanmaz busuna".
- **Why:** on 10-21 four editor-approved posts were made but the weekly Claude limit stopped the scheduling; on 10-22 the cloud made 0/5 and three of them filled the day. Approved posts thrown away cost tokens and voice that were already spent.
- **Built:** `state/reserve.json` lists editor-approved, never-published posts (kind, concept, title, local folder, date made). During the morning "yükle" (CLAUDE.md §2 step 2) an empty or rejected slot is filled first from the reserve when an item fits the slot's concept and is still current (company news ages in days, guide and tool Reels last longer; captions with "bugün/dün" are corrected); only then is a fix or a new cloud run started. A reserve item is removed once posted. Started with the 10-21 OpenAI-Orchestra Bio carousel.
- **Made automatic (user, same day):** "normal günlük sabah üretiminde editörden onay alıp yayınlamaya uygun fazlalık varsa onları da yedeklemeye alıp ... yedeklemedekilerde hazır üretilmiş halde yedeklensin". `src/reserve.py`: an item is kept READY, the files Business Suite needs (Reel: upload.mp4, cover.jpg, post.json, script.json, verdict; carousel: slides, story, caption, carousel.json) are copied into `reserve/<name>/` on this PC (gitignored; output/ is replaced every morning) and listed in `state/reserve.json`. `daily._produce_rest` names approved posts that found no slot in `output/reserve/<date>.json`; `daily.py fetch` copies them into the reserve. `daily.py reserve` lists (age, current or old: news 4 days, Reels 14), `reserve keep HH:MM` keeps an unposted ready item of today, `reserve used N` drops a posted one with its files. Note: today the run stops each slot at its first approved post, so cloud surplus is rare; most reserve items will be unposted ready posts.
- **Guarded by:** tests/test_reserve.py (kept files are the ones posting needs, listed once, posted items removed with their files, old news marked, surplus of the day goes to the reserve, no surplus no file).

## D-38 · 2026-10-22 · Stabilization: fewer slots, shorter chain, loud failures
- **User:** after three read-only audits: "neden sürekli hatalı veya eksik üretim yapamıyoruz sistem neyden takılı kalıyor ... sen sistemin gerçek çalışma haline göre düzeltme öneri çözüm getir Yeter artık". Claude proposed six changes (freeze; one carousel + one Reel until 7 clean days; Reels chosen by their material; shorter chain and loud failures; publish first; weekly numbers). User: "Evet".
- **Why (from the records):** 11 days, 158 commits, 36 decisions, 55 editor lessons; 15 of 39 slots filled; 9 of 32 Reels passed the editor (18 of 23 rejections: proof does not show the promise); 1 follow from 36 posts. Tool sites have no product screens, and each rejection got a new layer (proof picker, product screens, fixer) instead of a different source; the fixer itself cropped the proof (reel_fixer.apply_pictures used ImageOps.fit; cut text in 12 of 14 fix rounds; ToDo.is 10-21: the cut text appeared in the fix rounds). Seven Claude steps fail silently on one subscription; 10-22 made 0/5 and the run showed success.
- **Built:** schedule.json = 12:30 carousel + 20:30 Reel, `guide_reel: true`, `tool_reels: false`; the guide Reel is made every morning and fills 20:30 when there is no "Biz denedik" Reel, else it goes to the reserve (daily._build_queue, _produce_rest). REEL_FIX_ROUNDS = 0 (D-33 off). Proof pictures are shown whole in the fixer and the guide Reel (`_fit_whole`, D-36 applied everywhere). A live tool with no product screen is skipped before any script (main.produce_video; hand-written scripts exempt). carousel_writer, editor_review, the proof picker and the ranker log why Claude gave nothing. The produce command exits 1 when nothing is ready (`daily.empty_day`). CLAUDE.md: freeze rule (§0), D-38 notes in §1.2 and §1.7, morning order publish-first and Monday numbers (§2). RISKS.md: the 10-22 limit cause marked unproven.
- **Not changed:** the editor's rules and threshold, George, prices, "Biz denedik" (its Reel keeps 20:30), the reserve. Slots come back only after 7 days with both filled, with the user's approval.
- **Guarded by (D-38):** tests/test_decisions.py::test_schedule_slots; tests/test_daily.py (d38: guide Reel fills 20:30, no tool Reel, "Biz denedik" keeps 20:30 and the guide Reel goes to the reserve, empty day reported; guide proof letterboxed); tests/test_voice_last.py (no fixer run; the fixer never crops); tests/test_product_images.py (no product screens = skipped before any script).

## D-39 · 2026-10-22 · The system records its failures and reacts to repeats by itself
- **User:** "Benim istediğim sadece hatanın düzeltilmesi değil ... eksik olan tarafta kendini geliştirip hataları düzeltip kendiliğinden doğrusunu yapamadıktan sonra herşey boşuna bir çaba". Claude proposed four parts (failure ledger, automatic reactions, measuring each editor lesson, steering by results), the first two first; user: "Evet".
- **Why:** failures were free text in the day log; nothing counted them, so the same fault returned (no_proof in 11 and cut_text in 10 of the 14 rejected tool Reels of the last 7 days) and the only "learning" was 55 editor lessons whose effect was never measured.
- **Built (parts 1-2):** `src/failures.py`: `record()` / `ok()` keep every outcome as data in `state/failures.json` (date, stage, kind news/guide/trial/tool, item, host, categories from `classify()`: no_proof, cut_text, claude_empty, source_refused, off_concept, facts, price, voice, timeout, other; `rendered` false when nothing was made). `react()` runs at the start of every production (logged as "self-correct: ..."): a news host with 3 source failures in 7 days is skipped for 7 days; a Reel kind with 3 rejected drafts and no approval in 7 days is paused for 7 days, then tried again. Mornings with no candidate or no answer from Claude are counted but never pause a kind. daily.py records news failures / rejections / approvals and Reel pipeline failures / rejections / approvals, and honours pauses and blocked hosts. `python daily.py failures` prints the last 7 days. The ledger was started from state/metrics/reels.json (34 Reel outcomes, 10-13..10-21); today no rule fires (tool Reels: 7 approved, 14 rejected; guide: 2 approved, 1 rejected).
- **Next (parts 3-4, same approval):** each editor lesson's effect on its rejection category; weekly results by kind and hook pattern feeding the ranker.
- **Guarded by:** tests/test_failures.py (classification from real texts, host skipped then retried, kind paused then retried, a kind that also works never paused, empty mornings never pause, old failures leave the window, daily records a rejected Reel and honours a pause); tests/conftest.py keeps the real ledger out of tests.

## D-40 · 2026-10-22 · All five slots back; the recorded rejection causes fixed at their source
- **User:** "1 hafta bu düzenle devam etsek haftaya başka saat eklesek yine aynı sorunlar baş gösterecek ... çözümü bu 1 haftalıkta bulmayı uymuyorsan zaten geçmişteki haftaya bakıp halederdin saçma sapan zaman çalmaktan başka birşey bulmuyorsun". Claude proposed: five slots back now, every recorded cause fixed in code with a test on its real example. User: "Evet diyorum derin araştırma yap en iyi yolu bumu çözüm olarak riskleri ve en iyisini bulup öyle yap varsayım yapmadan".
- **Evidence (the rejected files, not guesses):**
  - Empty pictures: 11 of 119 captured figures / page shots score as empty (edge share < 0.025, or a 97 % flat background): OpenAI's page via the reader = a green gradient (10-20 slide 2 rejected), a blank figure, the "Rosalind" card, "This page couldn't load", a Gemini logo strip, robot-arm art, the abstract "4" (guide Reel rejected 10-19), VocabX's figure 5 = the empty first frame of an animation (10-22 rejected). No usable picture scored below (sparse FairStress illustration 0.027, a white Windows UI 0.040).
  - Wrong picture: FairStress (10-22) had good alt texts; the writer put figure 2 on the slide about figure 3 and 3 on 4 (off by one) and figure 1 twice. The writer never sees the pictures, only their alt texts.
  - Editor fix lost the post: YouTube (10-22) pasted the editor's cover (7 words, limit 6) and was thrown away; the editor itself said the story and caption couldn't be changed by slide fixes.
  - Play-button still: Copilot (10-20) figure is a video thumbnail with a play button and a real person; no reliable way to see that in code, the editor saw it.
  - Reel cut text: ToDo.is frame 0 measured (text touches both inner edges at zoom 1.0); proof windows cut at fixed steps (Composio's half buttons); the hook zoom 1.0->1.12 and the site-shot zoom 1.02->1.3 push the edges out (1.3 leaves 831 of 1080 px).
  - 07:30: the guide Reel was ready 06:28 (10-21) but the archive only came at 07:34, after the whole job.
- **Built:** schedule.json five slots, `tool_reels: true` (the product-screen gate of D-38 stays). `article_capture.informative()`: a figure that shows nothing is shot again after 2.5 s (animations), then dropped; an empty page shot sets `page_blank`, and the writer may not use "page". `news_writer`: each figure slide carries `visual_quote` (words copied from that figure's alt / caption); `_visual_problems` rejects a quote that doesn't match its figure (naming the figure it does match), a figure used twice and a blank page. The editor names `bad_visual_slides`; a "fix" verdict is now rewritten by the writer (`revise_for_editor`: slides, story and caption, inside every rule; wrong pictures dropped and kept out); pasting the editor's text is only the fallback. Reels: proof windows end in the quietest rows nearby (`_snap_window`), every proof is shown whole with a margin for the hook zoom (`_fit_whole`, HOOK_ZOOM), the first site shot zooms to 1.12 instead of 1.3; the guide Reel never uses an empty cover. produce.yml: the morning guide Reel is its own step and artifact (`kavar-morning`), then the rest; `daily.py produce morning|rest` skips a stage already made unless forced; `fetch` takes `kavar-morning` from a run still going (`gh run download`, else the artifacts API).
- **Not changed:** the editor's rules and threshold, the fixer stays off (D-38: 1 approval from 7 fixed Reels), George, prices, "Biz denedik", the reserve, the failure ledger.
- **Risks:** fewer pictures per carousel when figures are dropped (text-only slides); the writer may need an extra try to give matching quotes; letterboxed proofs are ~11 % smaller; untested in production until the first run (a dry run first). The play-button / real-person case is still left to the editor (now dropped as a bad visual instead of losing the post).
- **Guarded by:** tests/test_causes.py (real VocabX empty frame and FairStress illustration; blank / gradient / chart; the 10-22 FairStress slides caught with the right figure named, the right ones pass; blank page refused; the editor's fix goes to the writer and a bad picture stays out; proof windows end in a gap; proofs whole and clear of the zoom; shot zoom; two-step day never repeats a stage; fetch takes a running run's morning artifact; workflow order), tests/test_decisions.py::test_schedule_slots.

## D-41 · 2026-10-22 · The guide Reel also reads official feature announcements (Workspace Updates)
- **User:** asked to choose for the empty 07:30 slot between (a) official help / feature pages as a guide source and (b) filling it from the reserve or a tool Reel: "evet ve a".
- **Evidence:** on 10-22 three runs found 0 guide topics in 40 company posts. In the last 14 days the Gemini blog had 7 posts (every guide-worthy one already used), the Workspace product blog 0, Android 3; the news carousels use the same blogs. Probed feeds (10-22): Google Workspace Updates 22 posts in 14 days, each naming who can use it (e.g. "users with personal Google accounts"); Search 6, Windows 3, Apple Newsroom 11 (almost none about AI), Photos / Chrome / Maps / Microsoft 365 0; Copilot, Canva, Adobe, WhatsApp, Instagram, Anthropic had no readable feed. With Workspace Updates added, the same ranker found 9 guide topics in a pool of 55 (Docs Live by voice, customising Gemini, Meet live translation in 63 languages, Gemini in Sheets on iPhone, NotebookLM slides / video overviews...); paid-only features (Gmail Live) were left out.
- **Built:** news_sources.json `guide_feeds` (Google Workspace Updates), read by `guide_reel.fetch_guide` only, up to GUIDE_FEED_POSTS (15) of its posts, weekly recaps skipped. The news carousels never see it. Concept, ranker, editor and pictures are unchanged.
- **Guarded by:** tests/test_daily.py::test_guide_only_sources_feed_the_guide_reel_and_not_the_news.

## D-42 · 2026-10-23 · Reels: no picture is ever cropped for a shot; AI tools the ranker put OFF are still tried
- **User:** "Yine aynı sorun yine aynı çözümsüz beni delirtiyorsun reel neden yok ve neden bunu çözmüyorsun" (10-23 morning: 2/5, all three Reel slots empty).
- **Evidence (output/logs/2026-10-23.log):** guide Reel attempt 2 (Meet, 63 languages) rejected for "in Google Mee" cut at ~10.7 s. Cause: `guide_reel._detail` cut a picture to its middle 64 % for a second shot whenever the page had fewer than 3 pictures; the approved dry-run Meet Reel of 10-22 had the same cut at 11.6 s. `trial_reel._proof` still cropped pictures with ImageOps.fit. Tool Reel: the ranker put Claude Duet, Bits, Kalender Sync, Playad and Concierge (all AI) OFF and they were dropped, so only Notif was tried (no clean proof) and 11:45 / 20:30 stayed empty; the OFF reason was never logged.
- **Built:** guide_reel shots are whole pictures (`_detail` removed; with one picture it comes back whole). trial_reel's proof uses `_fit_whole`. `ai_tools_first` (the tool Reel entry script) logs the ranker's reason and keeps an OFF tool whose own listing says AI (`AI_WORDS`) after the fitting ones; a tool with no AI (MeetPaw) is still dropped. The editor gate is unchanged.
- **Guarded by:** tests/test_daily.py::test_guide_shots_never_crop_a_picture, ::test_trial_proof_shows_a_picture_whole; tests/test_voice_last.py::test_ai_tools_put_off_by_the_ranker_are_still_tried_last (today's real tool list).

## D-43 · 2026-10-23 · Reels fix themselves: measured cuts rebuilt, the fixer back on, empty Reel slots retried
- **User:** "Beni deli ediyorsun ... hataları düzeltip uygun hale getirecek şekilde düzeltecek bir sistem kuramadım hep aynı şeyler". Claude proposed (1) a measurement of the finished video that catches a cut picture whatever code path made it and repairs it automatically, (2) an empty Reel slot tried with the other Reel kinds before giving up. User: "Iki parçayı kur ama gerçekten kur artık bıktım reel boş deyip düzeltilerek uygun hale getirilecek varsa yapmayıp boş denilmesinden bıktım şu işi gerçekten otomatik akılı hale getir".
- **Why the same failure came back:** cut text was "fixed" on 10-19 (D-36), 10-21 (D-38) and 10-22 (D-40), each time in the one path where it was seen; other paths kept cropping (`guide_reel._detail`, `trial_reel._proof`, the fixer's fixed-step windows), and nothing measured the finished video.
- **Evidence:** edge detail in the outer 24 px of the real frames: clean 0.3-0.83, a card sliding in 1.07, the frames the editor called cut 1.68-3.23 (10-22 11.6 s; 10-23 10.2, 10.7, 11.2 s). A 960 px shot at the 1.12 zoom is 1075 of 1080 px: even a whole picture touched the edges.
- **Built:** `hyperframes_builder.SHOT_MAX`: every shot (all Reel kinds pass `_shot_frame`) is small enough to keep 48 px free at full zoom. `reel_qa.cut_frames` (2 frames a second, a cut must show twice in a row). daily `_review`: the draft is measured before the editor; a cut rebuilds the same Reel with capture "still" (template variable `still`: no shot zoom) on the silent voice (the voicing script now uses `reel_voice`, so George only without KAVAR_DRAFT_VOICE); a cut that stays is a reject the fixer works on, and the voiced Reel is measured again. REEL_FIX_ROUNDS 0 -> 2 (reverses D-38's switch-off, by the user's words above); the fixer's page windows end in a gap (`_snap_window`). Template: every domain line (shot tags, hook stamp, outro) shrinks until it fits (the D-42 guide dry run 39902060913 was rejected twice for "workspaceupdates.googleb…" cut at the tag's edge). `_fill_empty_reel_slots`: after the trial and tool Reels, an empty 07:30 guide slot and then the other empty Reel slots get guide Reels (GUIDE_EXTRA = 2 tries, inside the job's time budget).
- **Not changed:** the editor and its rules, George, prices, "Biz denedik", the slot concepts (the guide slot still takes only a guide Reel), the reserve.
- **Risks:** a still Reel moves less; the fixer and extra guide tries use more Claude time per morning (bounded by JOB_BUDGET); a false cut costs one silent rebuild, never a post.
- **Tuned the same morning:** the approved Voxelo Reel (tool dry run 39902067489) showed a card sliding in at 11.2 s scoring 3.58 at the edge; the check is now 4 frames a second, 3 in a row (0.75 s), so a passing card never counts as a cut.
- **Guarded by (D-43):** tests/test_voice_last.py (real cut / clean / sliding-card frames in tests/fixtures; rebuild before the editor on the silent voice; an unremovable cut never reaches the editor; fixer rounds on the silent voice and voicing after an approved fix; shots inside the frame at full zoom), tests/test_daily.py::test_an_empty_reel_slot_gets_a_guide_reel.

## D-44 · 2026-10-23 · Our own fixing agent, step 1: the knowledge base
- **User:** "dar bir kod kalıbının içine sıkışıp hiç yaratıcı düşünmeyen ... birşey istemiyorum"; "Elimizde zaten yeterince örnek var herşeyi öğret hatta karşılaşmamış olan hatalarında araştırıp ... öğret bunu Claude agent yerine benim kendi agent veya bot yapamazmıyız bu hem ürün olur"; on the order (finish D-43 tests, knowledge base + research, agent, learning loop): "Tamam bu sırayla başla".
- **Built:** knowledge/playbook.md: every recorded failure as problem -> cause -> right fix -> check (35 Reels, 39 ledger outcomes, 13 editor lessons, the user's 5 calibration notes, D-01..D-43), plus web research with sources and trust levels (official / reported / heuristic) for cases not seen yet. Told the user: the brain stays a model (Claude now, swappable); ours are the knowledge, measurements, tools and loop; selling it later needs a paid API key, not the subscription.
- **Next:** the agent (Reels first) reads the playbook; Claude adds what it can't fix (part D of the playbook).

## D-45 · 2026-10-23 · Our own fixing agent replaces the one-shot Reel fixer
- **User:** "Tamam bu sırayla başla" (knowledge base, then the agent), after asking for "kendi agent veya bot" that sees what is wrong and fixes it, not narrow code; "Tamam" to start building it.
- **Built:** src/reel_agent.py: a rejected silent draft goes to an agent session (brain: `claude -p`, swappable in `_run_brain`) with a workspace (output/temp/agent): the knowledge base (knowledge/playbook.md, rules/editor_lessons.md), the verdict, the rejected frames, the source facts, every picture (numbered sheet), the editable script.json and plan.json (proof, shots, still, per-Reel CSS). Its tool src/agent_tools.py render builds the draft on the silent voice, measures it (cuts, first frame, length, pacing) and writes frames every 1.5 s for the agent to look at; it loops up to 4 renders. A fix counts only when result.json says fixed AND the last render is clean AND script/plan are unchanged since it (`accepted`). Every session is logged in state/agent_log.jsonl with its lesson (the learning loop). daily._fix_draft calls the agent; REEL_FIX_ROUNDS 2 -> 1 (the agent iterates inside its round; job time). hyperframes_builder.with_agent_css injects the agent's CSS (styles only). The PC hook blocks the agent and its render locally.
- **Hard limits in code, not in the prompt:** the render refuses prices and broken scripts (text_problems); DRAFT voice forced in the tool; the brain may edit only its workspace and run only the render tool; the editor still decides.
- **Guarded by:** tests/test_agent.py.

## D-46 · 2026-10-23 · George only for a Reel that goes out; never in tests
- **User:** "Yeni çalışma şeklinde hiçbir reelde seslendirme kullanılmayacak sadece onaylanıp yayınlanmaya uygun olan reel de seslendirme kullanılacak hata olmaması için tekrarlıyorum yayınlanmaya Uygun hazır olan reel tekrardan seslendirme ile birlikte yapılacak onun dışında deneme veya işte reel ararken yada reel de düzenleme ekleme yapılırken seslendirme kullanılmayacak ... ben yeni bir hesap açıcam anahtarı paylaşırım".
- **Evidence:** production already voiced only approved Reels (D-30), but test runs did too: the 10-22 Meet dry run and the 10-23 Voxelo dry run were voiced; news-test's Reel step and rerender's default (draft=no) used George. Probe 10-23: key 1 9,999 of 10,000 used; key 2 speaks but had 157 credits (a Reel needs ~250-320).
- **Built:** produce.yml sets KAVAR_DRY on dry runs; daily keeps an approved Reel of a test run silent and saves its words, facts and exact pictures in <reel>/_voice (`_keep_for_voice`), queued with needs_voice. voice.yml (run_id, reel) + src/voice_kept.py voice that Reel once with George, with the production checks (first frame, 14-26 s, no cut), and make the upload copy. news-test's Reel step runs on the draft voice; rerender defaults to draft=yes. A third account (ELEVENLABS_API_KEY_3) is tried after the first two, all George; probe.yml shows all three.
- **Guarded by:** tests/test_voice_last.py (test run: no George, kit kept; restore; no test workflow spends George; third key).

## D-47 · 2026-10-23 · The agent within the Claude limit and the slot times
- **User:** "Bu ne böyle kaç saat sürecek"; "Böyle buna token yetmezki haftalık token yetersiz kalır yetmez her gün böyle bukadar uzun sürerse hem yayın saatinde yayınlamak olan yetişmez hemde limit yetmez".
- **Evidence:** the second agent test (39925350300) ran 70+ min (3 tool attempts, agent sessions up to 25 min) and held the only produce queue, so the NotebookLM Reel for 20:30 waited behind it. Claude cancelled the test.
- **Built:** agent session 25 -> 12 min, turns 60 -> 30, renders 4 -> 3; at most AGENT_SESSIONS_PER_RUN = 2 agent sessions per production run (then the next candidate is tried); test runs (dry=yes) get their own concurrency group, so a test never holds up production or a Reel going out.
- **Guarded by:** tests/test_agent.py::test_the_agent_is_capped_for_usage_and_time, tests/test_voice_last.py::test_no_agent_session_after_the_runs_cap.

## D-48 · 2026-10-23 · Measure the Claude usage of every step before moving any to open models
- **User:** asked to run an open-source model in the cloud with RAG to avoid the limit; Claude answered that a model able to judge frames needs a GPU the free runners don't have, free open models have limits too, the playbook is small enough without RAG, and proposed: measure first, then move the cheap repeated steps (ranking, hook judging, text checks) to free open models, keep the editor and the agent on Claude. User: "Tamam".
- **Built:** src/claude_usage.py: every `claude -p --output-format json` call (10 call sites; the shared writer helper named by its caller) appends seconds, turns, tokens and the CLI's cost estimate to state/claude_usage.jsonl (test runs marked); produce logs "claude usage today: <step>: ..." at the end; `python daily.py usage` prints 7 days per step, costliest first. Tests never write the real log.
- **Next:** after a few production days, a page with the numbers and which steps to move.
- **Guarded by:** tests/test_usage.py (rows and sums; every call site records).
- **Same day, two causes found by the new evidence (run 39942523637):** (1) the cut measured at 20-21 s was Claude's own D-43 domain fit: in the centred outro the single-line domain was as wide as its text and ran off both edges; it is now measured against the parent's padding. (2) The agent's render was refused by the PC hook, which the cloud `claude -p` session loads too; the hook now exits at once when GITHUB_ACTIONS=true (on the PC nothing changes), and the agent is told to read with Read and run the render exactly. Also: GitHub's 2 GB artifact storage was full (the user deleted 15 old archives); retention is now 2-3 days. Guarded by tests/test_guards.py::test_the_cloud_may_run_what_the_pc_may_not, tests/test_voice_last.py::test_a_long_domain_shrinks_to_fit_its_tag.

## D-49 · 2026-10-24 · A produced day must reach the PC (artifact quota, release fallback, the cloud hook)
- **User:** "6.13 üretime başlayıp hem reel hazır değil hemde ... düzenleme çalışma yok ortada ... sen yalan söylüyorsun"; "şunu yaparım bunu yaparım diyorsun hepsi yalan"; then, for the night: "kalıcı çözümler değişmez hale getirecek şekilde sistemi koruma altına alacak şekilde düzenleyip bütün risk değerlendirmeleri yapıp nihai son hale getir ... benim onay vermemi bekleme".
- **Evidence (run 40057675759, 10-24):** the morning guide Reel was approved and voiced with George (key 3) at 06:25 TRT and the day had 3 ready posts (07:30 Reel, 12:30 and 18:00 carousels), but both `upload-artifact` steps failed with "Artifact storage quota has been hit" and the runner's files were gone. D-48's retention-days change (10-23) applied only to new uploads: 50 old archives (862 MB) were still there. "Save state" still committed `state: 2026-10-24 production`, so the 07:47 / 09:17 tries skipped the day. The same run's fixing agent had both its render calls refused: .claude/settings.json runs the PC hook at a Windows path with `onFailure: block`; on Linux the call fails before the script's own GITHUB_ACTIONS exit (D-48's fix) can run. Claude had reported both as fixed on 10-23 without seeing them work in a run.
- **Built:** Claude deleted the 44 archives older than 10-23 (290 MB left). `.github/free_artifacts.sh` deletes archives older than 48 h and fallback releases older than 3 days at the start of every production run (`actions: write`). Uploads `continue-on-error` + `if-no-files-found: error`; a failed upload goes to `.github/deliver.sh` (release `out-<run id>`, files outside the artifact quota), and `daily.py fetch` downloads that release when the artifact is missing. Save state runs only when the day's archive was delivered (artifact or release); a final "Delivery check" step turns the run red otherwise. Every workflow that installs Claude Code removes .claude/settings.json on the runner before running anything (the repo's file, the PC's guard, is unchanged). checks.yml runs on branch pushes only (not the release tags).
- **Guarded by:** tests/test_delivery.py.

## D-50 · 2026-10-24 · The cut check measures sharp detail only; the shot frame's glow stays off the edge
- **User:** "kalıcı çözümler ... sistemi koruma altına alacak şekilde" (2026-10-24).
- **Evidence:** production run 40057675759: two guide Reels ("Uygulamanı tek tıkla siteye at" 21.7 s, "Notların sohbetten yönetiliyor" 23.3 s) were rejected by the measured cut check at [8.0-9.0, 11.75] s and, after the still rebuild, [8.0-9.0, 12.0] / [1.25, 8.25-9.25] s. The plan_timeline of a 38-word draft puts shot1 at ~7.3-9.7 s and shot2 at ~11.4-13.5 s, so the "cuts" were the site shots. During a shot nothing sharp can be in the outer 24 px (the picture is >= 48 px in at full zoom, >= 101 px still; captions are off; the tag and the page mark are 80 px in). What is there is `.shot-frame`'s neon glow (border 40 px in, `box-shadow: 0 0 40px`), a luma ramp ~13 -> 89 across the strip, and the codec's 8 px block steps on it: the real 10-21 todo.is shot frames read 1.40-1.75 against CUT_DETAIL 1.4 with nothing at the edge. "Still" only removes the shot zoom, so it could not change it; whether a shot crossed 1.4 depended on the picture under the glow, which is why the still rebuild even added cuts. (The 10-24 evidence frames were lost: the artifact quota was full. The 1.25 s hook reading could not be tied to one element offline.)
- **Built:** src/reel_qa.py `edge_detail` counts only edge pixels >= EDGE_FLOOR (8), CUT_DETAIL 1.4 -> 1.2. On the real frames: clean 0.43, card sliding 0.79, shot glow 0.21-0.55, cut pictures 1.86-6.5 (margin 2.3x, was 1.3x). templates/hyperframes_news: the shot frame's outer glow 40px -> 12px, its entrance zoom 1.08 -> 1.02 (from 1.08 the border entered at x 0). One template and one check serve every path: guide, tool, trial, the agent's render (agent_tools), the voiced check (daily), voice_kept.
- **Guarded by:** tests/test_voice_last.py::test_a_shot_frames_glow_is_not_a_cut_picture (the real shot frame, tests/fixtures/reel_shot_glow_1021.jpg, and the real cut frames), ::test_no_glow_of_the_shot_frame_reaches_the_measured_edge, ::test_cut_pictures_are_measured_on_the_real_rejected_frames.

## D-51 · 2026-10-25 · A second Reel of the same product gets its own folder
- **User:** "hepsine bak onay veriyorum başla" (2026-10-25, approving the fix of the guide Reel folder bug).
- **Evidence (run 40157644658, 10-25):** the morning guide Reel (Gmail Live, Google Workspace) went to
  `output/reels/2026-10-25_google-workspace`; the empty-slot guide Reel (Sheets / BigQuery, also "Google Workspace")
  was written into the same folder and replaced it. The queue listed that one folder at 07:30 and 11:45. The
  Gmail Live Reel survived only in the morning archive (kept in reserve by hand).
- **Built:** daily.py `_new_reel_folder`: today's Reel folder is `<date>_<product>`, and when it already exists
  `-2`, `-3`. Every Reel path (guide, tool, trial) names its folder there.
- **Guarded by:** tests/test_voice_last.py::test_a_second_reel_of_the_same_product_never_overwrites_the_first.

## D-52 · 2026-10-25 · The repository is public (GitHub Actions minutes)
- **User:** "Herkese açık yap depoyu kim ne yapacak bizim bu önemsiz çalışmamizi" (2026-10-25), after the
  alternatives (spending limit, public, fewer minutes, a self-hosted runner) were laid out.
- **Evidence:** from 10:06 TRT every run (checks 40171509376, news-test 40171686088) stopped in 3-5 s:
  "recent account payments have failed or your spending limit needs to be increased". October had used
  ~1,925 min in the last 300 runs alone (produce 1,582), over the private Free plan's 2,000.
- **Built:** `gh repo edit --visibility public`. Before it: the whole git history was scanned for keys and
  tokens (none, only variable names) and no workflow runs on pull_request / issue events, so outsiders can't
  start a run or reach the secrets. Artifacts, releases and logs are now public too.
- **Guarded by:** nothing in tests; if a workflow ever gets a `pull_request_target` / `issue_comment` trigger,
  the secrets become reachable from forks. Don't add one.

## D-53 · 2026-10-31 · An editor revision that breaks a rule goes back to the writer
- **User:** "şimdi düzelt" (2026-10-31), about the Gemini carousel lost two days running.
- **Evidence:** run 40996509866 (10-30, Gemini docs) and 41163706722 (10-31, Gemini immersive explorations): the
  editor asked for a fix, `revise_for_editor` made ONE revision, which left a news slide at 13 / 15 words
  (needs 20-75): "[news_writer] editor revision rejected: slide 5 (news): body has 15 words". daily then pasted
  the editor's own text, which broke the same rule ("editor fixes break the rules"), and the post was rejected.
  `generate_news` already sends a broken draft back with the rule it broke; the editor revision did not.
- **Built:** src/news_writer.py `revise_for_editor(attempts=3)`: a revision that fails a rule is sent back with
  the error ("keep every editor change; only fix these rules"), up to 3 tries; then the old fallback.
- **Guarded by:** tests/test_causes.py::test_an_editor_revision_that_breaks_a_rule_is_sent_back (the real 10-31
  carousel and article, tests/fixtures/immersive_*_1031.json).
- **Seen working:** `.github/workflows/replay-fix.yml` replays the recorded failing input (tests/fixtures/replay/<case>/:
  the draft, the article, the editor's verdict from the run log) on the real writer. Run 41177698135: 4/4 valid;
  in 3 of 4 the writer again left a slide at 13 / 15 words on try 1 and fixed it on try 2. Not yet seen: the
  editor's verdict on such a revision in a production run.

## D-54 · 2026-10-31 · The editor revision is told the slide length rule before it writes
- **User:** "yazara baştan söyleme çözümünü de şimdi yap" (2026-10-31), after the D-53 replay.
- **Evidence:** replay-fix run 41177698135: in 3 of 4 replays the writer again cut a news slide to 13 / 15 words
  on its first revision (told to remove a repeated / invented sentence); only D-53's retry saved it.
- **Built:** src/news_writer.py `revise_for_editor`: the revision prompt says that removing a sentence must not
  take a slide under the BODY_WORDS limits (news 20-75, why 12-45) and to add another fact from the article
  (never a guess). D-53's retry stays as the safety net.
- **Guarded by:** tests/test_causes.py::test_an_editor_revision_that_breaks_a_rule_is_sent_back (the rule is in
  the first revision prompt); replay-fix.yml on tests/fixtures/replay/ shows how often try 1 now passes.
- **Seen:** replay-fix run 41179183590 (same 2 cases x 2): 4/4 valid, all 4 on the writer's first revision, no
  retry needed (before, run 41177698135: 1 of 4 on the first try). Not yet seen in a production run.

## D-56 · 2026-11-03 · A run makes the NEXT day's posts; "yükle" schedules what the day before made
- **User:** "bundan sonra bir sonraki günün paylaşımlarını hazırlayalım ... yarının paylaşımlarını da bugün hazır
  edelim ben yarın sabah yine yükle deyince sen hazır olanları yüklersin. Sabah çıkmış olanları da bir sonraki gün
  için tutarsın" and "Sen hazırlığını yap" (2026-11-03). (D-55 is taken by the unmerged branch d55-no-picture-no-summary.)
- **Evidence:** 11-02 nothing was posted (no "yükle"); 11-03 the run ended 06:37 TRT with 2/5 (no voice: all three
  ElevenLabs keys quota_exceeded) and the 07:30 Reel went out late again from what 11-02 had made.
- **Built:** schedule.json `publish_lag_days: 1`. daily.py `publish_lag()` / `queue_day()`: `produce` writes the queue
  for queue_day() and the marker state/last_produce.json carries that day, so the 11-03 marker never stops the 11-04
  run; on the PC `load_queue()` / `status` / `publish` stay on today's file. `fetch` brings today's queue if the
  PC doesn't have it yet (yesterday's run, look-back 20 h + 24 h per lag day), then the newest run's queue for tomorrow,
  merged slot by slot, and lists what is kept for tomorrow. produce.yml's guard compares the marker with today + lag.
  Day words: src/script_writer.py `day_words` / DAY_WORD_PATTERN (bugün, dün, yarın, bu sabah, bu akşam ...; "dünya"
  passes) refuse captions (caption_problems), Reel hooks / voiceover / cards (reel_rule_problems) and every carousel
  slide / story text (news_problems); the rule rides along NO_PRICE_RULE into every writer and the editor.
- **Guarded by:** tests/test_d56.py.
- **Seen in run 41582658229 (11-03, posts for 11-04):** log "=== produce morning === (posts for 2026-11-04)", the
  archive held output/queue/2026-11-04.json, and unpacking it on the PC left today's 2026-11-03.json unchanged (md5).
  Result 1/5 (12:30 Grid Protectors carousel): no guide post with a picture, one OpenAI story per day, and the
  approved tool Reel had no voice (key 3: 222 credits left; key 2 refused, reason not logged).
- **Follow-up (same day, recorded cause):** an approved Reel whose voicing fails is no longer thrown away: daily.py
  keeps its silent kit in <reel>/_voice before voicing (`_keep_for_voice`), so voice.yml can voice it later
  (3 approved Reels were lost on 11-03). src/tts_engine.py logs every refused key's reason. Guarded by
  tests/test_voice_last.py::test_an_approved_reel_with_no_voice_left_is_kept_for_voice_yml.

## D-57 · 2026-11-03 · Names: George never meets a foreign word without its pronunciation; texts never show the spoken form
- **User:** "haberini yaptığın markaların isimlerini yanlış söylüyorsun daha önce de düzeltmeye çalıştık olmamış ...
  markanın yazılışı farklı okunuşu farklı olmasına rağmen bazen okunuşu yazıldığı gibi yapıyorsun bazen de yazılışını
  yanlış şekilde okunuşu gibi yazıyorsun bunu sadece bilindik markalar için geçici düzeltmeler yapma keskin kesin net
  hata yapılmayacak önlemler alarak düzenleme yap" (2026-11-03).
- **Evidence (code, D-34 as built):** (1) `learn_names` asked Claude to "list every word it would say wrong" and
  silently used what came back: a name Claude left out was read by Turkish spelling, nothing checked it; (2)
  `written_words` mapped the timed words back to the script's spelling only when both counts matched, else the WHOLE
  caption kept the spoken spelling ("Cemini"); (3) no check stopped a writer from putting a spoken form ("Klod") on a
  card or in a caption. No recorded example was found in the kept files (82 voiceovers, all post texts: 0 spoken
  forms); the user saw it on the page.
- **Built:** src/names.py (shared, no heavy imports). `foreign_words` finds every word George would say wrong by its
  letters (acronyms, CamelCase, q/w/x, th/sh/ch/ee/oo/ou/..., letters with digits, a capitalised mid-sentence word with
  no Turkish letter) that the lexicon lacks; src/tts_engine.py `ensure_pronunciations` names them to Claude as "MUST
  answer", tries once more, and if one is still missing George does not speak (the approved Reel stays silent for
  voice.yml) instead of saying it wrong. "Said right as written" is kept as an answer too. `written_captions` aligns
  word by word (difflib), then turns any spoken form left back into the written name used in the text.
  `phonetic_spellings` / script_writer `written_name_problems` refuse a spoken form in any Reel text (hook, voiceover,
  cards, shots, caption) or carousel text; spoken forms that are Turkish words (kod, oto, slayt) stay allowed.
- **Checked on the records:** the detector flags 1 of 82 past voiceovers (Hera, 11-03: "Hera", "motion"); the
  spelling guard flags 0 of all kept post texts and catches "Klod", "Cemini".
- **Guarded by:** tests/test_names.py.
- **Seen in run 41960625068 (11-05, posts for 11-06):** before George spoke, state/pronunciations.json gained Images -> İmicis,
  GIF -> Cif, LiveReacting -> Layvriyekting, Prelulu -> Prelülü, Premier -> Primiyer, Studio -> Stüdyo and Suno -> Suno (a
  "said as written" answer, kept); no "no pronunciation" stop; 3 Reels voiced (key 4).

## D-58 · 2026-11-03 · News also from AI labs beyond the big companies
- **User:** "ikinci sorunda sadece bilindik isimlerin büyük isimlerin yeni AI haberlerini yapıyorsun" and "bilindik
  olması şart değil, önemli ve yerlerde ses getiren yeni AI modelleri de var" (2026-11-03).
- **Evidence:** news_sources.json had 15 feeds, all big companies (6 Google blogs, OpenAI, NVIDIA, Meta, Microsoft,
  Samsung, GitHub, Hugging Face, Qwen). The 11-04 run had 11 candidates: 6 OpenAI (one per company a day), 5 off-concept.
- **Built:** the official blogs (RSS checked 11-03, fresh posts) of Mistral AI, Ai2 (priority 3), Apple Machine
  Learning Research, Ollama, Suno (2). Still within locked rule 9: the companies' own blogs only.
- **Open (asked the user):** labs with no RSS (Anthropic, xAI, DeepSeek, Moonshot/Kimi, MiniMax, Z.ai, Runway, Black
  Forest Labs, Perplexity, Luma) are not read; "ses getiren" needs a buzz signal.

## D-59 · 2026-11-03 · Labs with no RSS from their own news page; "talked about" puts a story first
- **User:** "onay veriyorum" (2026-11-03), to: read the news pages of the labs with no RSS, and use Hacker News /
  Hugging Face trending only to find what is talked about, the story itself still from the company's own page.
- **Built:** news_sources.json "pages" + src/page_sources.py: Anthropic, xAI, DeepSeek, MiniMax, Kimi (Moonshot AI),
  Black Forest Labs, Runway. The lab's own news page gives the post links; each post's own page gives title (og:title
  without the site name), date (article:published_time / datePublished / written date) and summary; read once, kept in
  state/page_posts.json; at most 8 new post pages per lab and run. src/buzz.py: HN stories of the last 48 h with 80+
  points and the 40 trending Hugging Face models; a news item counts as talked about only when a story / model names
  its versioned product ("DeepSeek-V4.1-Flash-1017", "FLUX 3") or a name starting with the company ("Anthropic files
  S-1"); plain words ("open weights", "Flash") and a company name alone never count, or the big companies would always
  win. news_fetcher puts talked-about items first and the ranker reads "[Şu an konuşuluyor: ...]" in the summary.
  Ranking only: text and images still come from the company's own page (rule 9).
- **Checked live 11-03 (PC):** 29 posts from the 7 pages, Runway "Introducing Solaris" (was "Runway News"), Anthropic's
  "Announcements" category page dropped; talked about: DeepSeek-V4.1-Flash-1017 (HF trending #3), Anthropic S-1 (HN 236),
  FLUX 3, MiniMax H3; the false matches seen first (MiniMax Music by "open weights", HN 2911) are gone.
- **Not readable from outside:** Perplexity (403), Z.ai (404). Luma left out (mostly marketing guides).
- **Guarded by:** tests/test_d59.py (the 11-03 titles, dates and false matches).
- **Seen in runs 41766155691 (11-04) and 41960625068 (11-05):** all 7 lab pages read (11-05: Anthropic 10, xAI 16, BFL 10
  posts), DeepSeek-V4.1-Flash marked talked about. Not yet chosen for a carousel: 11-04 Kimi K3.1 Pro (first pick) was lost
  to a 0-character capture of kimi.com; DeepSeek V4.1 is older than 72 h.

## D-60 · 2026-11-04 · A fourth ElevenLabs key, the old ones kept
- **User:** "Yeni bir tane olsun eskisinin üzerine niye yazıyoruz" (2026-11-04), after creating new keys (the three
  keys in GitHub had 1 / 125 / 222 credits left; a Reel needs 259-279).
- **Built:** `ELEVENLABS_API_KEY_4` in src/tts_engine.py ELEVENLABS_KEYS (tried after 1-3, same George) and in every
  workflow that voices (produce, voice, rerender, news-test, say, trial-rerender) and probe.yml (shows its credits).
- **Guarded by:** tests/test_voice_last.py::test_a_third_voice_account_speaks_george_too.

## D-61 · 2026-11-06 · A setup failure retries at once; the apt retry really leaves the hung mirror
- **User:** "Bunun kesin ve kalıcı hale getirmek için sistemi düzenlemen veya herhangi birşey var yapman için"
  (2026-11-06), after the 06:17 run 42155604768 and the hand-started 42160927527 both died installing system packages
  and nothing was made for 11-07 until a third run at 07:49 TRT.
- **Cause (from the logs):** GitHub's Ubuntu 24 runners take their mirror from /etc/apt/apt-mirrors.txt; the retry in
  .github/apt_install.sh only rewrote the sources, so all 3 tries of both runs went to the same hung Azure mirror. The
  backup crons (07:47 / 09:17) arrive ~7 h late (11-05: 13:54 / 15:45 / 17:45 TRT), so nothing retried.
- **Built:** apt_install.sh switches apt-mirrors.txt too (e0ec3e6, run 42164747954 green; its apt passed on the first
  try, so the switch itself is not seen yet). produce.yml: the setup steps have ids; a last step "Start the next try"
  dispatches produce.yml (main, auto=yes, attempt+1) when a setup step failed, at most 3 tries a day, never for a
  dry run or a content failure. tests/test_delivery.py::test_the_pc_keeps_its_hook reads the file from git, since the
  runner deletes its copy before the tests (it was red on every cloud run, so a red run meant nothing).
- **Guarded by:** tests/test_delivery.py::test_apt_retry_switches_the_runner_mirror_list_too,
  ::test_a_setup_failure_starts_the_next_try_at_once.

## D-62 · 2026-11-07 · A source title with a price word stays out of the caption
- **The user:** "farkettiğin hatayı düzelt" (11-07 "yükle").
- **Cause (from the files):** the 11-08 Google Vids carousel caption ended "Kaynak haber: Generate longer AI videos with
  Omni 1.2 Flash in Google Vids at no cost. — <url>". carousel.py copied the source title into the caption with no
  price check, and PRICE_PATTERN had no "cost" at all (the editor caught "at no cost" only on slide 2's picture).
  Fixed by hand in that caption.txt before scheduling.
- **Built:** script_writer.PRICE_PATTERN also catches "cost(s)", "costly", "no charge"; script_writer.source_line()
  leaves a title with a price / free word out and keeps only the link; carousel._caption_txt uses it.
- **Guarded by:** tests/test_policy.py::test_source_title_with_a_price_word_stays_out_of_the_caption (the real
  11-07 title), ::test_caption_uses_the_checked_source_line, and the new PRICES / SAFE words.

## D-63 · 2026-11-08 · The probe shows when each ElevenLabs key refills
- **The user:** "aylık yenileniyordu anahtarlar" ... "ekle" (11-08), after probe 42454664316 showed key 1 at 1 credit,
  key 3 at ~198 and keys 2 / 4 without user_read (credits unseen); a Reel's voice took 285-326 credits that morning.
- **Built:** probe.yml prints, per key with user_read, the next monthly refill (`next_character_count_reset_unix`,
  UTC) next to the credits used. Keys without user_read still show "missing_permissions".
- **Guarded by:** nothing offline (a manual workflow); checked by the next probe run's log.

## D-64 · 2026-11-08 · Titles shrink to fit their box, whatever css they get
- **The user:** "ikiisnide düzelt sırayla" (11-08, after the run's problems were listed).
- **Cause (from the files):** the 07:30 Google Vids guide Reel (run 42442068688) was lost: the agent's plan.json css
  `#hook-title{white-space:nowrap;font-size:46px}` put the headline on one line; the css font-size did nothing (the
  template sets each title's size on the element), so frame 0 read "15 SANİYELİK YAPAY ZE" and the agent gave up
  after 3 renders. reel_qa.cut_frames measures pictures, not text, so it reported no cut.
- **Built:** templates/hyperframes_news/index.html `fitTitles`: #hook-title and the three card titles shrink (2 px
  steps, not below 36 px) until their width fits their box and the frame minus 60 px a side, before the timeline
  reads their size, and again once the fonts are in. knowledge/playbook.md A2 has the lesson for the agent.
- **Seen on the real example (Chrome, the 11-08 headline + that css):** old template 1398 px in a 920 px box; new
  template 50 px font, 920 px. Not yet seen in a production render.
- **Guarded by:** tests/test_voice_last.py::test_titles_shrink_to_fit_whatever_css_they_get.
- **Also looked at, no code change:** Sequence Tool (11-09 20:30) passed as an AI tool; its listing says "edit
  with words" (text-based editing = transcription), which the tool_reel concept counts as AI. A keyword rule would
  also drop chalk and Norah Studio. The user posted it ("Yine de paylaş"). GPT-6 Cyber's 403 lost nothing: the
  ranker had it OFF (not open to viewers).

## D-65 · 2026-11-09 · More company blogs for the guide Reel; the probe spends no voice
- **The user:** "boş kalsın kaynak ekleyelim başka kaynaklarımızda olsun böylelikle hem çeşitlilik artar ... boş
  yayın sorunumuzun büyük bir kısmını ... testleri ve reelleri ses kredisini kullanmadan yapmaya çalış çünkü
  onaydan geçenleri sadece sesle oluşturuyoruz" (11-09, about the empty 07:30 of 11-10).
- **Cause (from the log of run 42555544560):** 55 company posts gave one guide candidate (Gemini edits whole
  Slides presentations, Workspace Updates); its page had no picture, so the 07:30 guide slot stayed empty twice.
  The 07:30 of 11-10 stays empty (the user).
- **Built:** news_sources.json `guide_feeds` adds the companies' own product blogs (14-day counts checked 11-09):
  ElevenLabs 28, Google Blog (all products) 20, Figma 9, Apple Newsroom 7, Cursor 2. Guide-only: the news carousels
  never read them. src/guide_reel.py: POOL 60 -> 100 (the new sources must reach the ranker) and a post that two
  feeds carry (Google Blog and Gemini) counts once. probe.yml checks the new feeds from GitHub's machines and makes
  George speak only with `voice=yes` (default no); credits and refill dates are still read (free).
  Voice for tests was already off (D-30/D-46: drafts, dry runs, news-test, rerender silent; only an approved Reel
  that goes out is voiced).
- **Guarded by:** tests/test_daily.py::test_guide_sources_d65_more_company_blogs_each_post_once,
  tests/test_probe_no_voice.py.
- **Seen:** probe 42682123138 (voice=no): all six guide feeds HTTP 200 from GitHub's machines, no key spoke;
  checks 42682090345: 286 passed, 1 skipped. **Not yet seen:** the next morning's guide ranking.

## D-66 · 2026-11-12 · The same news on a second blog, and a test-run or reserve tool, count as used
- **The user:** "Herşey hazirmi" (11-12 morning), and the standing rule that empty or wrong slots are fixed
  without asking (CLAUDE.md §2, D-37).
- **Cause (from run 43147166408, posts for 13 Nov):** 12:30 was "Gemini 4 Carbon is now available" from
  deepmind.google; the same announcement from blog.google was the 18:00 carousel of 12 Nov. state/news_history.json
  held URLs only. 20:30 was Kippy AI, the 11:45 Reel of 12 Nov: it was made in a test run (dry=yes commits no
  state), so used_tools.json never had it. 11:45 was Mister Blocks, which sat in state/reserve.json.
- **Built:** src/news_fetcher.py: `mark_used(url, title)` also keeps the title key (lower case, no punctuation)
  in state/news_titles.json (seeded with the 75 titles of past carousels); `fetch_news` skips a used title and the
  same title twice in one fetch. The made posts pass the title (carousel.py, src/guide_reel.py); a story that
  failed (daily.py) keeps its URL only.
  src/script_writer.py: `used_tools()` also counts the reserve's Reels; `remember_tool(name)`. voice.yml: after
  George voices a test-run Reel for publishing, its tool goes into state/used_tools.json and is pushed.
  By hand: 12:30 / 20:30 of 13 Nov replaced by Gemini Decisions API (carousel) and ScroogeFrog AI (voiced) from the
  test runs 43158736030 / 43158731682; their URLs and tools were recorded.
- **Guarded by:** tests/test_d66_repeats.py.
- **Not yet seen:** a production run skipping a second blog's copy; voice.yml committing a tool.

## D-67 · 2026-11-12 · Full check of the system: two open risks closed, cloud packages pinned
- **The user:** "mevcut çalışmamızı kontrol etmeni istiyorum eksik yanlarını tespit etmeni doğrusunu yapmanı ...
  bu sistemi kalıcı hale getirmek için doğru alt yapı ... varsayım yapmadan yüzeysel olmasın" (11-12).
- **Read (records only):** the last 100 cloud runs, state/failures.json (194 outcomes), state/metrics/posts.json
  (98 posts), state/claude_usage.jsonl (1454 calls), state/agent_log.jsonl (39 sessions), every workflow,
  RISKS.md, the queues since 10-12.
- **Found, in numbers:**
  - Production: 42 of 46 produce runs succeeded; the 4 failures were all the runner's package mirror (apt).
    Slots ready per day since 11-08: 5, 5, 4, 4, 4, 5.
  - Editor pass rate per week (42..46): tool Reels 24 / 42 / 55 / 60 / 45 %, guide Reels - / 44 / 50 / 38 / 27 %,
    news carousels - / 100 / 75 / 94 / 100 %. Most frequent rejections: tool no_proof 34, tool cut_text 19,
    guide off_concept 18.
  - Results: 52 Reels: mean reach 144 (min 56, max 224), mean views 166, mean watch 3.1 s (every Reel 1-5 s).
    44 carousels: mean reach 36; per week 54, 48, 21, 17, 16. All 98 posts together: 4 follows, 199 likes,
    45 saves, 16 shares, 10 comments. Reach does not differ by slot, kind or topic.
  - Claude spend in the cloud 11-05..11-12 (API-price equivalent 33.9): tool_site_search 38 %, carousel writer
    25 %, editor 16 %, agent 8 %. 11-10: 43 calls unanswered (shared usage limit).
  - The fixing agent: 30 of 39 sessions fixed the Reel.
  - 4.0 GB of old output (2,370 + 2,727 files) sits in the OneDrive folder of the 4 GB PC.
- **Built (each removes a risk recorded in RISKS.md):**
  - daily.py `produce_news_items`: a story whose editor gave no answer is unmarked (`news_fetcher.unmark`) and
    recorded as not rendered; a real rejection stays used.
  - daily.py `morning_start_warning`, called by `fetch`: a warning when the newest production morning has no
    workflow_dispatch run in the 03:00 UTC hour (cron-job.org stopped or its token expired).
  - constraints.txt: the 59 exact package versions of checks run 43187902047; all 8 installing workflows use
    `-c constraints.txt`. requirements.txt had no versions at all.
  - RISKS.md reviewed: two rows closed, four added (unpinned packages, the shared Claude limit, posting from one
    PC, the thin feedback loop).
- **Not changed (locked decisions, the user decides):** slots, concepts, voice, schedule. The numbers above say
  the factory works and the page does not grow; that needs the user's decision, not more hardening.
- **Guarded by:** tests/test_d67_audit.py.
- **Not yet seen:** a production run on the pinned packages; an unanswered editor in production; the warning on
  a real late morning.

## D-68 · 2026-11-12 · The audit's open points the user approved
- **The user:** "Onayımı istediklerini onaylıyorum" (11-12, after the D-67 report's eight points).
- **Built:**
  - src/fetcher.py `_find_site`: a product's site found by the Claude web search is kept in
    state/tool_sites.json (30 days; a miss is asked again after 3 days). Before, every run searched every
    Product Hunt product again: 212 searches 11-05..11-12, 38 % of the cloud's Claude spend.
  - voice.yml: CLAUDE_CODE_OAUTH_TOKEN + the Claude Code CLI, the PC's hook dropped on the runner (D-49), a learned
    name committed (state/pronunciations.json). Before, a name missing from rules/pronunciation.json stopped the
    run (42859526056, 43164086698).
  - Metrics rows carry `folder` (CLAUDE.md §2.3), so a Reel's numbers join state/metrics/reels.json (hook pattern).
  - Deleted with the user's approval: 26 remote branches already merged into main (left: d55-no-picture-no-summary,
    hook-research, both not merged), and the 118 output folders made before 2026-10-29 on the PC.
- **Still the user's:** the Instagram API token (Meta phone verification), the cron-job.org token's expiry date.
- **Guarded by:** tests/test_d68.py.
- **Not yet seen:** fewer tool_site_search calls in state/claude_usage.jsonl; voice.yml learning a name in a run.

## D-69 · 2026-11-12 · The crow's sign-off at the end of every Reel
- **The user:** "Karga iyi benzetme felsefesinde unutma hani karga hergün yeni şeyler getirir ... reel de sonda
  takip etmeyi yada şuna gönder vs varya ondan sonrasına birde bu karga ve düşünce yapısını ekleyelim doğru
  şekilde" (11-12, after the logo ideas; the crow idea from the D-68 logo page: KAVAR's crow brings the new shiny
  thing of AI every day).
- **Built:** templates/hyperframes_news: a `signoff` scene after the outro (1.6 s): a moon rises, the crow
  (assets/karga.svg) lands with a shiny thing at its beak, the thing glints, "YARIN YENİSİNİ GETİRİRİM." and
  @thekavar.ai + TAKİP ET come up and hold (the last frame is what loops). The outro (send / follow line, handle,
  follow pill, §1.8) is unchanged and comes first. src/hyperframes_builder.py `with_signoff` adds the scene to every
  Reel's plan (all producers use the builder) and a pop + ding to the soundtrack. Length checks 14-26 s ->
  14-27.6 s (daily.py, src/agent_tools.py, src/voice_kept.py); the editor's rules and the fixing agent's prompt say
  the sign-off is the page's signature and never a reason to reject.
- **The crow is the drawing the user saw** (idea 3 of the logo page: sand disc, black crow, blue shiny thing; the
  first render used a different silhouette and the user said "bana göstermiş olduğun karga böyle değildi").
  It is still code-drawn, a placeholder: the user found code-drawn marks artificial
  and asked for outside help. An illustrator's crow replaces assets/karga.svg (same name and viewBox) and every Reel
  follows.
- **Shown to the user before it goes out** (new format, CLAUDE.md §1.10): branch d69-karga, a silent rerender of a
  past Reel, its last frame and the editor's verdict.
- **Approved 2026-11-13** (the user, after the last frame of render 43286044454: "Hepsine izin veriyorum") ->
  merged to main.
- **Guarded by:** tests/test_d69_karga.py, tests/test_decisions.py (outro pill).
- **Not yet seen:** a production Reel with the sign-off.

## D-70 · 2026-11-12 · The user's decisions of 11-12, and the promise list made binding
- **The user:** after the audit and the plan (https://claude.ai/artifact/8nuzgbgVwnEzCJ1t1cTnMN): "C olsun onay
  veriyorum bunuda takip et yeni hangi reel olduğunu bil takip etmesi kolay olsun bakalım tutacak mı", "D onay
  veriyorum olsun", "A için evet"; then "bütün burda söylediklerini yapman için garantiye al" and "bütün bu
  oturumda aldığımız kararlar ... gerçekten yapılacak mı başka oturumda bunu hiç dikkat etmeden ... kendi kafasına
  göre yanlış yapmışsın".
- **Decided (not built yet; each is a line in COMMITMENTS.md):**
  - C: one of the three daily Reels is a 10-12 s single-point Reel, marked "KISA" in the queue, post.json and the
    metrics row, named in every "yükle" report, compared with the long ones after a week.
  - D: the 18:00 carousel becomes a saveable guide carousel (a known AI product's feature, step by step; D-31's
    18:00 guide carousel, never built), not news.
  - A: a tool with a free, open demo (no sign-up; free routes only, §1.5) is really tried in the cloud, our own
    output is shown and the Reel may say "denedik" (extends "Biz denedik", §1.4). Other tools keep today's Reel.
  - The plan's five fixes (writer material + angle, new hook types, an "interest" score in the editor, results
    feeding the writer and ranker, ranking before the site search) are promised; none touches a locked decision.
- **Corrected:** "try the tools the ranker put OFF last" (D-42) was Claude's own reaction to "reel neden yok", not
  the user's decision; Claude had presented it as the user's. It stays only because the records are mixed
  (ranker-OFF PulseDev and Yardlet did above average); the user may change it at any time.
- **The user rejected (don't propose again):** two rounds of post looks and four logo ideas drawn in code ("hiç
  güzel veya özgün değil, çok sıradan ve yapay"). The user asked for outside help: the crow mascot is to be drawn
  by a human illustrator (Claude writes the brief); the post look is decided together with that drawing.
- **Built:** COMMITMENTS.md is the promise list (20 lines, status + evidence); CLAUDE.md §0 makes it binding; a
  SessionStart hook script (.claude/hooks/show_commitments.py)
  prints it; switching it on in .claude/settings.json was refused to Claude (a settings change needs the user's OK),
  so it was OFF until the user approved. **2026-11-13 the user: "Hepsine izin veriyorum" -> ON** (SessionStart in
  .claude/settings.json).
- **Guarded by:** tests/test_d70_commitments.py: dropping one of the 11-12 decisions from the list, an unknown
  status, or removing the hook / rule turns checks red.

## D-77 (2026-11-14): the product's name and its company's logo, as the LAST RESORT for the picture
- **The user:** "Önemli olan ürünün ismi bir de haberi yapılacak şirketin veya firmanın işte logosu gerisi zaten haber içeriği ve video bilgine kalması" (after asking why the 11-15 Reel slots were empty).
- **Why:** on 11-14 the 11:45 / 20:30 Reels were lost to "no product screens" (GAtrends) and to pictures that "did not prove the promise" (Pocket Studio, Gemini skills); the dry run 43571295790 lost all three KISA Reels the same way. It is the most common rejection in state/failures.json (no_proof).
- **The user, the same hour:** "Bu kural gerçekten içerik bulamadığı zaman uygulansın, en son çare olarak ... her türlü içerik bulmaya çalışılacak, uygun değilse bile düzenlenip görselleri uygun doğru hale getirilecek, ondan sonra yine bulunmazsa bu kuralı gerçekleştirecek."
- **Order:** product screens (D-36) -> the fixer agent edits a weak picture (D-45) -> the next tool -> only on the day's last Reel attempt (daily.py sets KAVAR_BRAND_OK) the name / logo picture.
- **Built:** main.py: on the last attempt, a tool without a usable product screen uses src/brand_picture.py (the product's own og:image / twitter:image, else its logo, else its home page); tool.json gets "proof_kind": "brand". D-38's skip stays for the other attempts. Editor rule (.claude/skills/reel-retention-editor/SKILL.md) and rules/editor_lessons.md: pictures are judged as before, but a Reel whose tool data says proof_kind "brand" is never rejected for not showing the promise; still rejected when it is another company's, shows prices, is broken or shows another product. CLAUDE.md §1.7 updated.
- **Guarded by:** tests/test_product_images.py (skip without screens unless last attempt; last attempt -> brand picture; only the last attempt sets the env; share image parsing; the editor rule text).

## D-78 (2026-11-15): two carousels a day stay; tool Reels get more sources; reserve kept, Monday numbers
- **The user:** "1. günde iki karusel kalsın 2. Reel kaynağı yapalım dediklerini 3. Evet 4. Ayrıca konuşalım öyle başlarsın", after Claude showed 103 posts: carousels avg reach 34 and 0 follows, Reels avg reach 145 and 4 follows.
- **Means:** schedule.json keeps 12:30 and 18:00 carousels (no change). Tool Reels will also take candidates from the news channels and GitHub (COMMITMENTS #26). Approved, unposted Reels are kept permanently (#27). A Monday numbers page (#28). Branch deneyenler waits for a talk (#29). The user's own tasks (Instagram token, cron-job.org token, crow drawing) are on hold until they say.

## D-79 (2026-11-15): repeats fixed on main, empty slots still filled, a concept per hour
- **The user:** "Gerçek kuyrukta gördüğün iki sorunun 1 ana sisteme doğru şekilde al 2. Boş kalmasın kuralı devam, bir de istediğin hale gelmesi bölümü için de uygundur diyorum."
- **Found (queues 11-05..11-14):** times are fixed (schedule.json); only 07:30 has its own concept; 11:45 / 20:30 get Reels by rank (best at 20:30), 12:30 / 18:00 get news carousels by rank with the same concept; the ranker never considers the hour. Real repeat: "Gemini 4 Carbon" at 18:00 on 11-12 and 12:30 on 11-13.
- **Means:** D-75's repeat check goes to main (COMMITMENTS #22). _fill_empty_reel_slots and the other empty-slot fills stay. After the Monday numbers page, each slot gets its own concept with the user (#30).

## D-73 · 2026-11-14 · A: what real people found when they tried the tool
- **The user (11-12):** "A için evet"; **11-14:** "A da bizim gerçekten deneme şansımız yok ama denenmiş olunmuş
  hallerini bulabilirmişiz, kullanıcı deneyimleri veya bunları denenmiş kurumlar veya platformlar".
- **Built:** src/experiences.py find_experiences(): before a tool Reel's script, Claude searches the web (WebSearch +
  WebFetch) for first-hand reports of trying THIS product (Product Hunt reviews / comments, Reddit, Hacker News, G2,
  app stores, independent reviewers); up to 3 findings, each with source, url, one Turkish sentence, tone. clean()
  drops the maker's own site, findings with prices (§1.1) and anything without a source. The tool Reel pipeline puts
  them in the tool data (fetcher.Tool.experiences, tool.json); the writer may lead with the most concrete one, always
  attributed ("Product Hunt'ta deneyenler ... diyor"), source in the caption, never "denedik" (we didn't try it); the
  editor checks attributed claims against them. Words only, never their images or videos (§1.9). Usage label
  "tool_experiences".
- **Guarded by:** tests/test_d73_deneyenler.py.

## D-74 · 2026-11-14 · A second source for tools: Hacker News Show HN
- **The user:** "A için konuşuyorum, başka kaynaklardan da baksan, tek bir kaynakta sürekli olmayabilir veya başka
  kaynaklarda daha iyi kaliteli içerik yakalarsın".
- **Why:** Product Hunt lists this week's launches; the D-73 dry run found no reports of people trying them.
- **Built:** src/fetcher.py fetch_show_hn(): Hacker News Show HN posts of the last 45 days with AI in the title, at
  least 40 points and 10 comments (people voted it up and talked about it), most discussed first, up to 4 next to
  Product Hunt's; Tool.source / Tool.discussion_url. The ranker sees the source; the experiences search starts from
  the Show HN thread (the maker's own comments are not experiences). Honest limit: Show HN is developer-heavy, so the
  ranker drops many of them as off-concept for our viewers.
- **Guarded by:** tests/test_d74_kaynaklar.py.

## D-75 · 2026-11-14 · More sources, no repeated story, not always the same brand
- **The user:** "diğer paylaşım saatleri içinde başka kaynaklardan da faydalan, bir de aynı haberin onaydan geçmesi
  veya aynı haberin başka yerde de bulup yayına onay çıkması konusunda da önlem al ... kaynak çoğalınca hep aynı
  isimlerin haberlerini yapmayalım ... Gemini benim için sorun değil ... hep Gemini olması kendimizi tekrara ve aynı
  şeyleri yayınlıyoruz gibi oluyor".
- **Cause found:** D-66 caught only identical titles: "Introducing Gemini 4 Hydrogen" passed (D-72 dry run) after
  "Gemini 4 Hydrogen: everyday coding ..." was queued. The ranker's "recent posts" came only from recorded metrics,
  so a story queued a day ahead (D-56) was invisible. 7 of 20 news feeds were Google's.
- **Built:** news_fetcher.same_story / seen_story (shared distinctive word, brands and filler words ignored), used by
  fetch_news and the guide sources; src/recent_posts.py keeps each publish day's ready posts with their brand family
  in state/recent_posts.json (daily.py records the queue) and reads this run's queue files; content_ranker counts
  them as recent (repeat check) and takes 3 points off per post of the same brand family in the last 3 days (max 9);
  one story per brand family a day. New company feeds (checked live): news Microsoft 365, Windows, Character.AI,
  Opera; guide Grammarly, Duolingo, Dropbox, Mozilla.
- **Guarded by:** tests/test_d75_cesitlilik.py.
## D-80 (2026-11-16): approved Reels are kept for good (COMMITMENTS #27)
- **The user (11-15):** "Evet" to keeping approved, unposted Reels permanently; 11-16: "Zaten gündüz daha neyi bekliyorsun sana başla demiştim".
- **Cause:** a run's archive expires in 2-3 days; on 11-14 the reserve's Skillbox and ElevenLabs Reels could no longer be voiced (#20 KAÇTI).
- **Built:** .github/keep_reels.sh: every Reel of a produce.yml run (production and dry runs) with a `_voice` kit is packed without its videos and uploaded to the release `kept-reels` (never expires, `--clobber`). voice.yml: when `gh run download` fails, it takes `keep-<reel>.tgz` from that release.
- **Guarded by:** tests/test_d80_kept_reels.py.

## D-81 (2026-11-16): batch 1 and D-80 on main
- **The user:** "tamam", after the daytime dry run 43879717666 (branch deneme1116) showed: two more OpenAI stories skipped and 18:00 going to Hugging Face, Hob from Show HN with two Hacker News users' reports attributed in its caption, and the three Reels' silent kits in release kept-reels.
- **On main:** D-73 (experiences), D-74 (Show HN), D-75 (repeats in other words, brand spread, 8 new feeds), D-80 (kept-reels). Batch 2 (D-76 news channels, KISA Reel, 18:00 guide carousel, #26) stays on branch deneyenler.
- **Guarded by:** tests/test_d73_deneyenler.py, test_d74_kaynaklar.py, test_d75_cesitlilik.py, test_d80_kept_reels.py.
## D-71 · 2026-11-14 · The KISA Reel (C), and A changed to other people's real tests
- **The user (11-12):** "C olsun onay veriyorum bunu da takip et yeni hangi reel olduğunu bil, takip etmesi kolay
  olsun bakalım tutacak mı". **11-14:** "bunlara zaten onay vermiştim kurmuş olman gerekiyordu" (C, D and A were
  approved on 11-12 and not built; Claude's failure, not the user's).
- **Built (C):** the second tool Reel of the day, the 11:45 one, is a KISA Reel: 10-12 s with ONE point (hook, one
  card, one product shot, the closing card, then the crow). src/script_writer.py: SHORT_ENV, SHORT_WORDS 14-18,
  SHORT_RULES, VideoScript.variant "kisa" (1 key point; point2 / point3 / why empty), reel_seconds() = 9.5-13.6 s
  for it. src/hyperframes_builder.py plan_short (unused scenes start after the end, so they never show or sound).
  daily.py produce_reel(short=True) for the noon Reel, the queue item carries "variant": "kisa", every queue
  listing prints [KISA]. The editor, the fixing agent and the length checks (daily, agent_tools, voice_kept) know it.
  schedule.json "short_reel": true switches it. Metrics rows of a KISA Reel carry "variant": "kisa"; after 7 KISA
  Reels Claude compares their reach / watch / sends with the normal Reels and shows the user.
- **A changed (user 11-14):** "A da bizim gerçekten deneme şansımız yok ama denenmiş olunmuş hallerini
  bulabilirmişiz, kullanıcı deneyimleri veya bunları denenmiş kurumlar veya platformlar". Not built yet: a tool Reel
  may carry what real users / reviewers found when they tried the tool, in our own words, with the source named,
  never their images or videos (§1.9) and never "denedik" (we didn't).
- **Guarded by:** tests/test_d71_kisa.py.

## D-72 · 2026-11-14 · The 18:00 guide carousel (D)
- **The user (11-12):** "D onay veriyorum olsun" (18:00 = a saveable guide carousel instead of news; D-31's guide
  carousel, never built until now).
- **Built:** schedule.json 18:00 slot `"concept": "guide"`. daily.py produce_guide_carousel(): the guide Reel's
  sources (guide_reel.fetch_guide: the companies' own pages, D-31/D-41), ranked by content_ranker "guide_carousel"
  (what a viewer would SAVE), at most 2 pages tried; the carousel builder's produce_news with concept guide writes it
  with news_writer.GUIDE_NOTE (a how-to cover, steps only from the company page, a "Kaydet" line, no model trial)
  into a `rehber-` folder; the editor is told it is a guide, not news. _carousel_for puts it on the 18:00 slot; if
  none is made, a news carousel fills 18:00 (never empty). The morning guide Reel is only ever a Reel (kind checked).
- **Guarded by:** tests/test_d72_rehber.py.

## D-76 · 2026-11-14 · Many news channels find the stories; the company's own page tells them
- **The user:** "deneme ne zaman, bir de senden kaynak çoğalt dediğim yine sadece bilindik isimleri takibe almışsın,
  bunun neresi çoklu kaynak" (D-75 had added only big companies' blogs), then, on the proposal: "Tamam da işte bir
  çok haber kanalı takip edilecek, ilgili haberin kaynağına gidip o şirketin kendi sayfasından, görsel olarak da
  uygun bulunmazsa da ilgili şirketin herhangi görselleri alınarak haber yapılacak".
- **Built:** news_sources.json "discovery_feeds": 15 channels checked live 11-14 (Techmeme, The Verge AI, TechCrunch AI,
  VentureBeat AI, Ars Technica AI, MIT Technology Review AI, Wired AI, Engadget, The Decoder, MarkTechPost, Google
  News AI, Reddit r/artificial, Webtekno, ShiftDelete, DonanımHaber). src/discovery.py discover(): their AI stories of
  the last 48 h, unused, one per story (counted by how many channels ran it). They are ranked with the companies' own
  blogs; before a found story is made, company_page() (Claude WebSearch + WebFetch, at most 4 a run) finds the
  company's own announcement page and checked_page() refuses news sites and pages that don't carry the story. The
  carousel is written ONLY from that page (§1.9 stays: no press-site photos). No own page = skipped. If the page has
  no picture, article_capture.company_cover() takes the same company's own share image from its home page, else the
  screenshot of its own page.
- **Guarded by:** tests/test_d76_kanallar.py; tests/conftest.py keeps every test offline (no channel, no Show HN).

## D-82 (2026-11-17): tool Reels from GitHub and the news channels (#26); batch 2 prepared (#29)
- **The user:** 11-14 "bütün o haber kaynaklarından beslensek", 11-15 "Reel kaynağı yapalım"; 11-16 "bunu unutmaman gerekiyor" (COMMITMENTS #32).
- **Built:** src/fetcher.py fetch_github(): AI projects created in the last 30 days with at least 300 stars (GitHub search, topics ai / llm / ai-agents), lists / courses / papers skipped, the project's own homepage else the repository; fetch_news_tools(): launch stories of the D-76 news channels, Claude names the product and its OWN page (never a news site), checked to load and name the product, at most 2 look-ups per run (usage label "tool_from_news"). Both join Product Hunt and Show HN; the ranker still decides. daily.py MONEY_TOPIC: the 18:00 guide carousel never picks a shopping / payment page (11-14 dry run: Edge shopping guide had prices on its cover).
- **Branch parti2:** D-71 KISA Reel, D-72 18:00 guide carousel, D-76 news channels, D-82. Main only after a daytime dry run and the user's "tamam".
- **Guarded by:** tests/test_d82_reel_kaynaklari.py, test_d71*, test_d72_rehber.py, test_d76_kanallar.py.

## D-83 (2026-11-17): batch 2 on main
- **The user:** "Tamam", after dry run 44045532487 (branch parti2): KISA Reel Link.bio approved at 11:45, 18:00 guide carousel (Gemini regional voices) approved, a news-channel story (Engadget) written from Apple's own page, GitHub and news-channel tool candidates found (the ranker put them OFF), checks green.
- **On main:** D-71 KISA Reel, D-72 18:00 guide carousel (+ no shopping / payment pages), D-76 news channels, D-82 tool Reels from GitHub and news (news look-ups once per run).
- **Open, not changed without the user:** when the first tool fails, a tool the ranker marked OFF can still be made (Hako, developer-only, was made at 20:30 in the dry run); this is older behaviour.

## D-84 (2026-11-19): spend the Claude limit where it makes posts (#14, #34)
- **The user:** "Bir şeyi kısma gerektiği gibi kullan yeter ki verimli ... açıkları sapta ... zayıf kalmış yerleri güçlendirelim"; Plan 5 (#14) approved 11-12.
- **Records:** tool_site_search was 34-45 % of production's Claude spend 11-12..11-18; on 11-19 the weekly limit answered and the run made 36 more failing calls, filed as off-concept; news tool look-ups ran 6 times instead of 2 (each Reel attempt is its own process).
- **Built:** fetcher: Product Hunt sites are no longer looked up for every listed product; main pipeline resolve_site() only for a candidate it tries (SITE_LOOKUPS = 4). fetch_news_tools keeps the day's answer in output/temp/news_tools.json. claude_usage notices the limit answer (output/temp/claude_limit.json); daily.py's retry loops stop (_claude_limit), a backup run after the reset makes the day; failures files it as claude_limit.
- **Evidence:** reel dry run 44518063776: 3 Reels approved, ~2 site searches. **Guarded by:** tests/test_d82_reel_kaynaklari.py, tests/test_claude_limit.py.

## D-85 (2026-11-21): carousels follow what the real pages do; no slot becomes a Reel; new look
- **The user:** "bir carusel saati reel çevirmek yok edinmiş olduğun bilgi ışığında bizde onların yaptıklarını yapalım birde tarzını değiştir neon yazı renkleri çok yapay görünüyor ... sana birkaç bilgi paylaşıcam incele ve vereceklerimden faydalan".
- **Source:** carousel research reports/karusel-arastirma-2026-11-21.html (COMMITMENTS #36): @jarrus.ai, @therundownai, @chatgptricks, @evrimagaci.
- **Decided:** the 12:30 and 18:00 carousel slots stay (D-40 unchanged). Carousels take the real pages' practice: topic = people and results before plain announcements; cover = one big picture + round logo badge + 3-line Turkish headline; at most ~35 words and a picture on every slide; video slides from the company's own demo; numbers / curiosity / gain in the headline; a comment question at the end. The neon text colours go; the new look waits for the material the user will share.
- **User 11-21 ("kapakta kişi geliştirici vs kullan ... müzik ekle kontrol et ekleniyor mu"):** a carousel cover MAY show a real person tied to the story (the developer, the company's CEO / team), taken from the company's or the maker's own page (rule 9 widened for covers only; still no press-site photos). Music: checked 11-21, neither Business Suite's composer (Edit photos has no audio) nor instagram.com's create flow offers music for a photo carousel; only the phone app does.
- **Built:** nothing yet. Branch, dry run, shown to the user before main.
- **11-21 later (the user):** the design skills must work inside the system; a design-detector finding (Impeccable detect + our own checks) sends the slide back to fixing ("Düzeltmeye geri gönder"), not just a warning. The four category looks (paper / pink paper / full picture + band / brand-colour poster) were rejected: "bunlar çok bilindik herkesin yaptığı ve üstelik yapay olduğu çok belli". Next looks come from KAVAR's own story (the crow that brings the news and collects shiny things).

## D-86 (2026-11-21): the carousel style is chosen per story (E / F / G)
- **The user:** "bu tarzları elimizdeki sisteme şöyle uyarlasak haberin içeriğine tarzına göre seçilse ... hangisi daha uygun başarılı bir çalışma yapacaksa o tarz seçilsin", then "Başla".
- **Styles** (mock https://claude.ai/artifact/HZG9AgpNxvookF2qikUAon): E = real screen + hand marks (Webtekno / chatgptricks idea), F = headline + witty kicker (The Economist idea), G = Kavar the crow explains, question headline (Kurzgesagt idea). The neon look goes (D-85).
- **Choice:** the writer picks per story with a reason (logged); hard rules: E needs a real screen picture, a weak picture leads to G; F's kicker is scored by the editor and falls back to a plain headline when weak.
- **Shared identity:** the KAVAR mark, one font pair, one accent, the same closing slide and the crow on every style.
- **Checks:** the design detector (Impeccable detect + our checks) sends a slide back to fixing (D-85).
- **Measure:** the style is written into the queue and every metrics row; after 2-3 weeks the numbers per style go to the user, who decides what to drop.
- **Built:** on branch `tarz`; round 2 test runs 44888894042 (E) / 44888896351 (F) / 44888898685 (G) / 44888901261 (auto, chose E): 0 layout problems, Impeccable check green; shown to the user (https://claude.ai/artifact/CPFJiH1kWihHKbHZ5iAngR), the user: "Tamam" -> merged to main 2026-11-21.
- **Guarded by:** tests/test_d86_styles.py; checks.yml job `design` (Impeccable detect on templates/carousel_v2).

## D-87 (2026-11-21): a tool the ranker marked OFF may still fill a Reel slot, and is measured
- **The user** (COMMITMENTS #33 part 1, kept for later on 11-17): "Yapılsın, ölçelim", after the explanation: when the
  first tool of a slot fails, the next attempt may use a tool the ranker marked OFF (developer-only, Mac-only ...),
  as the code already did since D-42; the editor gate still decides.
- **Evidence shown:** 11-21 production made Atticus (20:30) and Mailpipe (11:45, KISA) from OFF tools, both approved;
  Hako (11-19 20:31, OFF) reached 151, the best of 17-20 Nov (others 106-143).
- **Built:** main.py marks such a tool `ranker_off`; daily.py logs "ranker OFF tool queued" and writes
  `"ranker_off": true` into the queue item. After two weeks the numbers of OFF Reels vs ranker picks go to the user.
- **Guarded by:** tests/test_d87_ranker_off.py.

## D-88 (2026-11-21): one company may have a Reel and a carousel the same day, never two carousels
- **The user** (COMMITMENTS #33 part 2): asked whether the 07:30 guide Reel counts in the one-brand-a-day rule (D-75)
  (11-22 has a Gemini guide Reel at 07:30 and a Gemini guide carousel at 18:00): "Biri reel biri de carousel olursa
  sorun olmaz".
- **So:** a Reel and a carousel of the same company on one day is fine (as the code already allowed). Two carousels
  of one company are not: until now the 12:30 news carousel did not know the 18:00 guide carousel's company.
- **Built:** produce_guide_carousel returns its company; produce_news_items(count, taken) skips it ("skip (already a
  <company> story today)").
- **Guarded by:** tests/test_d87_ranker_off.py::test_news_skips_the_guide_carousels_company.

## D-89 (2026-11-23): the system learns from its own fixes; 12:30 and 18:00 stay carousels
- **The user** (after the Monday numbers page: carousels reach ~15, Reels 100-180): "o iki saati reel çevirmeyelim
  ... takipçi sayımız az ... bu işi ilerde kendi ürünümüz yapıp kullanıma açmayı amaçlıyoruz ... post yazma
  hazırlama sürecinde ... karşılaştığı sorunlar karşısında öğrenip sistemi geliştirdiğimiz için bize lazım";
  "bunu sistemine de öğretip o da öğrensin, aynı şeylerle karşılaştığında o da yapabilsin ... dürüstçe konuş".
  To the plan (carry the agent's notes into the rules now, let the system do it itself after every run, report it
  at every "yükle"): "Evet".
- **Honest check that led here:** rules/editor_lessons.md had 14 lessons (last hand lessons 10-18 and 11-14);
  knowledge/playbook.md last changed 11-08; state/agent_log.jsonl held 56 agent sessions with 53 lessons, none of
  them carried to any prompt since 11-08 (CLAUDE.md §1.2 asked Claude to do it every "yükle").
- **Built:** five lessons distilled by hand from the 56 sessions in rules/editor_lessons.md (picture before hook,
  pictures that are never proof, read every number in a picture, only the source's words and limits, drop a topic
  with no picture or no AI); LESSONS_MAX_CHARS 16000 -> 30000 so none fall out. src/learning.py: after every
  production run one Claude call (no tools) turns a cause seen in 2+ Reels that no lesson covers into a rule in
  state/learned_lessons.md (checked in code: real reels, one new, no prices, at most 3); skill_rules.editor_lessons()
  feeds it to the writers, editor, fixer and agent; `python daily.py learned` lists it for the "yükle" report.
  The carousel slots are not changed.
- **Guarded by:** tests/test_learning.py.

## D-90 (2026-11-23): the agent's repeated fixes are gates in code, not notes
- **The user** (to "a lesson didn't stop the picture-before-hook mistake; I'll look at the numbers and propose a root
  fix later"): "Önerini sonraya bırakmak ... en kalıcı doğru riski ortadan kaldırıp doğru şekilde çalışabilir yolu
  yap. Bir takım notlarla dikkat edilmesini beklemek büyük bir hata ... kodla ya da başka nasıl oluyorsa katmanlar
  oluştur ... sınır sistemleri ... gerçek bir şey yap".
- **Cause found:** the 07:30 guide Reel used the page's FIRST picture as proof without anyone looking at it
  (guide_reel._frames pictures[0]) and its writer never saw any picture; the tool Reel's writer saw one sentence
  about the proof as a soft request. Lessons in the prompt are read, not enforced.
- **Built (src/picture_gate.py):** (1) inspect: one look at every candidate picture -> kind, money, readable, what it
  shows; usable() in code: only output / product_ui / diagram / text_panel, readable, no money; (2) a guide topic
  with no usable picture is dropped before writing; a tool with no AI in its own words is skipped before writing;
  (3) the guide writer gets the usable pictures, numbered, proof first, and writes from picture 0; (4) after the hook
  judge, a separate call names the picture that proves the headline (the proof moves to it) and copies the source's
  words for every claim; code checks the quotes really are in the source, and refuses a month / weekday / year the
  source doesn't have; problems go back to the writer once, still failing = the topic is dropped before George, a
  render or the editor; #yapayzeka / #aitools are removed when the source never says AI; (5) agent_tools.render
  refuses a plan that puts a refused picture under the hook or in a shot. The tool Reel's proof choice also refuses
  video stills, faces, mascots, header / stock photos, blank shells and unreadable pages.
- **Guarded by:** tests/test_picture_gate.py (13 tests, each on a recorded case).

## D-91 (2026-11-27): the guide topics never run dry: help-center topics and one topic for both guide slots
- **The user** (to "the 07:30 guide Reel has had 0 topics for 3 mornings; (a) official help-center guide topics or
  (b) the same topic for the 07:30 Reel and the 18:00 carousel?"): "İkisi birlikte yapalım". Asked first: "red
  edilenleri araştır, düzeltilebilir mi bak, çözüm geliştir ve bunu da sisteme öğret".
- **Cause found (dry run 45954300422, `[pool]` lines):** 100 company posts, 0 fit; the best-scored were non-AI
  (Samsung beta, Firefox update). Every AI-feature post of Gemini / Search in 14 days was used: the 18:00 guide
  carousel (D-72, 11-12) and the guide Reel take from one pool, and a rejected guide try used its post up for good.
  Fit count: 8 (11-12) -> 0 (11-26, 11-27).
- **Built:** (a) news_sources.json "guide_pages": official help-center / docs pages of known AI products (D-31
  already names official docs as the source), each used once, offered to the ranker with the blog posts;
  (b) the 18:00 guide carousel first tries the topic of the morning's approved 07:30 guide Reel, then the pool;
  a rejected guide post gets one second chance from the next day (daily.second_chance).
- **Guarded by:** tests/test_daily.py (second chance, the carousel follows the morning Reel, help pages in the pool).

## D-92 (2026-11-27): an empty Reel slot takes an approved, never-posted Reel by itself
- **The user** (to "shall I voice the dry run's approved Mika Reel with George for the empty 20:30?"): "Bunu öyle
  sözle falan değil gerçek kodla davranışla yap".
- **Why:** 11-27 and 11-28 Claude filled empty Reel slots by hand from older runs' approved, unposted Reels (Figma,
  ElevenLabs, Astor from 11-25); the system itself never did, although every approved kit is kept for good (D-80,
  release kept-reels).
- **Built:** src/kept_reels.py + daily._fill_from_kept, the production run's last Reel step: kits of the last 4 days,
  newest first, never one taken (state/kept_used.json) or a tool already queued (state/recent_posts.json); a guide
  kit for the 07:30 guide slot, any kit for the others; voiced once with George (src/voice_kept.py checks), copied
  into today's folder without its _voice kit. A test run only logs which kit it would take (D-46).
- **Guarded by:** tests/test_kept_reels.py.
- **11-29 fix (11-28 production run 46102112300, 2 of 5 slots):** (1) the pre-production test test_d56 reached the
  real kept-Reel step, voiced the ChatGPT kit with George in the cloud (D-46 broken) and crashed; tests/conftest.py
  now stubs the kept-reels release, kept_reels.voice and the ElevenLabs call for every test; (2) Onset failed its
  checks after voicing and the step stopped ("no more tries") with 4 kits left, so 11:45 stayed empty: the next kit
  is tried (at most 4 voicings a run) and a failed kit is marked taken; (3) voice.yml now marks its kit taken
  (state/kept_used.json) and state/*.jsonl merge with union (two voice runs collided on claude_usage.jsonl).
  Guarded by: tests/test_kept_reels.py (fails-then-next on the real Onset case, tests never reach George).

## D-93 (2026-11-29): the guide pool beyond Google / OpenAI, and a picture chain when the company page has none
- **The user** asked (11-29): "rehber için reel ya da karusel fark etmeksizin neden sadece en bilindik o iki isimle
  besleniyor ya da direkt sayfasından kaynak olarak sabit kalıyor". Shown the three causes (5 help centres, 4 of them
  Google; the ranker's "known product" examples are only big tech, 11-28: ElevenLabs 0/15, Apple 0/5, GitHub 0/5
  fit; the help pages have no pictures, D-90 refuses them) and three fixes A / B / C. The user: "a b c", with C
  "biz denedik olmasın, kullanıcı tarafından denendi olsun ya da kullanıcılar tarafından denendi olsun"; to the
  three picture sources: "sunmuş olduğun seçeneklerin hepsi olsun, yani biri olmazsa bulunmazsa diğerine geçer".
- **A:** more products' official help / blog pages in the guide pool (each measured from the cloud first).
- **B:** the ranker's guide concept counts any AI product people in Turkey use, not only big tech; one company
  doesn't take the guide slots day after day.
- **C (picture chain, in this order, each tried only when the one before found nothing usable):** (1) the company's
  own page (as before); (2) a screen the system captures itself from the product's public page, labelled neutrally,
  never "denedik"; (3) real users' public screenshots, the source named on the picture and in the caption (the user's
  explicit exception to §1.9 for guide posts only); (4) real users' experiences in words (summarised, source named,
  as #15) on a text-led post (carousel style G).
- **Built:** src/help_centres.py (Google / Intercom / Zendesk link shapes; probe.yml measures every help centre from the
  cloud: Claude Help and Gamma Help joined, ElevenLabs / Midjourney / DeepL / Canva answer 403, Perplexity / Duolingo /
  Notion / Copilot give no links); content_ranker GUIDE_PRODUCTS (any AI product, never how famous) and a doubled
  brand penalty in the guide slots; src/guide_pictures.py + guide_reel.picture_chain (07:30) and
  carousel._guide_picture_chain (18:00): company page -> our own capture of the product's public page -> users' public
  screenshots (source stamped on the picture, credit line in the caption) -> users' words + the product's name / logo
  (D-77 brand); the writer is told never to say we tried it; article_capture reads a refused page with a plain
  request when the reader fails (help.openai.com, 11-28).
- **Guarded by:** tests/test_d93_guide_chain.py (12 tests on the 11-28 cases).

## D-94 (2026-11-29): many more AI tools and projects, and pictures for every post that has none of its own
- **The user** (11-29, after D-93): "bir sürü AI araçları var, sen sadece birkaç tanesini takibe alıyorsun, üstelik
  sürekli yeni AI projeleri, yeni AI piyasaya sunuluyor, niş konularda veya özel alanlarda olsun ortaya çıkıyor;
  kendilerinin bizzat görselleri yoksa hazır görsel alırız ya da bir yerden görsel oluştursun, alakalı olacak veya
  anlattığın konu içeriğine uygun görseller yapıp hem karusellerde hem de Reel'de kullanılır; bu konuyu sadece
  rehber konsepti için demiyorum".
- **Why (records):** tool candidates come from Product Hunt, Show HN (4), GitHub search and news; 11-28 production lost
  ChickyTutor ("no clean proof image"), snibl ("no product screens") and Woomool before writing, and every guide topic
  for "no usable picture" (D-93).
- **Plan:** (1) more tool / project sources, each measured from the cloud first (probe.yml); (2) one picture chain for
  every producer (tool Reel, news carousel, guide Reel / carousel): own pictures -> App Store / own capture -> users'
  public screenshots (D-93) -> ready pictures with a free licence (source and licence named) -> pictures made for the
  post (our own designed cards from the content, or a free AI image route), always labelled as illustrative and never
  presented as the product's real screen; (3) shown to the user on a dry run before main.
- **Picture order (the user, 11-29, after seeing the same three topics made with every route, probe 46201532906, one
  by one):** "flux, Claude çizimi, kendi modelimiz, hazır görsel, sonrası kafana göre" -> src/made_pictures.py ROUTES:
  FLUX.1-schnell official Space (5 s), Claude's SVG drawing (~23 s), SD-Turbo on the runner CPU (~20 s), Openverse
  free-licence photo (photographer + licence on it), then SD 3.5 Space, Pollinations (402 on 2 of 3). No account, no key.
- **Changes D-38's "no product screen = skipped":** the tool Reel now makes a picture first and is skipped
  only when no route gives one (still before a script or a voice).
- **Built:** sources: Product Hunt AI feed (interleaved with the front page), Hugging Face trending Spaces (no face
  swap / nsfw) in src/fetcher.py; src/made_pictures.py (picture_gate refuses logos / money, 'Temsili görsel' on a strip
  under the picture, proof_kind 'illustration'); wired into the tool Reel, guide_reel.picture_chain (after users'
  screenshots, before the logo) and the carousel picture chain (every carousel with no picture); the Reel and carousel
  editors never reject an illustration for not being the real screen, still for logos, fake text, faces, prices or
  being called real.
- **Guarded by:** tests/test_d94_sources.py, tests/test_d94_made_pictures.py, tests/test_product_images.py (updated to
  the user's change), tests/conftest.py (no test makes a picture or asks the network for one).

## D-94 (#52) idea before drawing — 2026-12-05 00:30 TRT (branch rehber-kaynak)
- The user (11-29): "sadece okuyucuya yada izleyiciye konuyu yada markanın işleyişini kafasında canlanması içindir birebir
  gerçekliği göstermek için değil ... gerçek örnekler inceleyip ... nasıl yapılır öğrenirsin"; 12-04 night: "başla".
- Studied: editorial illustrators find the idea first (list the words around the story's point, one simple metaphor,
  simple composition); Better Images of AI (no white robots, glowing brains, falling code; show people and the real
  task); BFL's FLUX guide (subject first, one fixed style block at the end holds a series, hex colours hold a palette).
- Built: `made_pictures.brief` (Claude as art director: one idea + an English scene, clichés refused) before every
  drawing route; one KAVAR series style (paper #f7f7f5, ink #17130f, accent #ff6b3d); the callers pass the story's
  summary. The free-photo route still searches the topic's words. Tests: tests/test_d94_made_pictures.py (#52 part).
- Evidence step: probe.yml images=brief (scripts/brief_compare.py), old vs new sheet shown to the user before main.

## Kaggle GPU for made pictures (#52) — 2026-12-05 ~15:00 TRT
- The user: "başka bir yer bul görsel kotası bukadar sınırlı olmsı sıkıntılı bunun yerine kaggle denesen".
- Record: probes 47495158317 (0 of 10) and 47510365244 (3 of 10) stopped on the free HF ZeroGPU quota. The repo has no
  HF_TOKEN secret at all (gh secret list, 12-05), so every FLUX call runs as an anonymous visitor, production too.
- Built on rehber-kaynak: `src/kaggle_draw.py` pushes `scripts/kaggle_flux/draw.py` as a private Kaggle GPU kernel
  (T4, internet on) with the prompts filled in; one run draws the whole batch with FLUX.1-schnell (T5 on CPU fp32,
  transformer 4-bit nf4 fp16 on the GPU, 4 steps, 896x1120), the cloud job waits for it and downloads <key>.png.
  Needs GitHub secrets KAGGLE_USERNAME / KAGGLE_KEY (the user's Kaggle account, phone-verified for GPU).
  probe.yml images=kaggle runs the #52 old-vs-idea-first sheet this way.
- Not in production yet: first a probe must show the pictures; then production gets one batch per day.
- Tests: tests/test_kaggle_draw.py (kernel filled and valid, private + GPU, status words, nothing faked without keys).

## #60 made pictures only as the last step, a picture per sentence — 2026-12-05 21:20 TRT (branch rehber-kaynak)
- The user (12-05): "konuyla o sürede adı geçen birşeyi ... görseller üretip koymalısın", "onay veriyorum"; then
  "reelde ve carouselde sadece eğer konu bulunupta uygun görsel bulunmadığı zaman bu yöntem devreye girecekti normal
  sistemi bozma"; after reviewing why D-94 began (posts lost for having no picture): "doğru olan şekilde yap".
- Built: Cloudflare Workers AI FLUX first in made_pictures.ROUTES (probe 47533414296: 5/5, 3-5 s). Only when the
  chain found no real picture (guide Reel step "made", tool Reel proof_kind "illustration", carousel article
  proof_kind "illustration"): the hook, point1 and point2 of a Reel and each news slide with no picture get the
  picture of what they say (made_pictures.for_lines / reel_lines / place_reel, carousel._slide_pictures). A post with
  its own pictures is untouched. produce.yml / news-test.yml pass CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN.
- Tests: tests/test_d94_made_pictures.py (#60 part: order, per sentence, a story with its own pictures left alone).
- 12-05 23:00, the user after dry run 47553268960: "etiketi kaldırılmış şekilde düzeltilmiş halde ilerde de böyle olacak
  şekilde ... sistemin kodlaması davranışını işleyişini inceleyerek". Built: a Reel whose pictures were made carries
  capture "made" (kept in capture.json, so the fixer, the voiced render and voice.yml keep it); the builder passes it
  and the template hides the "KAYNAK <site>" tags on / under the pictures. Found while tracing every path: the voiced
  render (daily._keep_for_voice) copies only proof / screenshot / fullpage, and the tool Reel's screenshot / fullpage
  were the site's refused capture, so shot1 / shot2 would have shown it; place_reel now points them at the made
  shots (the topic picture alone when the sentences got none). The carousel already credits a made figure as
  "Temsili görsel" (no site name); its article.json is rewritten with the slide pictures for later fixes.
  Tests: tests/test_d94_made_pictures.py (place_reel keys, no tag in the Reel).

## #60 watch: made pictures are recorded, not acted on — 2026-12-06 00:20 TRT (branch rehber-kaynak)
- The user (12-06): "bilmeden kod yazıp ... bilmeden birşeyleri bozmayalım ama bu durumu takip eden sisteme bir kodlama
  yapabilirsin sadece bilgi versin ki böyle bir durum olduğunda ... sistemin nasıl davranış gösterdiğini görüp ...
  varsayım yapmadan üzerine konuşuruz"; "bu izleyici unutmasın ... sen de atlama ... ertelersem sen özellikle bana
  hatırlat".
- Built: src/made_watch.py (state/made_watch.jsonl): start (why no real picture), drawn (wanted / made / every route's
  result and time), verdict (the editor), crash (the error) for the tool Reel, guide Reel, news / guide carousel; the
  daily log keeps the "[made-watch]" lines; the production log, every `daily.py fetch` and `daily.py made` print it.
  It never catches, blocks or retries; a failed write is ignored. CLAUDE.md §2 step 4: report it at every "yükle".
- Label run 47568194276: the made pictures carry no "KAYNAK" tag (seen); both rejections were the words (guide_url
  named the product "support.google.com"; the US-only limit not in the hook), not the pictures.
- Tests: tests/test_made_watch.py, tests/conftest.py (the real watch file is never written by a test).
