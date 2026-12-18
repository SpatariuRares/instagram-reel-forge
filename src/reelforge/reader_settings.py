"""The settings of the reader test (reader_test.py): the optional `[reader_test]` table of
reelforge.toml, with one `[reader_test.profiles.<name>]` table per ideal reader of the page, and
the `[reader_test]` table of a Post brief's `+++` header, which overrides them for one post.

    [reader_test]
    variants = 10                      # how many text variants the agents write
    criteria = ["clear", "useful", "new", "concrete", "worth saving"]  # the grid
    scale = { min = 0, max = 2, step = 0.5 }  # the values a reader may give each criterion
    threshold = 8                      # a variant is a finalist only strictly above it
    compare = "sum"                    # optional: "sum" (default) or "mean" of the grid
    readings = 1                       # optional: fresh readers per variant and profile (1)
    aggregate = "mean"                 # optional: their scores into one, "first", "mean"
                                       # (default), "median" or "min"
    language = "it"                    # optional: the language of the reading, else page.language
    hidden = ["note"]                  # optional: slide fields the reader never sees, besides
                                       # image, pose, kind, layout, theme, side and source

    [reader_test.profiles.dev-senior]  # one table per ideal reader
    file = "readers/dev-senior.md"     # who they are, from the project root
    threshold = 9                      # optional: criteria, scale, threshold, compare,
                                       # readings and aggregate of its own

In a brief the same keys but `hidden`, and `profiles` is the list of the profiles that read this
post (without it, every profile of the page):

    [reader_test]
    profiles = ["dev-senior", "dev-junior"]
    variants = 3

A value of the brief wins over the profile's, which wins over the page's. Criteria, scale,
threshold and variants have no default: the engine keeps no page's preferences.
"""

import math
import statistics
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .language import LANGUAGES

# The keys of [reader_test] and of the table of a profile.
PAGE_KEYS = (
    "profiles",
    "variants",
    "criteria",
    "scale",
    "threshold",
    "compare",
    "readings",
    "aggregate",
    "language",
    "hidden",
)
PROFILE_KEYS = ("file", "criteria", "scale", "threshold", "compare", "readings", "aggregate")
BRIEF_KEYS = tuple(key for key in PAGE_KEYS if key != "hidden")
# The ways to turn the grid of one reading into its score.
COMPARES = ("sum", "mean")
# The ways to turn the scores of several readings of one text into the score that ranks it.
AGGREGATES = ("first", "mean", "median", "min")
# The slide fields no reader sees: what the engine draws or files, never text.
HIDDEN = ("image", "pose", "kind", "layout", "theme", "side", "source")
# The keys every profile needs from somewhere: itself, the page or the brief.
REQUIRED = ("criteria", "scale", "threshold")


class SettingsError(ValueError):
    """A [reader_test] table or a brief header that does not hold, in one line."""


@dataclass(frozen=True)
class Scale:
    low: float
    high: float
    step: float

    def holds(self, value: object) -> bool:
        """Whether `value` is a number of the scale: within it, on one of its steps."""
        if isinstance(value, bool) or not isinstance(value, int | float):
            return False
        if not self.low <= value <= self.high:
            return False
        steps = (value - self.low) / self.step
        return math.isclose(steps, round(steps), abs_tol=1e-9)

    def values(self) -> list[float]:
        """Every value of the scale, from the lowest."""
        count = round((self.high - self.low) / self.step)
        return [number(self.low + n * self.step) for n in range(count + 1)]

    def as_dict(self) -> dict:
        return {"min": self.low, "max": self.high, "step": self.step}

    def __str__(self) -> str:
        return f"{number(self.low)} to {number(self.high)} in steps of {number(self.step)}"


