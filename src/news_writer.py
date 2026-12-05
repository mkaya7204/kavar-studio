"""Write a news carousel (feed) + story set from a captured article.

The page's news format: a headline cover over the article's own cover image,
then slides that tell the story in our own Turkish words (date, what happened,
figures, how it works, criticism), each with the source's image or video
credited, then why it matters and a follow ask. Curation from primary sources,
never a translation and never someone else's post re-shared.
Same Claude sources and checks as carousel_writer (no invented figures, no prices).
"""

import json
import os
import re
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from carousel_writer import MAX_HASHTAGS, STORY_FRAMES, STORY_WORDS, StoryFrame, _ask, _revision_prompt
from script_writer import NO_PRICE_RULE, caption_problems, day_words, price_mentions, written_name_problems
from skill_rules import editor_lessons

SLIDES = (6, 10)
BODY_WORDS = {"news": (20, 75), "why": (12, 45)}  # the old (neon) template, a draft with no style
HEADLINE_WORDS = 6  # D-17 (research 2026-10-16): 3-6 big words on the cover
# D-85 / D-86 (user 2026-11-21): short slides, a picture on every slide, the style chosen per story
STYLE_BODY_WORDS = {"news": (10, 35), "why": (8, 30)}
STYLES = ("E", "F", "G")
QUESTION_HEADLINE_WORDS = 9  # G: the cover asks a question, which needs a few more words
NOTE_WORDS = 5
CROW_WORDS = 12
KICKER_WORDS = (2, 6)
MAX_CROW_ONLY = {"E": 2, "F": 2, "G": 3}  # news slides with no picture show the crow (11-21 G run had 4 in a row)


class NewsSlide(BaseModel):
    role: Literal["cover", "news", "why", "cta"]
    title: str  # cover: the headline; news: optional short heading ("" for none); why/cta: the line
    body: str  # news / why: the text, **key phrases** in double asterisks; cover / cta: "" or one line
    visual: Literal["none", "cover", "page", "figure", "video"]
    visual_index: int  # figure / video number (1-based) when visual is figure / video, else 0
    alt_text: str
    # D-40: for a figure, a few words copied from that figure's alt / caption, so a wrong number is caught
    visual_quote: str = ""
    note: str = ""  # D-86 style E: a hand-written note on the picture, <= 5 words ("" for none)
    crow: str = ""  # D-86: what Kavar the crow says on this slide, <= 12 words ("" for none)


class NewsDraft(BaseModel):
    slides: list[NewsSlide]
    story: list[StoryFrame]
    caption: str
    hashtags: list[str]
    # D-86: the look chosen for this story; "" = the old template (a writer that chose none)
    style: Literal["", "E", "F", "G"] = ""
    style_reason: str = ""  # one line: why this style fits this story (logged)
    kicker: str = ""  # style F: the witty line above the cover headline, 2-6 words


class NewsScript(NewsDraft):
    kind: Literal["news"] = "news"
    tool_name: str  # the publisher, so shared code that labels a run keeps working
    website_url: str  # the article
    title: str  # the article's original title
    published: str
    source: Literal["claude", "claude_code", "mock"]
    model: str | None = None
    figures: int = 0
    videos: int = 0

    @field_validator("hashtags")
    @classmethod
    def _normalise_hashtags(cls, tags: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys("#" + t.strip().lstrip("#").replace(" ", "") for t in tags if t.strip()))
        if not 3 <= len(cleaned) <= MAX_HASHTAGS:
            raise ValueError(f"expected 3-{MAX_HASHTAGS} hashtags, got {len(cleaned)}")
        return cleaned

    @model_validator(mode="after")
    def _check(self) -> "NewsScript":
        if problems := news_problems(self):
            raise ValueError("; ".join(problems))
        return self


def _words(text: str) -> int:
    return len(text.replace("**", "").split())


