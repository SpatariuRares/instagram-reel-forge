---
name: reader-profile
description: Create or change an ideal reader profile for the reader test of a reelforge page - asked to the owner one question at a time, written to a profile file and declared in [reader_test] of reelforge.toml. Use for a new ideal follower ("AI addicted", "dev junior"), to change one, or when `reelforge variants check` finds no reader test.
argument-hint: "[profile name]"
---

# Reader profile

Profile: `$ARGUMENTS` (if empty, ask for a short lowercase-hyphenated name).

Each profile is a file a fresh `ideal-reader` agent becomes when it reads a text variant
(`prepare-post`, reader test). The engine reads profiles only from
`[reader_test.profiles.<name>]` of reelforge.toml; the README's "Reader test" section has every key.
`reelforge info --json` gives `reader_test` (null if none), `page.language` and the `niche`
knowledge file, which may suggest defaults but never replaces the owner's answers.

## 1. Ask

One question at a time, in the owner's language: who they are (role, age, where and when they
scroll); what they already know of the subject and which words they would not; why they follow
pages like this and what stops their scroll; what bores or annoys them; what they do after a post
that worked.

## 2. Write the profile

`readers/<name>.md` (or the owner's path), in the content language, second person ("You are…"),
a few short paragraphs. Describe the person only: never the message a post should carry, a concept
to remember, a score or the threshold, which would lead the reader to the answer. Show it and wait
for the owner's yes.

## 3. Declare it

Edit only the reader test in reelforge.toml and show the lines you add.

- With `[reader_test]` present: add `[reader_test.profiles.<name>]` with `file`; ask whether this
  reader keeps the page's grid, else ask its `criteria`, `scale`, `threshold`.
- Without it: ask the grid and write `[reader_test]` above the profile: `variants`, `criteria`,
  `scale` (e.g. `{ min = 0, max = 2, step = 0.5 }`), `threshold` (a finalist scores strictly more),
  and `compare = "mean"` if not the sum. These values are the owner's; never invent them.
- Only if the owner wants several readers per text: `readings` and `aggregate` (`first`, `mean`,
  `median`, `min`).

Done when `reelforge info --json` loads and `reader_test.profiles` lists the profile. A post uses
every profile unless its brief picks some (`profiles = […]`). Changing an existing profile makes
its earlier readings not comparable (the next `reelforge variants check` asks for new ones): say so.