@dataclass(frozen=True)
class Profile:
    """One ideal reader with its grid: who they are (`text`, from `file`), the criteria they
    score, the scale, the threshold a variant must pass and how the grid becomes a score."""

    name: str
    file: Path
    text: str
    criteria: tuple[str, ...]
    scale: Scale
    threshold: float
    compare: str
    # How many fresh readers read each variant, and how their scores become one.
    readings: int = 1
    aggregate: str = "mean"

    def score(self, scores: Mapping[str, float]) -> float:
        """The score of one reading: the sum or the mean of its grid."""
        total = sum(scores[criterion] for criterion in self.criteria)
        return number(total if self.compare == "sum" else total / len(self.criteria))

    def combined(self, scores: list[float]) -> float:
        """The score of a variant from the scores of its readings, in the order they were
        recorded: the first, their mean, their median or the lowest."""
        if self.aggregate == "first":
            return scores[0]
        if self.aggregate == "min":
            return min(scores)
        if self.aggregate == "median":
            return number(statistics.median(scores))
        return number(sum(scores) / len(scores))

    def maximum(self) -> float:
        """The highest score of the grid: every criterion at the top of the scale."""
        return self.scale.high * (len(self.criteria) if self.compare == "sum" else 1)

    def passes(self, score: float) -> bool:
        """Whether a score makes the variant a finalist for this profile: strictly above."""
        return score > self.threshold

    def describe(self) -> str:
        several = f"; {self.readings} readings, {self.aggregate}" if self.readings > 1 else ""
        return (
            f"{self.name}: {', '.join(self.criteria)}; {self.scale}; {self.compare} > "
            f"{number(self.threshold)}{several} ({self.file.name})"
        )


@dataclass(frozen=True)
class Settings:
    """The effective settings of the reader test of one post."""

    profiles: tuple[Profile, ...]
    variants: int
    language: str
    hidden: tuple[str, ...]
    # Where each value came from, for the messages: the page alone, or the brief too.
    brief: Path | None = None

    def describe(self) -> list[str]:
        source = f" (brief {self.brief})" if self.brief else ""
        lines = [f"variants {self.variants}, language {self.language}{source}"]
        return lines + [f"profile {profile.describe()}" for profile in self.profiles]


def number(value: float) -> float | int:
    """A score as people write it: 9 rather than 9.0."""
    value = round(value, 6)
    return int(value) if float(value).is_integer() else value


def declared(file: Path, table: object) -> dict | None:
    """The [reader_test] table of reelforge.toml `file`, checked in shape (profile files are read
    when a test runs): None without one."""
    if table is None:
        return None
    if not isinstance(table, dict):
        raise SettingsError(f"{file}: reader_test is a table ([reader_test])")
    _known(file, "reader_test", table, PAGE_KEYS)
    _values(file, "reader_test", table)
    profiles = table.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise SettingsError(
            f"{file}: reader_test.profiles is missing: one [reader_test.profiles.<name>] table "
            "per ideal reader, with its file"
        )
    for name, profile in profiles.items():
        where = f"reader_test.profiles.{name}"
        if not isinstance(profile, dict):
            raise SettingsError(f"{file}: {where} is a table with file")
        _known(file, where, profile, PROFILE_KEYS)
        if not isinstance(profile.get("file"), str) or not profile["file"].strip():
            raise SettingsError(
                f"{file}: {where}.file is missing, the file that describes the reader"
            )
        _values(file, where, profile)
        for key in REQUIRED:
            if key not in profile and key not in table:
                raise SettingsError(
                    f"{file}: {where} has no {key}, and [reader_test] has none either"
                )
    hidden = table.get("hidden", [])
    if not isinstance(hidden, list) or not all(_filled(field) for field in hidden):
        raise SettingsError(f"{file}: reader_test.hidden is a list of slide fields")
    if "variants" not in table:
        raise SettingsError(f"{file}: reader_test.variants is missing, how many variants to write")
    return table


def brief_table(brief: Path) -> dict | None:
    """The [reader_test] table of the `+++` header of the Post brief `brief`, if the brief exists
    and has one, checked in shape."""
    if not brief.is_file():
        return None
    lines = brief.read_text().splitlines()
    if not lines or lines[0].strip() != "+++":
        return None
    end = next((n for n in range(1, len(lines)) if lines[n].strip() == "+++"), None)
    if end is None:
        raise SettingsError(f"{brief}: the +++ header is not closed")
    try:
        header = tomllib.loads("\n".join(lines[1:end]))
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{brief}: the header is not TOML ({error})") from error
    table = header.get("reader_test")
    if table is None:
        return None
    if not isinstance(table, dict):
        raise SettingsError(f"{brief}: reader_test is a table ([reader_test])")
    _known(brief, "reader_test", table, BRIEF_KEYS)
    _values(brief, "reader_test", table)
    chosen = table.get("profiles")
    if chosen is not None and (
        not isinstance(chosen, list)
        or not chosen
        or not all(_filled(name) for name in chosen)
        or len(set(chosen)) != len(chosen)
    ):
        raise SettingsError(
            f"{brief}: reader_test.profiles is the list of the profiles that read this post, "
            "without repeats"
        )
    return table


