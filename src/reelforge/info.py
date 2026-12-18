"""`reelforge info`: the resolved project, for people and for the skills of the plugin. A skill
calls `reelforge info --json` instead of guessing paths: the configuration root, the folders
and the states, the page, the post types, the Provider of each kind of work, the brand pack and
the project files of its `[knowledge]` table, all paths absolute.

    {
      "info_version": 1,
      "engine": "0.2.0",
      "root": "/abs/project",
      "config": "/abs/project/reelforge.toml",
      "folders": {"content": "/abs/…", "renders": "/abs/…", "examples": "/abs/…",
                  "brand": "/abs/…", "reference": null},
      "states": {"drafts": {"name": "drafts", "path": "/abs/content/drafts"}, …},
      "page": {"type": "educational", "language": "en", "formats": ["reel", "carousel"],
               "preset": {"description": "…", "model": "explainer", "post_type": "explainer",
                          "formats": ["reel", "carousel"], "critiques": ["copywriter", …],
                          "copy_rules": ["…"], "metric": "saves"}},
      "post_types": {"explainer": {"model": "explainer", "facts_command": null}},
      "providers": {"speech": "elevenlabs", "transcription": "openai-compatible",
                    "images": "codex", "renderer": "hyperframes"},
      "image_providers": ["codex"],
      "provider_settings": {},
      "brand": {"name": "…", "file": "/abs/brand/brand.toml", "voice": "/abs/brand/voice.md",
                "presenter": false, "layouts": {"point": {"number": ["value"], "split": []}},
                "min_compositions": 3},
      "knowledge": {"voice": {"path": "/abs/brand/voice.md", "exists": true}, …},
      "reader_test": null
    }

`reader_test` is the [reader_test] table of reelforge.toml as written (reader_settings.py), or
null: with it, prepare-post runs the reader test of the texts before the render; the effective
settings of one post, its brief included, come from `reelforge variants check <post>`.

`image_providers` lists the declared Image Providers in order of preference: `providers.images`
is the first, the default; an image command can pick another of the list for one run.

`provider_settings` has the settings of the Providers that have some, by kind: with
`images = "openai-compatible"`, `{"images": {"url": …, "model": …, "key_env": …, "size": …}}`. A
declared Image Provider other than the default has its settings under its section,
`"images.openai-compatible"`. It names the variable with the key, never the key.

`page.preset` is the Page Type Preset of the page type, resolved when the configuration loads
(reelforge/page_types/): the skills read what to run from it, never from a fixed list.

`info_version` changes only when a field changes meaning or goes away; new fields may be added.
A declared knowledge file that does not exist is `"exists": false` in the JSON and one line on
stderr: the command still succeeds, because a skill may be the one that writes it. A missing or
broken configuration or brand pack stops the command with one line, like the other commands.
"""

import json
import sys
from dataclasses import asdict, fields
from importlib import metadata
from pathlib import Path

from . import brand, brand_texts
from .config import FILE, Config, ConfigError, project
from .registry import REGISTRIES

INFO_VERSION = 1


def knowledge() -> dict[str, Path]:
    """The project files the skills read, by key: `voice` is the voice file of [texts] unless
    [knowledge] declares another, then the keys of [knowledge] in the order of brand.toml."""
    return {"voice": brand_texts.project().voice, **brand.current().knowledge}


