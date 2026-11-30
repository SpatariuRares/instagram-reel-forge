#!/usr/bin/env python3
"""Rank the collected reels by how far they beat the median of their own account.

Raw views prove nothing: 400,000 views on an account of two million is a quiet Tuesday, on an
account of four thousand it is a discovery. Here the reels are sorted by the multiplier
(views / median of the account) and each hook gets the names of the hook formulas it uses.

Input: a TSV file with a header. Required columns: account, median, views, hook. Optional:
metric (views or likes: which number is in `views`), type (news, story, explainer, hiring, meme,
interview, other), motion (yes/no: something moves in the first second), url, and a pair of
columns for each other metric: `saves` with `saves_median`, `shares` with `shares_median`,
`profile_visits` with `profile_visits_median`.

The ranking metric is the main metric of the page type (`page.preset.metric`): saves on an
educational page, so the multiplier is saves / saves_median. Without its two columns the reels are
ranked by views, and the script says so on stderr. `--metric` overrides it (`--metric views` is
today's ranking), and a metric given that way must have its columns. When reelforge is not read
(below), the ranking is by views unless `--metric` says otherwise.

The report goes to the `swipe` file of the project (`knowledge.swipe` of `reelforge info --json`)
and is written in the content language (`page.language`); `--out`, `--print` and `--language`
override them, and with both `--language` and `--out` (or `--print`) reelforge is not needed.

    python3 multiplier.py collected.tsv               # the swipe file of the project
    python3 multiplier.py collected.tsv --print       # only the report, on stdout
    python3 multiplier.py collected.tsv --out swipe.md --language en
    python3 multiplier.py collected.tsv --metric views

Standard library only, Python 3.9 or later: it runs with the system python3.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

SIGNAL_THRESHOLD = 3.0
MIN_REELS, MIN_ACCOUNTS = 30, 6
# The metric of today's ranking: the `views` column against the `median` one.
DEFAULT_METRIC = "views"

# The hook formulas, by content language. A hook may use more than one. The keys are the same in
# every language; the report shows the label of `LABELS`.
_EN_NUMBERS = (
    r"two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|hundred|thousand"
    r"|million\w*|billion\w*"
)
_IT_NUMBERS = (
    r"due|tre|quattro|cinque|sei|sette|otto|nove|dieci|venti|trenta|cento|mille"
    r"|milion\w*|miliard\w*"
)
PATTERNS = {
    "en": {
        "number": rf"\d|\b({_EN_NUMBERS})\b",
        "question": r"\?",
        "contrast": (
            r"\b(but actually|instead|forget|you think|nobody tells you|isn't .+ it's"
            r"|not .+ but|the opposite)\b"
        ),
        "you": r"\b(you|your|you're|yours|you've|forgot)\b",
        "pointer": r"^(here's|here is|this|these|how|why|what|the reason)\b",
        "story": (
            r"\b(used to|was|(founded|closed|sold|quit|lost) (a|an|the|his|her|their|its)"
            r"|ended up|became)\b"
        ),
        "news": r"\b(acquir\w*|round|raise[sd]?|raising|funding|shuts? down|launch\w*|ipo)\b",
        "myth": r"\b(myth|false|you don't need|don't need|never)\b",
    },
    "it": {
        "number": rf"\d|\b({_IT_NUMBERS})\b",
        "question": r"\?",
        "contrast": (
            r"\b(e invece|invece|altro che|pensi a|nessuno ti dice|non è .+ ma|al contrario)\b"
        ),
        "you": r"\b(hai|sei|ti|tuo|tua|tuoi|tue|puoi|vuoi|scordato)\b",
        "pointer": r"^(ecco|questo|questa|questi|come|perch[eé]|cosa|il motivo)\b",
        "story": (
            r"\b(faceva|era|ha (fondato|chiuso|venduto|lasciato|perso)"
            r"|è (finit|andat|diventat))"
        ),
        "news": r"\b(acquisit|round|raccolt|chiude|chiuso|lancia|lanciato|quotat)",
        "myth": r"\b(mito|falso|non serve|non ti serve|mai)\b",
    },
}
FORMULAS = {
    language: {name: re.compile(rx, re.IGNORECASE) for name, rx in patterns.items()}
    for language, patterns in PATTERNS.items()
}
LABELS = {
    "en": {name: name for name in PATTERNS["en"]},
    "it": {
        "number": "cifra",
        "question": "question",
        "contrast": "contrasto",
        "you": "tu-quotidiano",
        "pointer": "rimando",
        "story": "storia",
        "news": "notizia",
        "myth": "mito",
    },
}
# The fixed texts of the report, by content language.
TEXTS = {
    "en": {
        "title": "# Swipe file: {reels} reels, {accounts} accounts",
        "small": (
            "> Small sample ({reels} reels, {accounts} accounts; at least {min_reels} and "
            "{min_accounts} are needed): what follows is a hypothesis, not a rule."
        ),
        "strong": "## Above {threshold:.0f}x the median of their own account",
        "untagged": "no formula",
        "none": "- None: below 1.5x is a normal day for that account and teaches nothing.",
        "formulas": "## Formulas: top against bottom (upper and lower third)",
        "formula": "- `{label}`: {top}/{top_n} at the top, {bottom}/{bottom_n} at the bottom",
        "group": "- {value}: {n} reels, median multiplier {median:.1f}x",
        "type": "Type of content",
        "motion": "Something moves in the first second",
        "unmatched": "## Hooks without a formula ({n}): to read by hand",
        "footer": (
            "The formulas come from a regex: a name is not a proof. A formula is a result only "
            "if it shows up in several accounts, not in one."
        ),
    },
    "it": {
        "title": "# Swipe file: {reels} reel, {accounts} account",
        "small": (
            "> Campione piccolo ({reels} reel, {accounts} account; ne servono almeno "
            "{min_reels} e {min_accounts}): quello che segue è un'ipotesi, non una regola."
        ),
        "strong": "## Sopra {threshold:.0f}x la mediana del proprio account",
        "untagged": "senza formula",
        "none": (
            "- Nessuno: sotto 1,5x è il giorno normale di quell'account e non insegna niente."
        ),
        "formulas": "## Formule: cima contro fondo (terzo superiore e inferiore)",
        "formula": "- `{label}`: {top}/{top_n} in cima, {bottom}/{bottom_n} in fondo",
        "group": "- {value}: {n} reel, moltiplicatore mediano {median:.1f}x",
        "type": "Tipo di contenuto",
        "motion": "Qualcosa si muove nel primo secondo",
        "unmatched": "## Ganci senza formula ({n}): da leggere a mano",
        "footer": (
            "Le formule le assegna una regex: un nome non è una prova. Una formula è un "
            "risultato solo se compare in più account, non in uno."
        ),
    },
}


class Stop(Exception):
    """A reason to stop, in one line."""


def hook_formulas(hook: str, language: str) -> list[str]:
    """The formula keys that `hook` uses, in the order of `PATTERNS`."""
    return [name for name, rx in FORMULAS[language].items() if rx.search(hook)]


def metric_columns(metric: str) -> tuple[str, str]:
    """The column with the number of each reel for `metric`, and the one with its account median:
    `views` and `median` for views, `saves` and `saves_median` for saves."""
    return metric, "median" if metric == DEFAULT_METRIC else f"{metric}_median"


def missing_columns(rows: list[dict], metric: str) -> list[str]:
    """The columns that ranking by `metric` needs and the header of `rows` lacks, sorted."""
    return sorted({"account", "hook", *metric_columns(metric)} - set(rows[0]))


def read_rows(path: Path) -> list[dict]:
    """The rows of the TSV, by column name; a file without rows stops."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
    except OSError as e:
        raise Stop(f"cannot read {path}: {e.strerror}") from e
    if not rows:
        raise Stop(f"{path} has no reels")
    return rows


