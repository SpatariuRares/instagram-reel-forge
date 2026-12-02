"""The status of a page's presenter: which steps of `init-presenter` are done and which comes next.

It checks the steps in the order the skill runs them:

    character     presenter_character is declared in [knowledge] and exists
    presenter     presenter_prompts is declared and exists, and [presenter] has folder,
                  base_outfit and poses
    base-outfit   the base outfit folder holds one PNG per pose
    expressions   [presenter] declares expressions and the base outfit folder holds their PNGs
                  (an approved sheet not cut yet, espressioni-<n>.*, is named)
    guide         presenter_guide is declared and exists
    talking       [presenter.talking] names talking poses, each among presenter.poses and with a
                  fit file (mouth-fit-<pose>.json) holding its mouths and its eyelids
    voice         speech_voice is declared, exists and has the voice's name and the section of
                  the project's Speech Provider with the settings the voice skill needs, without
                  the template's placeholders

Each step is done, missing (not made yet) or broken (made but wrong), with the reason. A step that
needs the [presenter] table waits for it. The next step is the first one not done.

The project is its root (the folder of reelforge.toml: `folders.brand` and `providers.speech`
are read from it, the Speech Provider defaulting to elevenlabs) or the JSON of
`reelforge info --json` in a file, or `-` for stdin (`root`, `brand.file`, `providers.speech`).
brand.toml is read here, not through the engine, so a half-made [presenter] that the engine
refuses still gets its step reported.

Usage: python presenter_status.py <project root | info.json | -> [--json]
Exit codes: 0 every step done, 1 a step missing or broken, 2 the project cannot be read.
Standard library only, with the `voice` skill's scripts for its Speech Providers.
"""

import argparse
import dataclasses
import json
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

# The scripts of the `voice` skill, next to this skill: its Speech Providers and their settings.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "voice" / "scripts"))

from speech_providers import SPEECH_ADAPTERS  # noqa: E402

STEPS = ("character", "presenter", "base-outfit", "expressions", "guide", "talking", "voice")
DEFAULT_SPEECH = "elevenlabs"
MOUTH_FIT = "mouth-fit-{pose}.json"
# The settings the `voice` skill needs in the section of each Speech Provider: the fields of its
# adapter without a default.
SPEECH_REQUIRED = {
    name: tuple(
        setting.name
        for setting in dataclasses.fields(adapter)
        if setting.default is dataclasses.MISSING and setting.default_factory is dataclasses.MISSING
    )
    for name, adapter in SPEECH_ADAPTERS.items()
}
# The name the approved outfit sheet keeps in its folder (`reelforge outfit`).
POSE_SHEET = "foglio"
# The name each approved expression sheet keeps there (`reelforge expressions`), with its number.
EXPRESSION_SHEET = "espressioni-{number}"
WAITS = "waits for the presenter step"


class Unreadable(Exception):
    """The project cannot be read: no reelforge.toml, no brand.toml, or not TOML or JSON."""


def read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Unreadable(f"{path}: no such file") from None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise Unreadable(f"{path}: {error}") from None