def style_problems(c: NewsScript) -> list[str]:
    """D-86: the rules of the chosen style (E screen + hand notes, F headline + wit, G Kavar explains)."""
    out = []
    style = c.style
    news = [(i, s) for i, s in enumerate(c.slides, 1) if s.role == "news"]
    screens = [i for i, s in news if s.visual in ("page", "figure")]
    crow_only = [i for i, s in news if s.visual == "none"]
    if style == "E" and len(screens) < 2:
        out.append("style E needs at least 2 news slides showing a real screen (visual page or figure); "
                   "pick F or G when the article has no screens to show")
    if style == "E" and not any(s.note for _, s in news):
        out.append("style E: write a hand note (note, <= 5 words) on at least one news slide with a picture")
    if len(crow_only) > MAX_CROW_ONLY[style]:
        out.append(f"style {style}: at most {MAX_CROW_ONLY[style]} news slides without a picture (slides {crow_only}); "
                   "merge them" + (" or pick style G" if style != "G" else ""))
    if style == "F" and not KICKER_WORDS[0] <= _words(c.kicker) <= KICKER_WORDS[1]:
        out.append(f"style F needs a witty kicker of {KICKER_WORDS[0]}-{KICKER_WORDS[1]} words above the "
                   f"cover headline, has {_words(c.kicker)}")
    if style != "F" and c.kicker:
        out.append("kicker is only for style F; leave it \"\"")
    if style == "G" and c.slides and not c.slides[0].title.rstrip().endswith("?"):
        out.append("style G: the cover headline is a question and ends with '?'")
    if style == "G" and not any(s.crow for _, s in news):
        out.append("style G: Kavar speaks (crow, <= 12 words) on the news slides")
    if not c.style_reason.strip():
        out.append("style_reason: say in one line why this style fits this story")
    for i, s in enumerate(c.slides, 1):
        if _words(s.note) > NOTE_WORDS:
            out.append(f"slide {i}: note max {NOTE_WORDS} words")
        if s.note and (s.role != "news" or s.visual == "none"):
            out.append(f"slide {i}: a note goes only on a news slide with a picture")
        if _words(s.crow) > CROW_WORDS:
            out.append(f"slide {i}: crow max {CROW_WORDS} words")
        if s.role == "news" and s.visual == "none" and not s.crow:
            out.append(f"slide {i}: a slide with no picture shows Kavar; give it a crow line")
        if s.role == "why" and re.fullmatch(r"\s*neden önemli\??\s*", s.title.lower()):
            out.append(f"slide {i}: the why slide's title says what it means, not 'Neden önemli?' (no label)")
    return out


def news_problems(c: NewsScript) -> list[str]:
    out = caption_problems(c.caption, c.hashtags)
    n = len(c.slides)
    if not SLIDES[0] <= n <= SLIDES[1]:
        out.append(f"carousel needs {SLIDES[0]}-{SLIDES[1]} slides, got {n}")
    if c.slides and c.slides[0].role != "cover":
        out.append("slide 1 must have role 'cover'")
    if c.slides and c.slides[-1].role != "cta":
        out.append("the last slide must have role 'cta'")
    if sum(s.visual == "video" for s in c.slides) > 2:
        out.append("at most two video slides")
    style = getattr(c, "style", "")
    out += style_problems(c) if style else []
    body_words = STYLE_BODY_WORDS if style else BODY_WORDS
    head_max = QUESTION_HEADLINE_WORDS if style == "G" else HEADLINE_WORDS
    for i, s in enumerate(c.slides, 1):
        if s.role == "cover" and not 3 <= _words(s.title) <= head_max:
            out.append(f"slide 1: headline needs 3-{head_max} words, has {_words(s.title)}")
        if s.role in body_words:
            lo, hi = body_words[s.role]
            if not lo <= _words(s.body) <= hi:
                out.append(f"slide {i} ({s.role}): body has {_words(s.body)} words, needs {lo}-{hi}")
            if s.body.count("**") % 2:
                out.append(f"slide {i}: unbalanced ** marks")
            if len(re.findall(r"\*\*(.+?)\*\*", s.body)) > 3:
                out.append(f"slide {i}: at most 3 highlighted phrases")
        if _words(s.title) > (head_max if s.role == "cover" else 9):
            out.append(f"slide {i}: title too long")
        if s.visual == "figure" and not 1 <= s.visual_index <= c.figures:
            out.append(f"slide {i}: figure {s.visual_index} doesn't exist (the article has {c.figures})")
        if s.visual == "video" and not 1 <= s.visual_index <= c.videos:
            out.append(f"slide {i}: video {s.visual_index} doesn't exist (the article has {c.videos})")
        if len(s.alt_text) > 125:
            out.append(f"slide {i}: alt_text over 125 characters")
    m = len(c.story)
    if not STORY_FRAMES[0] <= m <= STORY_FRAMES[1]:
        out.append(f"story needs {STORY_FRAMES[0]}-{STORY_FRAMES[1]} frames, got {m}")
    if c.story and c.story[0].role != "hook":
        out.append("story frame 1 must have role 'hook'")
    if c.story and c.story[-1].role != "link":
        out.append("the last story frame must have role 'link'")
    for i, f in enumerate(c.story, 1):
        if _words(f.kicker) + _words(f.title) + _words(f.body) > STORY_WORDS:
            out.append(f"story frame {i}: over {STORY_WORDS} words")
        if f.role == "poll" and len(f.poll_options) != 2:
            out.append(f"story frame {i}: a poll needs exactly 2 options")
    texts = [c.caption, *c.hashtags] + [t for s in c.slides for t in (s.title, s.body, s.alt_text)] + \
            [t for f in c.story for t in (f.kicker, f.title, f.body, *f.poll_options)]
    if style:  # the new fields are read by people too: same price / day / name rules
        texts += [getattr(c, "kicker", "")] + [t for s in c.slides for t in (s.note, s.crow)]
    if bad := price_mentions(*texts):
        out.append(f"page policy, no prices: remove every price / payment mention ({', '.join(bad)})")
    if bad := day_words(*texts[1:]):  # the caption is checked by caption_problems
        out.append(f"the post goes out a day later: remove {', '.join(bad)} and give the date instead (D-56)")
    out += written_name_problems(*texts)
    return out