def describe() -> dict:
    """The resolved project, as `reelforge info --json` prints it."""
    config = project()
    pack = brand.current()
    texts = brand_texts.project()

    def shown(path: Path | None) -> str | None:
        return None if path is None else str(path)

    return {
        "info_version": INFO_VERSION,
        "engine": _version(),
        "root": str(config.root),
        "config": str(config.root / FILE),
        "folders": {
            "content": shown(config.content),
            "renders": shown(config.renders),
            "examples": shown(config.examples),
            "brand": shown(config.brand),
            "reference": shown(config.reference),
        },
        "states": {
            key: {"name": name, "path": str(config.content / name)}
            for key, name in zip(("drafts", "approved", "published"), config.states, strict=True)
        },
        "page": {
            "type": config.page_type,
            "language": config.language,
            "formats": list(config.formats),
            "preset": asdict(config.preset),
        },
        "post_types": {
            name: {
                "model": declared.model,
                "facts_command": list(declared.facts_command) if declared.facts_command else None,
            }
            for name, declared in config.post_types.items()
        },
        "providers": dict(config.providers),
        "image_providers": list(config.image_providers),
        "provider_settings": _image_settings(config),
        "brand": {
            "name": pack.name,
            "file": str(pack.folder / brand.FILE),
            "voice": str(texts.voice),
            "presenter": pack.presenter is not None,
            "layouts": {
                block: {name: list(needs) for name, needs in variants.items()}
                for block, variants in pack.layouts.items()
            },
            "min_compositions": pack.min_compositions,
        },
        "knowledge": {
            key: {"path": str(path), "exists": path.exists()} for key, path in knowledge().items()
        },
        "reader_test": config.reader_test,
    }


def missing(found: dict) -> list[str]:
    """One line per declared knowledge file that does not exist."""
    return [
        f"knowledge.{key}: {entry['path']} does not exist ([knowledge] of {found['brand']['file']})"
        for key, entry in found["knowledge"].items()
        if not entry["exists"]
    ]


def text(found: dict) -> str:
    """The resolved project for people, one line per field."""
    lines = [
        f"root: {found['root']}",
        *(f"{key}: {path}" for key, path in found["folders"].items() if path),
        *(f"state {key}: {state['path']}" for key, state in found["states"].items()),
        f"page: {found['page']['type']}, in {found['page']['language']}, "
        f"{', '.join(found['page']['formats'])}",
        *(
            f"post type {name}: model {declared['model']}, facts from "
            f"{' '.join(declared['facts_command']) if declared['facts_command'] else 'nothing'}"
            for name, declared in found["post_types"].items()
        ),
        *(f"provider {kind}: {name}" for kind, name in found["providers"].items()),
        *(
            [f"image providers: {', '.join(found['image_providers'])}"]
            if len(found["image_providers"]) > 1
            else []
        ),
        *(
            f"provider {kind} settings: "
            f"{_settings(kind.partition('.')[2] or found['providers'][kind], settings)}"
            for kind, settings in found["provider_settings"].items()
        ),
        f"brand pack: {found['brand']['name']}, {found['brand']['file']}"
        f"{', with a presenter' if found['brand']['presenter'] else ', no presenter'}",
        *(f"knowledge {key}: {entry['path']}" for key, entry in found["knowledge"].items()),
    ]
    return "\n".join(lines)


def _image_settings(config: Config) -> dict[str, dict]:
    """The settings of every declared Image Provider that has some: the default's under
    `images`, as with one name, each other one under `images.<name>`, its section."""
    default = config.providers["images"]
    return {
        "images" if name == default else f"images.{name}": asdict(settings)
        for name, settings in config.image_settings_of.items()
    }


def _settings(name: str, settings: dict) -> str:
    """The settings of the Image Provider `name` for people, in the order of its dataclass, each
    by its label, the unset ones left out: the variable with the key by name, never its value."""
    return ", ".join(
        f"{key.metadata.get('label', key.name)} {settings[key.name]}"
        for key in fields(REGISTRIES["images"].schema(name))
        if settings[key.name] is not None
    )


def main(as_json: bool) -> None:
    """`reelforge info [--json]`: the resolved project on stdout, the missing knowledge files on
    stderr; a broken configuration or brand pack stops with one line."""
    try:
        found = describe()
    except (ConfigError, brand_texts.BrandError) as error:
        sys.exit(str(error))
    print(json.dumps(found, ensure_ascii=False, indent=2) if as_json else text(found))
    for line in missing(found):
        print(line, file=sys.stderr)


def _version() -> str | None:
    try:
        return metadata.version("instagram-reel-forge")
    except metadata.PackageNotFoundError:
        return None