def project(target: str) -> tuple[Path, Path, str]:
    """The project root, its brand.toml and its Speech Provider, from a root or the info JSON."""
    if target == "-" or Path(target).is_file():
        try:
            text = sys.stdin.read() if target == "-" else Path(target).read_text(encoding="utf-8")
            info = json.loads(text)
            root = Path(info["root"])
            brand = Path(info["brand"]["file"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise Unreadable(
                f"{target}: not the JSON of `reelforge info --json` ({error})"
            ) from None
        speech = (info.get("providers") or {}).get("speech") or DEFAULT_SPEECH
        return root, brand, speech
    root = Path(target)
    if not root.is_dir():
        raise Unreadable(f"{target}: no such folder or file")
    config = read_toml(root / "reelforge.toml")
    folder = (config.get("folders") or {}).get("brand")
    if not isinstance(folder, str) or not folder:
        raise Unreadable(f"{root / 'reelforge.toml'}: folders.brand is missing")
    speech = (config.get("providers") or {}).get("speech") or DEFAULT_SPEECH
    return root, root / folder / "brand.toml", speech


def step_status(step: str, status: str, reason: str | None = None) -> dict:
    """One line of the status: the step, `done`, `missing` or `broken`, and why."""
    return {"step": step, "status": status, "reason": reason}


def knowledge_file(step: str, key: str, knowledge: dict, root: Path) -> dict | None:
    """The problem of a knowledge file (not declared, or no file), or None when it exists."""
    value = knowledge.get(key)
    if value is None:
        return step_status(step, "missing", f"{key} is not declared in [knowledge]")
    if not isinstance(value, str) or not value:
        return step_status(step, "broken", f"knowledge.{key} is not a path")
    if not (root / value).exists():
        return step_status(step, "missing", f"{key}: {value} does not exist")
    return None


def is_names(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(name, str) and name for name in value)
    )


def presenter_table(presenter: object) -> dict | None:
    """The problem of the [presenter] table, or None when it has folder, base_outfit and poses."""
    if presenter is None:
        return step_status("presenter", "missing", "brand.toml has no [presenter] table")
    if not isinstance(presenter, dict):
        return step_status("presenter", "broken", "presenter is not a table")
    for key in ("folder", "base_outfit", "poses"):
        if key not in presenter:
            return step_status("presenter", "missing", f"[presenter] has no {key}")
    for key in ("folder", "base_outfit"):
        if not isinstance(presenter[key], str) or not presenter[key].strip():
            return step_status("presenter", "broken", f"presenter.{key} is not a string")
    if not is_names(presenter["poses"]):
        return step_status("presenter", "broken", "presenter.poses is not a list of names")
    return None


def missing_pngs(folder: Path, names: list[str]) -> list[str]:
    return [name for name in names if not (folder / f"{name}.png").is_file()]


def kept_sheet(folder: Path, name: str) -> str | None:
    """The file name of an approved sheet kept in the outfit folder as `<name>.*`, if any."""
    sheets = sorted(folder.glob(f"{name}.*")) if folder.is_dir() else []
    return sheets[0].name if sheets else None


def base_outfit(presenter: dict, root: Path) -> dict:
    outfit = root / presenter["folder"] / presenter["base_outfit"]
    missing = missing_pngs(outfit, presenter["poses"])
    if not missing:
        return step_status("base-outfit", "done")
    where = outfit.relative_to(root) if outfit.is_relative_to(root) else outfit
    reason = f"no PNG for {', '.join(missing)} in {where}"
    sheet = kept_sheet(outfit, POSE_SHEET)
    if sheet:
        reason += f" (the sheet {sheet} is there: cut it with `reelforge outfit`)"
    return step_status("base-outfit", "missing", reason)


def expressions(presenter: dict, root: Path) -> dict:
    outfit = root / presenter["folder"] / presenter["base_outfit"]
    sheets = presenter.get("expressions")
    if sheets is None or sheets == []:
        return step_status("expressions", "missing", "[presenter] declares no expressions")
    if not isinstance(sheets, list) or not all(is_names(sheet) for sheet in sheets):
        return step_status("expressions", "broken", "presenter.expressions is not a list of sheets")
    for number, sheet in enumerate(sheets, 1):
        missing = missing_pngs(outfit, sheet)
        if missing:
            reason = f"sheet {number}: no PNG for {', '.join(missing)} in the base outfit folder"
            kept = kept_sheet(outfit, EXPRESSION_SHEET.format(number=number))
            if kept:
                reason += f" (the sheet {kept} is there: cut it with `reelforge expressions`)"
            return step_status("expressions", "missing", reason)
    return step_status("expressions", "done")


def talking(presenter: dict, root: Path) -> dict:
    folder = root / presenter["folder"]
    table = presenter.get("talking")
    if table is None or table == {}:
        return step_status("talking", "missing", "[presenter.talking] names no talking poses")
    if not isinstance(table, dict):
        return step_status(
            "talking", "broken", "presenter.talking is not a table outfit = [pose, …]"
        )
    for outfit, poses in table.items():
        if not is_names(poses):
            return step_status(
                "talking", "broken", f"presenter.talking.{outfit} is not a list of poses"
            )
        for pose in poses:
            if pose not in presenter["poses"]:
                return step_status(
                    "talking", "broken", f"talking pose «{pose}» is not among presenter.poses"
                )
            fit = folder / outfit / MOUTH_FIT.format(pose=pose)
            if not fit.is_file():
                return step_status(
                    "talking",
                    "missing",
                    f"{outfit}/{pose}: no fit file {fit.name} (cut its mouths with "
                    "`reelforge mouths`)",
                )
            try:
                fit_content = json.loads(fit.read_text(encoding="utf-8"))
            except OSError, UnicodeDecodeError, ValueError:
                return step_status("talking", "broken", f"{outfit}/{pose}: {fit.name} is not JSON")
            if not isinstance(fit_content, dict):
                return step_status(
                    "talking", "broken", f"{outfit}/{pose}: {fit.name} is not a table"
                )
            if not fit_content.get("mouths"):
                return step_status(
                    "talking",
                    "missing",
                    f"{outfit}/{pose}: no mouths in {fit.name} (cut them with `reelforge mouths`)",
                )
            if not fit_content.get("eyelids"):
                return step_status(
                    "talking",
                    "missing",
                    f"{outfit}/{pose}: no eyelids in {fit.name} (cut them with "
                    "`reelforge eyelids`)",
                )
    return step_status("talking", "done")


def placeholder(value: object) -> bool:
    """A value still the template's `<…>`. The voice skill's own check is private
    (speech_settings._text, which stops at the first one), so the rule is kept here."""
    return isinstance(value, str) and value.startswith("<") and value.endswith(">")


def voice(knowledge: dict, root: Path, speech: str) -> dict:
    problem = knowledge_file("voice", "speech_voice", knowledge, root)
    if problem:
        return problem
    path = root / knowledge["speech_voice"]
    try:
        settings = read_toml(path)
    except Unreadable:
        return step_status(
            "voice", "broken", f"speech_voice: {knowledge['speech_voice']} is not TOML"
        )
    if not isinstance(settings.get("name"), str) or not settings["name"].strip():
        return step_status("voice", "broken", "speech_voice: name missing")
    section = settings.get(speech)
    if section is None:
        return step_status("voice", "missing", f"speech_voice has no [{speech}] section")
    if not isinstance(section, dict):
        return step_status("voice", "broken", f"speech_voice: {speech} is not a section")
    left = [key for key, value in section.items() if placeholder(value)]
    if left:
        return step_status(
            "voice", "broken", f"speech_voice [{speech}]: {', '.join(left)} still the template's"
        )
    absent = [key for key in SPEECH_REQUIRED.get(speech, ()) if not section.get(key)]
    if absent:
        return step_status(
            "voice", "broken", f"speech_voice [{speech}]: {', '.join(absent)} missing"
        )
    return step_status("voice", "done")


def status(target: str) -> list[dict]:
    """Every step of the presenter, in order, with its status and reason. Raises Unreadable when
    the project or its brand.toml cannot be read."""
    root, brand_file, speech = project(target)
    brand = read_toml(brand_file)
    knowledge = brand.get("knowledge")
    if not isinstance(knowledge, dict):
        knowledge = {}
    presenter = brand.get("presenter")
    table_problem = presenter_table(presenter)

    # These steps need only the table: a presenter made by hand keeps its done steps.
    def with_table(step: str, check: Callable[[dict, Path], dict]) -> dict:
        if table_problem:
            return step_status(step, "missing", WAITS)
        return check(presenter, root)

    character = knowledge_file("character", "presenter_character", knowledge, root)
    prompts = knowledge_file("presenter", "presenter_prompts", knowledge, root)
    guide = knowledge_file("guide", "presenter_guide", knowledge, root)
    return [
        character or step_status("character", "done"),
        prompts or table_problem or step_status("presenter", "done"),
        with_table("base-outfit", base_outfit),
        with_table("expressions", expressions),
        guide or step_status("guide", "done"),
        with_table("talking", talking),
        voice(knowledge, root, speech),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The status of a page's presenter.")
    parser.add_argument("target", help="the project root, or the JSON of `reelforge info --json`")
    parser.add_argument("--json", action="store_true", help="print JSON, for the skill")
    args = parser.parse_args(argv)
    try:
        steps = status(args.target)
    except Unreadable as error:
        print(error, file=sys.stderr)
        return 2
    pending = next((step["step"] for step in steps if step["status"] != "done"), None)
    if args.json:
        print(json.dumps({"complete": pending is None, "next": pending, "steps": steps}, indent=2))
    else:
        for step in steps:
            line = f"{step['status']:<8} {step['step']}"
            print(f"{line}  {step['reason']}" if step["reason"] else line)
        print(f"next: {pending}" if pending else "complete")
    return 0 if pending is None else 1


if __name__ == "__main__":
    sys.exit(main())