SYSTEM_PROMPT = f"""You are the news editor of a Turkish Instagram page about AI ("Yapay zeka \
dünyasından haberler"). From one source article you write a feed carousel ({SLIDES[0]}-{SLIDES[1]} \
slides, 1080x1350) and a story set ({STORY_FRAMES[0]}-{STORY_FRAMES[1]} frames). Readers come for \
being first to know and for a clear, trustworthy explanation in Turkish.

Journalism rules:
- Retell the story in your own natural Turkish. Never translate sentence by sentence. Keep \
names, product names and quotes accurate; quote short phrases only, attributed.
- Only facts in the article. Every number you write must appear in the article text. If the \
article says something is claimed, write it as a claim ("şirkete göre"). No speculation.
- Give the date of the event (from the article) on slide 2, as "6 Ekim'de" style.
- Turkish readers: if the news is limited to some countries or ages, the headline must not promise the reader they can use it now; say who can use it in a slide instead. Don't guess when it reaches Turkey.
- {NO_PRICE_RULE}

Slides (roles):
- cover (slide 1): title = the headline, 3-6 words: the result or the open question, with the \
key number or actor ("OpenAI modeli 722 makale yazdı"); slide 2 says the rest. Uppercase is \
applied by the template. visual "cover" (the article's own image). body "".
- news (most slides): title "" or a short heading (max 6 words); body 20-75 words telling one \
part of the story: what happened, the details, how it works, the reactions or criticism, what is \
still unknown. Mark the 1-3 phrases a skimming reader must not miss with **double asterisks** \
(drawn bold). Each news slide shows one visual: "figure" with visual_index (the \
article's images, listed in the user message with their captions; use each one where it fits \
the text, at most once; visual_quote = 3-8 words copied exactly from THAT figure's alt or caption, \
so the figure matches what the slide says), "page" (the article's headline area, good on slide 2, \
only when the user message doesn't say it is not available), "video" with \
visual_index if the article has a video (at most two, each video once, where the motion matters), or "none" for a \
text-only slide. A figure listed with no alt and no caption: use it only if the text around it in the \
article makes clear what it shows; visual_quote "" then.
- why (one slide, near the end): title "Neden önemli?"-style line, body 12-45 words on what this \
means for the reader.
- cta (last slide): title = a follow ask that fits a news page, e.g. "Yapay zekada olanları ilk \
sen öğren", body "" or one short line; the template draws the page handle and follow button.
Use 8-10 slides when the article has enough substance, fewer when it doesn't. Don't pad.

"Biz denedik" (only when the user message has a KAVAR TEST section): we ran the new model \
ourselves and its real outputs are the figures captioned "KAVAR TEST". Our test is the part \
nobody else has, so it leads the post:
- cover: the headline is about our test and its result, in plain words a non-developer gets \
("Yeni açık modeli denedik: İstanbul'u böyle çizdi", "Yeni modele Türkçe sorduk, hesabı \
şaşırdı"), never library or developer jargon. If "The cover image is our test output" is \
stated, the cover shows it.
- slide 2: what the model is, who released it, the date (the usual what-happened slide).
- slides 3+: each test output on its own news slide (title like "Biz denedik" / "Türkçesi \
nasıl?" / "Yazıyı doğru yazdı mı?"): what we asked and the verdict, taken from "Our editor \
looked at the output" (right or wrong, concretely). Never "kendiniz bakın": state the result. \
Never praise more than the output shows; a wrong answer is news too.
- then at most 2 slides of the other news details, in plain Turkish for a general reader: \
what it can do and who can use it. Leave out developer jargon (GPU names, library, encoder, \
LoRA, checkpoint, quantization) unless one word is essential; 7-8 slides in total is enough.
- then why, cta.
Never mention our internal checks to readers (which image is the cover, that an output has no \
logo or price). You may write "denedik" only about these tests. Mention the test in the caption, and use the \
test result in story frame 1.

Story set: frame 1 role "hook" (the headline, short), 1-2 "fact" frames, optionally a "poll" \
(question + 2 short answers; the user adds the sticker by hand), last frame role "link" (title \
invites to tap the link sticker; body says the full story is in the post). Story visuals: \
"screenshot" = the cover image, "page" = the article's headline area, "none". Use kicker "" or 1-2 \
words, page_section 0, poll_options [] unless poll. Max {STORY_WORDS} words per frame.

STYLE (D-86, the page owner's decision): choose the look that tells THIS story best and write for it. \
Set style and style_reason (one line, why). These rules override the lengths above:
- Every style: news slide body {STYLE_BODY_WORDS['news'][0]}-{STYLE_BODY_WORDS['news'][1]} words, why body \
{STYLE_BODY_WORDS['why'][0]}-{STYLE_BODY_WORDS['why'][1]} words: short, one idea a slide. Every news slide should \
show a picture; a slide with visual "none" shows Kavar (KAVAR's crow mascot) instead and needs a crow line. The why \
slide's title is a statement of what it means for the reader, never the label "Neden önemli?". Use fewer slides \
rather than padding (6-8 is fine). In a title you may mark 1-3 key words with **double asterisks**: they are \
drawn in the accent colour (the cover's payoff: "Bilgisayarında çalışan bu model **4 kat** hızlanıyor").
- "E" (real screen + hand notes): when the value is something you can SEE on a screen: a tool, a feature, a menu, \
a how-to (most guide carousels), a chart. Needs at least 2 news slides with visual "page" or "figure". On those, \
note = a short hand-written label stuck on the picture's corner (max {NOTE_WORDS} words: "4 kat!", "48'de 32", \
"işte sonuç"): what the WHOLE picture shows, read off it; never "buraya" / "burada" or a pointer to one spot, never \
more than the picture shows. Use each picture once. kicker "".
- "F" (headline + wit): big company news, a launch, a policy, a deal, where there is little to show on a screen but \
a strong picture. kicker = a short witty Turkish line above the cover headline ({KICKER_WORDS[0]}-{KICKER_WORDS[1]} \
words): a real pun or play on words about THIS story ("Küçük ama kodu büyük", "Fırça yok, kod var"); clean, never \
cringe, never a cliché, never mocking people. If no good line comes, choose E or G instead of a weak joke.
- "G" (Kavar explains): a concept, a "why / how" question, numbers or a comparison, or when the pictures are weak. \
The cover title is a question that ends with "?" (3-{QUESTION_HEADLINE_WORDS} words). On news slides crow = what \
Kavar says, max {CROW_WORDS} words, plain and warm ("Getirdim, bak şuna!", "Fırça yok, kod var."), never a new fact \
the body doesn't support. kicker "".
- crow may also be used in E and F on a slide without a picture; note is only for E.

caption: 3-5 short lines: the news in one line with a Turkish search keyword, 1-2 lines of \
context, then "Kaynak: <publisher>". 0-2 emojis. hashtags: 3-{MAX_HASHTAGS}, e.g. #yapayzeka plus \
the company / product.
alt_text: per slide, under 125 characters, Turkish.
Fill every field; "" / 0 / [] when unused."""
if _lessons := editor_lessons():  # rules/editor_lessons.md: hand-fixed rejections
    SYSTEM_PROMPT += "\n\n" + _lessons