def read_reels(path: Path, language: str, metric: str = DEFAULT_METRIC) -> list[dict]:
    """The reels of the TSV, ranked by `rank`."""
    return rank(path, read_rows(path), language, metric)


def rank(path: Path, rows: list[dict], language: str, metric: str) -> list[dict]:
    """The reels of `rows`, with their multiplier by `metric` and their formulas, the strongest
    first. A row without numbers, or with a median of zero, is skipped."""
    column, baseline = metric_columns(metric)
    missing = missing_columns(rows, metric)
    if missing:
        raise Stop(f"{path}: missing columns: {', '.join(missing)}")
    reels = []
    for row in rows:
        # A short row has None in the missing cells. One exception only: ruff, at the engine's
        # Python, would drop the parentheses of a tuple and break the system python3.
        try:
            count, median = float(row[column] or ""), float(row[baseline] or "")
        except ValueError:
            continue
        if median <= 0:
            continue
        # The `metric` column names the number in `views`: likes, when views are not shown.
        unit = (row.get("metric") or metric) if metric == DEFAULT_METRIC else metric
        formulas = hook_formulas(row["hook"] or "", language)
        reels.append(
            {**row, "count": count, "unit": unit, "mult": count / median, "formulas": formulas}
        )
    if not reels:
        raise Stop(f"{path}: no row has numbers in {column} and {baseline}")
    return sorted(reels, key=lambda r: r["mult"], reverse=True)


def _counts(group: list[dict]) -> Counter:
    return Counter(f for r in group for f in r["formulas"])


