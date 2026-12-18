# The reader test

Read by `prepare-post` at step 2 when `reelforge info --json` has a `reader_test` (not null) and
the post makes a carousel. It replaces the single `copy.json` of step 2: several text variants,
each read by a fresh ideal reader per profile, and the owner picks one before anything is
designed or rendered. The engine keeps the data (`reelforge variants …`, the README's "Reader
test" section); you run the agents and talk to the owner. Selecting a text is not approving the
post (step 8) and not publishing it.

1. **Settings.** Run `reelforge variants check <id>` and show its first lines to the owner: the
   variants to write, the language and each profile with its grid, scale, comparison,
   threshold and, when more than one, its readings per text and how they combine (the brief's
   `[reader_test]` already applied). Change none of them; a different
   value goes in reelforge.toml or in the brief, by the owner.
2. **Variants.** Launch the `post-writer` once, in its variants mode, with the id, the number of
   variants, the length of step 1 and the brief's decisions. It checks the facts once and writes
   `<renders>/<id>/variants/01/copy.json`, `02/`, …, each a different angle on the same brief.
   Done when `reelforge variants check <id>` reports every variant either to read or, with the
   reason, not read.
3. **Readings.** Run `reelforge variants check <id> --json`. For every item of `to_read` launch a
   **new** `ideal-reader` agent whose whole prompt is the text of its `prompt` file, verbatim:
   nothing else (no brief, caption, other variant, earlier reading or threshold). One agent per
   item, never one agent for two items; run them in groups as many at a time as you can. Write
   each reply to a temporary file and record it:

   ```sh
   reelforge variants record <id> <variant> <profile> <reply file>
   ```

   An item whose `missing` is above 1 (the profile asks several `readings`) needs that many
   fresh agents on the same prompt, each recorded the same way. A reader that fails, or a reply
   `record` rejects, is a missing reading: run `variants check --json` again and launch fresh
   readers for the items still in `to_read` only. After two failed rounds on the same item, tell
   the owner and stop. Never read a text again to get a better score: once a profile has its
   readings, `record` stops. A further view the owner asks for (a second reader on a finalist,
   say) is recorded with `--opinion`: `rank` shows it and never counts it.
4. **Ranking.** Run `reelforge variants rank <id>` and show its output as it is: the finalists
   best first, each with its hook, score, what each reader understood, the main doubt and its
   `copy.json`, then the path of `finalists.zip` and the line that the readers are simulated.
   With exit 1 (no finalist) show the recurring problems and **stop before the render**: the
   threshold stays. The owner decides whether to write new variants on those problems (back to 2)
   or to pick a variant under the threshold (step 5).
5. **The pick.** Wait for the owner's choice, also with a single finalist. "la 04" or "04" means
   `reelforge variants pick <id> 04`. A variant that is not a finalist (an 8 when a finalist
   needs more than 8) is picked only when the owner says so explicitly and gives the reason:
   `reelforge variants pick <id> 05 --below "<the owner's reason, in their words>" --by <who>`.
   Never suggest it yourself to get past the threshold, and never write the reason for them. The
   decision, the scores and the finalists of the moment go into `choice.json`; an earlier choice
   moves to `variants/choices/`. `reelforge variants unpick <id>` undoes a choice and keeps the
   text. Add `--prune` only when the owner explicitly asks to delete the other texts: it removes
   them, their readings and the zip of this post, nothing else.
6. **Afterwards.** Go on with step 3 on the picked `copy.json`. Once a variant is picked,
   `reelforge check` and `render` stop when the visible text changes (the hook, a title, a
   slide), with the difference: show it to the owner, copy the new `copy.json` into a new variant
   folder (the next number), read it as in step 3 for every profile, rank and pick it again
   before the render. A changed image, layout or caption needs no new reading. `record`, at
   publication, keeps the variant and the decision in `publication.json`, and `report` shows the
   score beside the metrics.