def effective(
    page: dict, brief: dict | None, root: Path, page_language: str, brief_path: Path | None = None
) -> Settings:
    """The settings of one post: the page's, the profile's, then the brief's, with the files of
    the chosen profiles read from `root`."""
    brief = brief or {}
    declared_profiles = page["profiles"]
    chosen = brief.get("profiles", list(declared_profiles))
    unknown = [name for name in chosen if name not in declared_profiles]
    if unknown:
        raise SettingsError(
            f"{brief_path}: the profile «{unknown[0]}» is not in [reader_test.profiles], they "
            f"are {', '.join(declared_profiles)}"
        )
    profiles = []
    for name in chosen:
        own = declared_profiles[name]

        def value(key: str, default: object = None, own: dict = own) -> object:
            return brief.get(key, own.get(key, page.get(key, default)))

        file = root / own["file"]
        if not file.is_file():
            raise SettingsError(f"the profile «{name}» names {file}, which does not exist")
        scale = value("scale")
        profiles.append(
            Profile(
                name=name,
                file=file,
                text=file.read_text().strip(),
                criteria=tuple(value("criteria")),
                scale=Scale(scale["min"], scale["max"], scale["step"]),
                threshold=value("threshold"),
                compare=value("compare", "sum"),
                readings=value("readings", 1),
                aggregate=value("aggregate", "mean"),
            )
        )
    return Settings(
        profiles=tuple(profiles),
        variants=brief.get("variants", page["variants"]),
        language=brief.get("language", page.get("language", page_language)),
        hidden=HIDDEN + tuple(page.get("hidden", ())),
        brief=brief_path if brief else None,
    )


def _known(file: Path, where: str, table: dict, keys: tuple[str, ...]) -> None:
    if unknown := sorted(set(table) - set(keys)):
        raise SettingsError(
            f"{file}: {where}.{unknown[0]} is not a key of {where}, they are {', '.join(keys)}"
        )


def _values(file: Path, where: str, table: dict) -> None:
    """The values of a table of the reader test that are present, each in its shape."""
    if "variants" in table and (
        isinstance(table["variants"], bool)
        or not isinstance(table["variants"], int)
        or table["variants"] < 1
    ):
        raise SettingsError(f"{file}: {where}.variants is a whole number from 1")
    if "criteria" in table:
        criteria = table["criteria"]
        if (
            not isinstance(criteria, list)
            or not criteria
            or not all(_filled(name) for name in criteria)
            or len(set(criteria)) != len(criteria)
        ):
            raise SettingsError(
                f"{file}: {where}.criteria is a list of criterion names, without repeats"
            )
    if "scale" in table:
        scale = table["scale"]
        shape = f"{file}: {where}.scale is {{ min = 0, max = 2, step = 0.5 }}"
        if not isinstance(scale, dict) or set(scale) != {"min", "max", "step"}:
            raise SettingsError(shape)
        if not all(_number(scale[key]) for key in scale):
            raise SettingsError(shape)
        if scale["step"] <= 0 or scale["max"] <= scale["min"]:
            raise SettingsError(f"{shape}: max above min and a step above zero")
        steps = (scale["max"] - scale["min"]) / scale["step"]
        if not math.isclose(steps, round(steps), abs_tol=1e-9):
            raise SettingsError(f"{shape}: the steps go from min to max exactly")
    if "threshold" in table and not _number(table["threshold"]):
        raise SettingsError(f"{file}: {where}.threshold is a number")
    if "compare" in table and table["compare"] not in COMPARES:
        raise SettingsError(f"{file}: {where}.compare is {' or '.join(COMPARES)}")
    if "readings" in table and (
        isinstance(table["readings"], bool)
        or not isinstance(table["readings"], int)
        or table["readings"] < 1
    ):
        raise SettingsError(f"{file}: {where}.readings is a whole number from 1")
    if "aggregate" in table and table["aggregate"] not in AGGREGATES:
        raise SettingsError(f"{file}: {where}.aggregate is {', '.join(AGGREGATES)}")
    if "language" in table and table["language"] not in LANGUAGES:
        raise SettingsError(
            f"{file}: {where}.language is «{table['language']}», they are {', '.join(LANGUAGES)}"
        )


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _filled(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