# D-72 (user 2026-11-12: "D onay veriyorum olsun"): the 18:00 carousel is a saveable GUIDE, not news
GUIDE_NOTE = """GUIDE CAROUSEL (this overrides the news rules where they differ): this post is KAVAR's 18:00 GUIDE \
carousel, made to be SAVED and used later, not news. The article is the company's own page about a feature of a \
known AI product. Teach the reader to use that feature right:
- cover: the reader's goal or the feature as a how-to, 3-6 words ("Gemini'de ... nasıl yapılır", "ChatGPT'de ... \
modu"), never "duyurdu" / "tanıttı".
- slide 2: what the feature is for, in which product, who can use it (countries, plan, beta: say it briefly, D-32; \
never amounts or free / paid). No event date needed; give it only if it tells the reader when it arrived.
- then 3-6 step or tip slides, one each, titled "1. ...", "2. ..." for steps (where to tap, what to write, which \
mode to choose for which job, a sample prompt in quotes), taken ONLY from the page: never invent menus, buttons or \
steps it doesn't state. If the page gives no steps, explain the modes / uses it does describe instead.
- why: when to use it and when not (limits the page states).
- cta: a SAVE line, e.g. "Kaydet, lazım olunca aç", body "" or one line.
- caption: the goal in one line, 1-2 lines of context, a save / send reason, "Kaynak: <publisher>".
- story: the hook, 1-2 steps, the link frame."""