def top_vs_bottom(reels: list[dict], language: str) -> list[str]:
    """How often each formula shows up in the upper third against the lower third."""
    text, labels = TEXTS[language], LABELS[language]
    third = max(1, len(reels) // 3)
    top, bottom = reels[:third], reels[-third:]
    top_counts, bottom_counts = _counts(top), _counts(bottom)
    return [
        text["formula"].format(
            label=labels[f],
            top=top_counts[f],
            top_n=len(top),
            bottom=bottom_counts[f],
            bottom_n=len(bottom),
        )
        for f in PATTERNS[language]
        if top_counts[f] or bottom_counts[f]
    ]


def by_field(reels: list[dict], field: str, language: str) -> list[str]:
    """The median multiplier of each value of `field`, the highest first."""
    groups = defaultdict(list)
    for r in reels:
        if r.get(field):
            groups[r[field]].append(r["mult"])
    ranked = sorted(groups.items(), key=lambda kv: -statistics.median(kv[1]))
    return [
        TEXTS[language]["group"].format(value=k, n=len(v), median=statistics.median(v))
        for k, v in ranked
    ]


def report(reels: list[dict], language: str) -> str:
    """The swipe file: the strong reels, the formulas at the top against the bottom, the
    multiplier by type and by motion, and the hooks no formula matched."""
    text, labels = TEXTS[language], LABELS[language]
    accounts = {r["account"] for r in reels}
    out = [text["title"].format(reels=len(reels), accounts=len(accounts)), ""]
    if len(reels) < MIN_REELS or len(accounts) < MIN_ACCOUNTS:
        small = text["small"].format(
            reels=len(reels),
            accounts=len(accounts),
            min_reels=MIN_REELS,
            min_accounts=MIN_ACCOUNTS,
        )
        out += [small, ""]
    out.append(text["strong"].format(threshold=SIGNAL_THRESHOLD))
    strong = [r for r in reels if r["mult"] >= SIGNAL_THRESHOLD]
    for r in strong[:15]:
        tag = ", ".join(labels[f] for f in r["formulas"]) or text["untagged"]
        link = f" {r['url']}" if r.get("url") else ""
        out.append(
            f"- {r['mult']:.1f}x {r['account']} ({int(r['count'])} {r['unit']}): «{r['hook']}» "
            f"[{tag}]{link}"
        )
    if not strong:
        out.append(text["none"])
    out += ["", text["formulas"], *top_vs_bottom(reels, language)]
    for field in ("type", "motion"):
        lines = by_field(reels, field, language)
        if lines:
            out += ["", f"## {text[field]}", *lines]
    unmatched = [r for r in reels if not r["formulas"]]
    out += ["", text["unmatched"].format(n=len(unmatched))]
    out += [f"- {r['mult']:.1f}x {r['account']}: «{r['hook']}»" for r in unmatched]
    out += ["", text["footer"]]
    return "\n".join(out) + "\n"


def project_info() -> dict:
    """`reelforge info --json` of the project of the current folder."""
    try:
        done = subprocess.run(
            ["reelforge", "info", "--json"], capture_output=True, text=True, check=False
        )
    except FileNotFoundError as e:
        raise Stop("the reelforge command is not on PATH") from e
    if done.returncode:
        lines = done.stderr.strip().splitlines() or [f"exit status {done.returncode}"]
        raise Stop(f"reelforge info: {lines[-1]}")
    return json.loads(done.stdout)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("tsv", type=Path, help="the collected reels")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--out", type=Path, help="write here instead of the swipe file")
    where.add_argument("--print", action="store_true", help="only print the report")
    p.add_argument("--language", choices=sorted(PATTERNS), help="instead of page.language")
    p.add_argument("--metric", help="rank by this column instead of page.preset.metric")
    args = p.parse_args(argv)
    try:
        info = None
        if args.language is None or not (args.out or args.print):
            info = project_info()
        language = args.language or info["page"]["language"]
        if language not in PATTERNS:
            raise Stop(f"no hook formulas for the content language {language!r}")
        out = args.out
        if out is None and not args.print:
            swipe = info.get("knowledge", {}).get("swipe")
            if swipe is None:
                raise Stop(
                    'knowledge.swipe is not declared: add swipe = "<file>" to the [knowledge] '
                    "table of brand.toml, or pass --out"
                )
            out = Path(swipe["path"])
        rows = read_rows(args.tsv)
        # The metric of the user, as given; else the main metric of the page type when the
        # project is read, falling back to views when the data has no columns for it.
        metric = args.metric or (info["page"]["preset"]["metric"] if info else DEFAULT_METRIC)
        lacking = [c for c in metric_columns(metric) if c in missing_columns(rows, metric)]
        if lacking and args.metric is None and metric != DEFAULT_METRIC:
            print(
                f"multiplier: no {' and '.join(lacking)} column{'s' * (len(lacking) > 1)} for "
                f"{metric}, the main metric of the page type: ranked by {DEFAULT_METRIC}",
                file=sys.stderr,
            )
            metric = DEFAULT_METRIC
        text = report(rank(args.tsv, rows, language, metric), language)
    except Stop as e:
        print(f"multiplier: {e}", file=sys.stderr)
        return 1
    if out is None:
        print(text, end="")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
