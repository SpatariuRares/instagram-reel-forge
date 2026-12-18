---
name: reader-profile
description: Create or change an ideal reader profile of a reelforge page for the reader test - who the follower is, asked to the owner one question at a time, written to a profile file and declared in [reader_test] of reelforge.toml, with the grid the first time. Use when the owner wants the reader test, a new ideal follower ("AI addicted", "curiosi generici", "dev junior"), or to change one; also when `reelforge variants check` says the project has no reader test.
argument-hint: "[profile name]"
---

# Reader profile

Profile: `$ARGUMENTS` (ask for a short name, lowercase with hyphens, if empty).

A page can have several ideal readers, such as `ai-addicted` and `curiosi`, or `dev-senior` and
`dev-junior`. Each is a profile file that a fresh `ideal-reader` agent becomes when it reads a
text variant (`prepare-post`, the reader test). The engine reads the profile only from
`[reader_test.profiles.<name>]` of reelforge.toml; the README's "Reader test" section has every
key.

Run `reelforge info --json` and read `reader_test` (null without a reader test), `page.language`
and the `niche` knowledge file if it exists: it suggests the answers, never replaces them.

## 1. Ask

Ask **one question at a time**, in the owner's language, and wait for each answer. Offer what
`niche` suggests as the default in brackets.

1. Who they are: role, age range, where and when they scroll.
2. What they already know of the page's subject, and the words they would not know.
3. Why they follow pages like this one, and what makes them stop scrolling.
4. What bores or annoys them in a post.
5. What they do after a post that worked (try it, save it, send it to someone).

## 2. Write the profile

Write `readers/<name>.md` from the project root (or the path the owner gives), in the content
language, in the second person ("You are…"), five short paragraphs from the answers. Describe the
person only: never the message a post should carry, a concept to remember, a score or the
threshold, which would lead the reader to the answer. Show it and wait for the owner's yes.

## 3. Declare it

Edit reelforge.toml by hand, changing only the reader test, and show the lines you add.

- With a `[reader_test]` already there, add `[reader_test.profiles.<name>]` with `file`. Ask
  whether this reader keeps the page's grid; if not, ask its `criteria`, `scale` and
  `threshold`, one at a time, and write them in its table.
- Without one, ask the page's grid first, one question at a time, and write `[reader_test]`
  above the profile table: `variants` (how many texts per post), `criteria` (the names of the
  grid), `scale` (`{ min = 0, max = 2, step = 0.5 }`, say), `threshold` (a finalist scores
  strictly more) and, if not the sum, `compare = "mean"`. Never invent these values: they are the
  owner's.
- Only if the owner wants more than one reader per text, ask `readings` (how many fresh readers
  read the same variant) and `aggregate` (`first`, `mean`, `median` or `min`: how their scores
  become one); without them each text has one reading.

Done when `reelforge info --json` loads without errors and its `reader_test.profiles` lists the
new profile. A post uses every profile unless its brief picks some (`profiles = […]` in the
brief's `[reader_test]`).

A changed profile makes earlier readings of it not comparable: the next `reelforge variants
check` asks for new ones. Say so when you change an existing profile.
