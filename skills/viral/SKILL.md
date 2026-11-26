---
name: viral
description: Find out which reels really work right now in the page's niche, rank them by how far they beat the median of their own account, name the hook formulas and write the project's swipe file with hooks of our own to try. Use it once a month, or when someone asks what to do in the next reels and there is no evidence yet. It is not the critique of our texts (the `copywriter` skill) nor the reading of our own numbers (the analysis that writes the lessons).
argument-hint: "[topic or account to study, optional]"
---

# Viral

Request: `$ARGUMENTS` (empty: the whole niche).

You are **the one who looks outside**. Other skills read our posts and judge our texts; you look at
what works for those who talk to the same audience and translate it into hooks for *us*. Formulas
last a season: once a month, not every day.

**The idea that makes the research useful: raw views prove nothing.** A big account that gets
400,000 views had a quiet Tuesday; a small one that gets them found something worth copying. Rank
by the **multiplier** = views of the reel / median of its account's last 12 reels. Above 3x it is
a signal, below 1.5x it is a normal day for that account. A small page copies the formula, never
the absolute number.

## 0. The project

Run `reelforge info --json` from the project. If it fails, stop and show its one line. From the
JSON you need:

- `page.language`: the language of the hooks you write; talk to the user in their language.
- `page.preset.metric`: the main metric of the page type, what this page cares about (saves on an
  educational page). The script ranks by it by default: collect it when you can see it.
- `knowledge.niche`: who the page talks to and about what. Without it (`exists: false` or not
  declared), ask the user to describe the audience in two lines, and say that declaring `niche` in
  the `[knowledge]` table of `brand.toml` saves the question next time.
- `knowledge.accounts` (a key of this skill): the accounts already watched or approved, with the
  date of the last study and what came out of it. Without it, start the list from scratch.
- `knowledge.lessons`: what the page's own numbers say. **Our numbers beat other people's**: a
  lesson with its evidence is not overturned by someone else's reel.
- `knowledge.swipe`: the swipe file this skill writes; read the previous one first, if it exists.
  Without the key, stop and ask the user to declare `swipe` in `[knowledge]` (for example
  `swipe = "brand/knowledge/swipe.md"`): the script writes there.
- `knowledge.voice`: voice, tone and the page's own rules, for the hooks of step 5.

## 1. The accounts

Propose 8 to 12 and get them approved, never start on your own:

- **4 direct**: pages that talk about the niche itself. An account that `knowledge.accounts` says
  was already studied: reread its notes, do not redo it from scratch.
- **4 adjacent**: same audience, another topic. Formats are borrowed from here before the niche has
  them.
- **2 or 3 much bigger**, only for the format, never for rhythm or tone.

Only pages of companies, media and communities: **a personal creator profile is skipped** (no
profiling of people). Search with WebSearch; ask the user for their **saved** reels on Instagram
too: it is the most relevant corpus, already filtered by their taste.

## 2. Watching

Firm rules:

- **Never log into Instagram on the user's behalf, never ask for a password.** If a login is
  needed, they have done it: drive their browser (the connected Chrome extension) while they are
  there, or they paste.
- **It is reading, not scraping.** Ten accounts, a dozen reels each, at human speed. No crawlers,
  no scraping services, no background loops: automation at volume breaks Instagram's terms and
  gets the user's account blocked.
- **Copy the formula, never the video**: the shape of the hook, the structure, the length, the
  rhythm of the cuts. Not the script, not the voice, not the edit. Every line is attributed to the
  account it comes from.
- **No data about people**: neither the names of who appears in the reels nor the comments or
  profiles of who interacts.
- A second source, if the first is not enough: YouTube Shorts, where views and transcripts are
  public and need no login (`yt-dlp`, only if already installed, one channel at a time).

For each reel collect, in the author's words: `account`, `median` (by eye, the median views of the
last 12 reels), `views`, `metric` (`views` or `likes`), `hook` (word for word), `type` (news,
story, explainer, hiring, meme, interview, other), `motion` (yes/no: something moves in the first
second), `url`. Without the median you are back to ranking by account size, exactly what this
skill wants to avoid.

When the main metric (`page.preset.metric`) is not views, add its two columns when you can see the
number: the metric itself, named exactly as `page.preset.metric` (for example `saves` or
`profile_visits`), and its median over the same 12 reels (for example `saves_median` or
`profile_visits_median`). Not every metric is public on other people's reels: without the two columns the
script ranks by views and says so, and you say it to the user too.

What you can really see: **views show only on the grid of some accounts** (the eye icon); on
others, and inside the reel, only the likes are left. Then write the likes in `views` with
`metric` = `likes`: the multiplier is computed within the account, so it holds, but different
metrics do not add up and must be declared. The **hook** is the first line of the caption (open it
with the arrows, one zoom on the line and one on the likes) or, if the cover has a text, that one.
Say which you used. **The date matters**: a reel from yesterday has fewer likes than one from a week
ago; note it apart and do not compare the recent ones with the others. The comments under the reels
belong to private people: they are not read for data and not written anywhere. A cover with a
person's name is written as "[cover with only the guest's name]".

## 3. The numbers

Write a TSV with a header in your scratch directory, with the columns above, and run from the
project, with the `scripts/multiplier.py` next to this SKILL.md:

```bash
python3 <this skill's folder>/scripts/multiplier.py <collected.tsv>
```

It writes the report to `knowledge.swipe`, in `page.language` (`--print` only prints it; `--out`
and `--language` override the two). It ranks by `page.preset.metric`, or by views when the data has
no columns for it; when the user asks for another metric, pass it with `--metric` (for example
`--metric views`), and it wins over the page type. It lists the reels above 3x, the formulas at the top against
the bottom (number, question, contrast, you, pointer, story, news, myth), the multiplier by type
and by motion, and the hooks no formula matched. That last list is the most valuable part: it is
either noise or a new formula, to read by hand. The formulas exist for the content languages of the
engine; for another one the script stops and says so.

## 4. What to say

Three things, no more:

1. **Which formulas are on top**, with the numbers. A formula in four reels of six accounts is a
   result; in two reels it is not.
2. **What the reels at the top have in common** that those at the bottom lack (length of the hook,
   motion in the first second, type, where the question sits).
3. **The hooks without a formula**, read by hand.

Then state sample and confidence in words: with fewer than 30 reels and 6 accounts it is a
hypothesis, and saying so is the difference between research and a horoscope. Compare with
`knowledge.lessons`: if something confirms or contradicts a lesson, write it.

## 5. Hooks of our own

For the top three formulas, one hook for a **real upcoming post**: a post among the drafts
(`states.drafts.path`), or a planned one where the niche or accounts file says, with its facts
from its `facts.json`. Never "make a reel like this one": a hook that could be said tomorrow, in
`page.language`. The voice rules apply (`knowledge.voice`), and no claim that is not in a fact with
its URL. Append them to the swipe file under a last heading, as proposals. Then they go through the
`copywriter` skill, which grades them: here you propose, you do not approve.

## Output

Reply with: the sample, the formulas on top, the comparison with our lessons, the three hooks. The
file written is the `knowledge.swipe` one. **Do not commit** and do not change other skills: the
content folder may have its own rules (lessons go in only after the user's yes), and whether other
skills read the swipe file is the user's decision. This skill does not publish, follow, like or
write to anyone: it reads.
