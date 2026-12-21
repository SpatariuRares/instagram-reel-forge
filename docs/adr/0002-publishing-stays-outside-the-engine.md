# Publishing stays outside the Engine, behind Handoff and Insights

The Engine stops at post creation, rule checks, rendering and approval (`drafts` → `approved` →
`published`). The publishing queue, object storage, posting calendar, review studio, publishing
workers and Instagram Graph API client stay in an external publishing application owned by the
project or client (such as Auxio). We chose a file-and-CLI boundary over bringing publishing and
storage ports inside `reelforge` because keeping them outside leaves the Engine pure Python
standard library with zero cloud dependencies, social API credentials or coupling to one delivery
architecture, while any publishing application can integrate without importing Engine internals.

## Consequences

- Outbound **Handoff** (`handoff.json`, `handoff_version: 1`) is written in `<renders>/<post>/` on
  every `reelforge render` (full or partial), giving external apps post identity, model, language,
  stripped caption, absolute media paths, reel cover timing (`cover_ms`, `first_scene_seconds`)
  and creative choices (`hook`, `outfit`, `slides`). It omits mutable folder state so `approve`
  and `mark-published` never invalidate rendered outputs.
- Superseded (2026-12-21): `reelforge report` and the inbound Insights contract were removed;
  reading metrics and joining them with creative choices moves to the analytics package of
  socialForge. The two points below on Insights are history.
- Inbound **Insights** (`insights.json`) lives beside each post in `content`, adopting Auxio's
  existing schema so the Engine can join performance readings with creative choices locally without
  ever holding Meta tokens or calling Instagram APIs.
- Existing `reelforge.api` exports and Auxio's `insights.json` format remain unchanged and
  compatible.
- Queue manifests, object-storage adapters (R2, S3, GCS), calendar scheduling rules, review studio
  servers, publishing workers and Meta API clients remain out of scope for this repository.
