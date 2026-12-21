# The reader test

Read by `prepare-post` at step 2 when `reelforge info --json` has a `reader_test` and the post
makes a carousel. Several text variants are each read by fresh simulated ideal readers, one per
profile, and the owner picks one before anything is designed. The engine keeps the data
(`reelforge variants …`, the README's "Reader test" section); you run the agents and talk to the
owner. Picking a text is not approving the post (step 8).

1. **Settings.** Run `reelforge variants check <id>` and show the owner its first lines (variants,
   language, profiles with grid, scale, threshold, readings). Do not change them; the owner
   changes them in reelforge.toml or the brief.
2. **Variants.** Write `<renders>/<id>/variants/01/copy.json`, `02/`, …: each a different angle
   on the same brief (opening situation, explanation, proof or conclusion; a new title alone is
   not a variant), checking the facts once. You may write them yourself or launch the
   `post-writer` in its variants mode. Done when `variants check` reports every variant as to
   read, or not read with the reason.
3. **Readings.** Run `reelforge variants check <id> --json`. For every item of `to_read` launch a
   **new** `ideal-reader` agent whose whole prompt is the text of its `prompt` file, verbatim:
   nothing else (no brief, caption, other variant, earlier reading or threshold). One fresh agent
   per item and per missing reading; run as many in parallel as you can. Record each reply:

   ```sh
   reelforge variants record <id> <variant> <profile> <reply file>
   ```

   A failed or rejected reading is missing: re-run `check --json` and launch fresh readers for
   what is still `to_read`; if an item keeps failing, tell the owner. Never re-read a text to get a
   better score (`record` refuses once a profile has its readings). An extra view the owner asks
   for is recorded with `--opinion`: shown, never counted.
4. **Ranking.** Run `reelforge variants rank <id>` and show its output as it is. With exit 1 (no
   finalist), show the recurring problems and stop before the render: the threshold stays. The
   owner chooses new variants (back to 2) or a pick below the threshold.
5. **The pick.** Wait for the owner's choice, even with one finalist: "04" means
   `reelforge variants pick <id> 04`. A non-finalist is picked only when the owner says so and
   gives the reason: `reelforge variants pick <id> 05 --below "<the owner's reason, in their words>" --by <who>`.
   Never suggest it to get past the threshold, never write the reason for them. `variants unpick`
   undoes a choice; `--prune` deletes the other texts only when the owner asks.
6. **Afterwards.** Continue at step 3 of `prepare-post` on the picked `copy.json`. Once picked,
   `check` and `render` stop when the visible text changes: show the difference, copy the new
   `copy.json` into the next variant folder, read, rank and pick it again before the render. An
   image, layout or caption change needs no new reading.
