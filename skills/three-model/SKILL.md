---
name: three-model
description: Create a Three.js model of a reelforge brand pack, or register one the brand already has, so the scene3d slides of any post can place it by id - the module, its catalog entry with revision, controls, defaults and limits, and a preview checked by eye. Use when the owner wants a 3D object, character or prop in covers, carousels or reels, wants to bring an existing Three.js model into the brand pack, or `reelforge check` says brand.toml has no [three] table.
argument-hint: "[model id]"
---

# Three.js model

Model: `$ARGUMENTS` (ask for an id, lowercase with dashes, if empty).

The README's "Three.js models of the brand pack" section has the `[three]` table, the catalog and
the `scene3d` slide. The model's code lives in the brand pack; a post only names it and sets its
controls.

## 1. The table

Run `reelforge three check`. If brand.toml has no `[three]` table, ask the owner where the
models live (default `brand/three`), then add the table with `folder` and `library`: Three.js as
one ES module file of the project (`npm install three` in that folder gives
`node_modules/three/build/three.module.min.js`; the folder's node_modules is never copied into a
render, so the library path must point at the file). Shared modules the models import by a bare
name (`studio/shared`) go in `[three.imports]`, each a file of `folder`; a module exporting
`illuminate(scene)` can light every scene as `stage`.

## 2. The module

- **A new model**: write `<folder>/<id>.mjs` exporting `createModel(controls)` that returns
  `{root, update(controls)}`. `update` takes a partial set of controls and changes the model to
  match them; nothing may depend on a clock, `requestAnimationFrame` or the previous frame, so
  any frame can be drawn on its own. Build it at the size it will be shown: one unit is one pixel
  of the scene.
- **An existing model**: check it already has that shape. A model built for a studio page that
  embeds its modules (data: URLs, generated presets) needs each import as a file of `folder`:
  write generated data, such as presets, to a `.mjs` file and map its name in `[three.imports]`.

## 3. The catalog entry

Add the entry to `<folder>/catalog.json` (a list): `id`, `revision` (1, and one more at every
change of how it looks), `source`, `defaults` (every control with its initial value; one nesting
level, such as `face`, is allowed), `limits` (`[min, max]` for each number, a nested one as
`face.pupil`) and `values` (the list of each control with fixed choices, such as expressions).
Keep any other key the brand's own tools use. Run `reelforge three check` until it lists the
model with its controls.

## 4. The preview

Run `reelforge three preview <id>` and then once per pose or expression that matters
(`reelforge three preview <id> expression=felice gaze=15`). Show each PNG to the owner and fix
the module until they approve how it looks. A value refused here is outside the catalog's
limits: change the limits only if the owner wants that range.

## 5. Done

Tell the owner the id and its controls, and give one `scene3d` slide for the carousel (with `at`)
and one for the reel (with `keyframes`), copied from the README with this model's controls.