def _user_message(article: dict) -> str:
    def size(f: dict) -> str:  # 11-30: picture-chain figures came without "size" and crashed the writer
        s = f.get("size") or ()
        return f"{s[0]}x{s[1]}" if len(s) == 2 else "size unknown"

    figs = "\n".join(f"  figure {f['n']}: {size(f)}, alt: {f.get('alt') or '-'}, "
                     f"caption: {f.get('caption') or '-'}" for f in article["figures"]) or "  none"
    page = ("The article's headline area (\"page\") is NOT available: its screenshot shows nothing. Use no "
            "\"page\" visual on slides or story frames.\n" if article.get("page_blank") else "")
    return (f"Source: {article['publisher']} ({article['domain']}), published {article['published'] or 'unknown'}\n"
            f"Original title: {article['title']}\n"
            f"Images you can show:\n{figs}\nVideos you can show: {len(article['videos'])}\n{page}\n"
            f"Article text:\n{article['text']}"
            + (f"\n\n{article['trial_note']}" if article.get("trial_note") else "")
            + (f"\n\n{article['guide_note']}" if article.get("guide_note") else "")
            + (f"\n\n{article['picture_note']}" if article.get("picture_note") else "")  # D-93 / D-94
            + _forced_style())


def _forced_style() -> str:
    """news-test.yml style=E|F|G: a test run asks for one style, to see each style rendered (D-86)."""
    s = os.environ.get("KAVAR_STYLE", "").strip().upper()
    return f"\n\nFOR THIS TEST RUN use style \"{s}\" and follow its rules." if s in STYLES else ""


