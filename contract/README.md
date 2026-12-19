# Post-structure contract

The files a publishing application (a queue, a calendar, a review studio) reads to know the posts of
a ReelForge project, without importing the engine. It is versioned with the engine: pin a ReelForge
tag and read these files from it. `contract_version` changes only when a rule here changes in a way
that breaks a reader.

| File | What it fixes |
| --- | --- |
| `layout.json` | the content folder, the three states and their default folder names, the post id, which file lives where, the files that are never a date source |
| `copy.schema.json` | the `formats` field of `copy.json`, the only part of it in the contract |
| `formats.json` | cases: a `copy.json` and the page formats, and the formats of the post or the error |
| `publication.schema.json` | `publication.json`, written by `reelforge record` in the published state |
| `publications.json` | records the engine writes and values it refuses |
| `example/content/` | an example content folder: two drafts, one approved post, two published posts |

The example posts:

- `drafts/2026-12-23-example-carousel`: a draft with its own `formats`.
- `drafts/example-undated`: a draft without a date prefix and without `formats` (the page formats).
- `approved/2026-12-22-example-reel`: an approved reel.
- `published/2026-12-20-example-image`: recorded with `reelforge record`, with `publication.json`
  exactly as the engine writes it.
- `published/2026-12-19-example-by-hand`: moved by `reelforge mark-published`, without
  `publication.json`.

Rules a reader can rely on:

- A post is one folder `<content>/<state folder>/<post id>/`, in exactly one state. The state folder
  names come from `[states]` of `reelforge.toml`; the defaults are `drafts`, `approved`, `published`.
- The folder name is the post id. The engine gives no meaning to its parts: a `YYYY-MM-DD` prefix is
  a convention of the project.
- `publication.json` exists only in the published state, and only for posts recorded with
  `reelforge record`. Its `date` is the day the post went out.
- `handoff.json` and `delivery.json` are never a date source: they live under the renders folder,
  omit the state of the post and can be stale.

`tests/test_contract.py` checks every rule here against the engine code that applies it, and that
`reelforge record` writes the example `publication.json` byte for byte. The examples hold no
absolute paths, secrets or private data.
