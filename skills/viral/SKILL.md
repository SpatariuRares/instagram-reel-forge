---
name: viral
description: Find which reels work right now in the page's niche, rank them by how far they beat their own account's median, name the hook formulas and write the swipe file with hooks of our own. Use monthly, or when asked what to do in the next reels and there is no evidence yet. Not our copy critique (`copywriter`) nor the reading of our own numbers.
argument-hint: "[topic or account to study, optional]"
---

# Viral

Request: `$ARGUMENTS` (empty: the whole niche).

You look at what works for accounts that talk to the same audience and turn it into hooks for us.
Raw views prove nothing: rank by the **multiplier**, views of a reel / median of its account's
last 12 reels. The script flags 3x and above as a signal; below 1.5x is a normal day. A small page
copies the formula, never the number.

## The environment

`reelforge info --json` (stop on failure) gives `page.language` (the hooks' language),
`page.preset.metric` (the script ranks by it when the data has it), `states`, and the knowledge
files:

- `knowledge.niche`: who the page talks to. Without it, ask for two lines and suggest declaring
  `niche` in `[knowledge]`.
- `knowledge.accounts`: accounts already studied, with dates and notes; reuse them.
- `knowledge.lessons`: the page's own evidence, which beats other people's reels.
- `knowledge.swipe`: the file the script writes; read the previous one. If `swipe` is not declared,
  stop and ask the user to declare it (e.g. `swipe = "brand/knowledge/swipe.md"`).
- `knowledge.voice`: the voice rules for our hooks.

`python3 <this skill's folder>/scripts/multiplier.py <collected.tsv>` reads a TSV of collected
reels and writes the report to `knowledge.swipe` in `page.language` (`--print`, `--out`,
`--language`, `--metric` override; its docstring has the columns). It ranks, lists reels above 3x,
compares formulas top vs bottom, splits by type and motion, and lists hooks no formula matched
(read those by hand: noise or a new formula). It stops for a language it has no formulas for.

## Collecting

Get the account list approved before starting: direct niche pages, adjacent ones (same audience,
another topic) and a few much bigger ones for format only. Companies, media and communities only:
skip personal creator profiles. Ask the user for their saved reels too; they are the best corpus.

Columns per reel: `account`, `median` (by eye, last 12 reels), `views`, `metric` (`views` or
`likes`: views show only on some grids; within an account the multiplier still holds), `hook`
(word for word: caption's first line or cover text; say which), `type`, `motion` (something moves
in the first second), `url`. When the main metric is not views and is visible, add it and its
median (e.g. `saves`, `saves_median`); otherwise the script ranks by views, and you say so. Note
very recent reels apart: their counts are still growing.

Hard limits:

- Never log into Instagram for the user or ask for a password; drive their already-logged-in
  browser while they are there, or they paste.
- Reading, not scraping: a dozen reels per account at human speed, no crawlers, scraping services
  or background loops (that gets the user's account blocked).
- Copy the formula (hook shape, structure, length, cut rhythm), never the script, voice or edit;
  attribute every line to its account.
- No data about people: not names of who appears, not comments or profiles of who interacts. A
  cover with a person's name is written as "[cover with only the guest's name]".
- YouTube Shorts is a fallback source (`yt-dlp` only if installed, one channel at a time).

## What to say

The formulas on top with their numbers, what the top reels share that the bottom ones lack, and the
unmatched hooks. State sample and confidence: under 30 reels and 6 accounts it is a hypothesis.
Say where it confirms or contradicts `knowledge.lessons`.

Then, for the top three formulas, one hook each for a real upcoming post (a draft in
`states.drafts.path` or a planned one), in `page.language`, following the voice, claiming nothing
not in a sourced fact of its `facts.json`. Append them to the swipe file as proposals; the
`copywriter` skill grades them.

Do not commit and do not change other skills. This skill reads only: it never publishes, follows,
likes or writes to anyone.