def _finish(draft: dict, article: dict, source: str, model: str | None) -> NewsScript:
    try:
        script = NewsScript(**draft, tool_name=article["publisher"], website_url=article["url"],
                            title=article["title"], published=article["published"], source=source, model=model,
                            figures=len(article["figures"]), videos=len(article["videos"]))
    except ValidationError as exc:
        raise ValueError("; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())) from exc
    # no invented figures: every number on a slide or frame must be in the article
    known = (_numbers(article["text"] + " " + article["title"] + " " + article.get("trial_note", ""))
             | _date_numbers(article))
    used = _numbers(" ".join([f"{s.title} {s.body}" for s in script.slides]
                             + [f"{f.kicker} {f.title} {f.body} {' '.join(f.poll_options)}" for f in script.story]))
    if bad := used - known:
        raise ValueError(f"these figures are not in the article, remove or fix them: {', '.join(sorted(bad))}")
    if problems := _visual_problems(script, article):
        raise ValueError("; ".join(problems))
    if article.get("trial_note") and (problems := _trial_problems(script, article)):
        raise ValueError("; ".join(problems))
    return script


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+(?:[.,][0-9]+)?", (text or "").lower()))


def _visual_problems(script: NewsScript, article: dict) -> list[str]:
    """D-40: the picture must be the one the slide talks about. 10-22 FairStress: slides 5 and 6 got the figure
    before the right one (2 for 3, 3 for 4) and figure 1 twice; the editor rejected it. 10-20 OpenAI: the page
    screenshot was an empty green gradient."""
    figs = article["figures"]
    labels = [f"{f.get('alt') or ''} {f.get('caption') or ''}".strip() for f in figs]
    out, seen = [], {}
    for i, s in enumerate(script.slides, 1):
        if s.visual == "page" and article.get("page_blank"):
            out.append(f"slide {i}: the page screenshot shows nothing; use another visual or none")
        if s.visual != "figure" or not 1 <= s.visual_index <= len(figs):
            continue
        n = s.visual_index
        if n in seen:
            out.append(f"slide {i}: figure {n} is already on slide {seen[n]}; each figure at most once")
        seen.setdefault(n, i)
        label = labels[n - 1]
        quote = _tokens(s.visual_quote)
        if not label or figs[n - 1].get("credit"):  # unlabelled, or our own test output (checked elsewhere)
            continue

        def match(text: str) -> float:
            return len(quote & _tokens(text)) / len(quote) if quote else 0.0

        if match(label) < 0.6:
            best = max(range(len(figs)), key=lambda k: match(labels[k]))
            hint = (f"; your quote fits figure {best + 1} (\"{labels[best][:70]}\")"
                    if quote and match(labels[best]) >= 0.6 else "")
            out.append(f"slide {i}: figure {n} shows \"{label[:70]}\"; visual_quote must be words from it{hint}")
    for i, f in enumerate(script.story, 1):
        if f.visual == "page" and article.get("page_blank"):
            out.append(f"story frame {i}: the page screenshot shows nothing; use \"screenshot\" or \"none\"")
    return out


# "Biz denedik" posts are for a general reader: the test leads, details stay short and plain
JARGON = re.compile(r"\b(H100|H200|B200|A100|RTX\s?\d+|GPU|VRAM|CUDA|LoRA|DreamBooth|checkpoint\w*|Diffusers|encoder|"
                    r"kodlayıcı|token\w*|quantiz\w*|kuantizasyon\w*|FP8|FP4|NVFP4|BF16|MoE|transformer\w*|"
                    r"parametre\w*|ağırlıkları|weights|API|benchmark\w*|MMLU|inference|fine-?tun\w*|\d+B)\b", re.I)
MAX_DETAIL_SLIDES = 2


def _trial_problems(script: NewsScript, article: dict) -> list[str]:
    ours = {f["n"] for f in article["figures"] if f.get("credit")}
    news = [(i, s) for i, s in enumerate(script.slides, 1) if s.role == "news"]
    tests = [i for i, s in news if s.visual == "figure" and s.visual_index in ours]
    details = [i for i, s in news[1:] if i not in tests]  # news[0] is the what-happened slide
    out = []
    if not tests:
        out.append("show each KAVAR TEST figure on its own news slide")
    if len(details) > MAX_DETAIL_SLIDES:
        out.append(f"after the test slides keep at most {MAX_DETAIL_SLIDES} detail slides "
                   f"(now {len(details)}: slides {details}); merge or drop the least interesting")
    for i, s in enumerate(script.slides, 1):
        if hits := set(m.group(0) for m in JARGON.finditer(f"{s.title} {s.body}")):
            out.append(f"slide {i}: plain Turkish for a general reader, remove the jargon ({', '.join(sorted(hits))})")
    return out


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)*", text)}


def _date_numbers(article: dict) -> set[str]:
    """Day / year of the publication date may be written even if the text doesn't repeat them."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", article.get("published") or "")
    return {m.group(1), str(int(m.group(3)))} if m else set()


def generate_news(article: dict, attempts: int = 3) -> dict | None:
    """A validated news script dict, or None when no Claude source produced a valid one."""
    prompt = _user_message(article)
    for attempt in range(1, attempts + 1):
        draft, model, source = _ask(prompt, SYSTEM_PROMPT, NewsDraft)
        if draft is None:
            return None
        try:
            return _finish(draft, article, source, model).model_dump(mode="json")
        except ValueError as exc:
            print(f"[news_writer] draft {attempt} rejected: {str(exc)[:400]}")
            prompt = _revision_prompt(prompt, draft, str(exc))
    return None


def revise_for_editor(script: dict, verdict: dict, article: dict, attempts: int = 3) -> dict | None:
    """D-40: the editor's "fix" is carried out by the writer, inside every rule, instead of pasting the editor's
    slide text in (10-22 YouTube: the pasted cover had 7 words and the post was thrown away; the story and the
    caption it also criticised could not be changed). Slides with a wrong picture become text-only.
    10-30 / 10-31 Gemini: the one revision cut a slide below 20 words and the post was lost; like
    generate_news, a revision that breaks a rule is sent back with the rule it broke."""
    draft = NewsDraft.model_validate(script).model_dump()
    bad = {n for n in verdict.get("bad_visual_slides", []) if 1 < n <= len(draft["slides"])}
    for n in bad:
        draft["slides"][n - 1].update(visual="none", visual_index=0, visual_quote="")
    asked = "; ".join(f"slide {f['slide']}: title \"{f['title']}\", body \"{f['body']}\""
                      for f in verdict.get("fixes", []))
    words = STYLE_BODY_WORDS if draft.get("style") else BODY_WORDS
    problems = ("the editor-in-chief asked for these changes: " + "; ".join(verdict.get("problems", []))
                + (f". Suggested text (keep within every rule, e.g. the headline length): {asked}" if asked else "")
                + (f". Slides {sorted(bad)} now have no picture; keep them text-only"
                   + ("; Kavar shows instead, so give each a crow line" if draft.get("style") else "") if bad else "")
                + ". Fix every point (slides, story and caption alike), keep the same slides in the same order."
                # 10-30 / 10-31 Gemini: told to cut a repeated or invented sentence, the writer left the slide at
                # 13 / 15 words and the post was lost; the length rule is said before it writes (D-53)
                + " Removing a repeated or unsupported sentence must not make a slide too short: every news slide "
                  f"body keeps {words['news'][0]}-{words['news'][1]} words and the why slide "
                  f"{words['why'][0]}-{words['why'][1]}; if a slide falls short, add another fact "
                  "from the article (never a guess).")
    prompt = _revision_prompt(_user_message(article), draft, problems)
    for attempt in range(1, attempts + 1):
        draft2, model, source = _ask(prompt, SYSTEM_PROMPT, NewsDraft)
        if draft2 is None:
            return None
        if len(draft2["slides"]) == len(draft["slides"]):
            for n in bad:  # the writer may not bring a rejected picture back
                draft2["slides"][n - 1].update(visual="none", visual_index=0, visual_quote="")
        try:
            return _finish(draft2, article, source, model).model_dump(mode="json")
        except ValueError as exc:
            print(f"[news_writer] editor revision {attempt} rejected: {str(exc)[:300]}")
            prompt = _revision_prompt(prompt, draft2, f"{exc}. Keep every editor change; only fix these rules.")
    return None


def revise_news(script: dict, problems: list[str], article: dict) -> dict | None:
    draft = NewsDraft.model_validate(script).model_dump()
    prompt = _revision_prompt(_user_message(article), draft,
                              "after rendering, these slides don't fit the design: " + "; ".join(problems)
                              + ". Shorten those slides' text (fewer, shorter words); keep the facts.")
    draft2, model, source = _ask(prompt, SYSTEM_PROMPT, NewsDraft)
    if draft2 is None:
        return None
    try:
        return _finish(draft2, article, source, model).model_dump(mode="json")
    except ValueError as exc:
        print(f"[news_writer] revision rejected: {str(exc)[:300]}")
        return None


if __name__ == "__main__":
    print(json.dumps(NewsDraft.model_json_schema(), indent=1)[:400])
