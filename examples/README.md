# Examples

What a new project needs to make its first post with nothing else: a brand pack, a source of
facts and a post. `tests/test_init.py` runs the whole path on them, from an empty folder.

| Path | What it is |
| --- | --- |
| `brand/` | the example brand pack, «Plain Money»: no presenter, no blocks or models of its own |
| `facts/from_file.py` | an example source of facts: reads the facts of a post from a local JSON file |
| `facts/facts.json` | the facts it reads, one entry per post identifier |
| `posts/compound-interest/copy.json` | the texts of an explainer post on those facts, in English |
| `posts/week-in-review/copy.json` | the texts of a news recap (`--page-type news-recap`) on those facts, in English |

## The brand pack

`brand/brand.toml` has the three required tables and one optional:

- `[identity]`: the name and the logo (`mark.svg`, an SVG with its viewBox, coloured by the
  `--mark-fill` and `--mark-outline` variables of the formats);
- `[style]`: the tokens (`tokens.css`, the CSS roles the engine blocks read) and the two fonts,
  Space Grotesk for the titles and Inter for the text, both under the SIL Open Font License
  (`fonts/OFL-*.txt`); no effects, music or voiceover (a fully silent reel);
- `[texts]`: the hashtags, the closing line of the captions, the emoji, the phrases to avoid and
  the voice file (`voice.md`, relative to the pack folder);
- `[knowledge]`: the project files the skills read, here only `niche` (`knowledge/niche.md`).

Without `[presenter]` the blocks remove her; without `[models]` the posts are explainers, the
engine model (`"format": "explainer"` in copy.json). Like every brand pack, its paths are relative
to the project root: they start with `brand/`, and `reelforge init --brand-from examples/brand`
moves them to the brand folder of the new project.

## The source of facts

`python3 facts/from_file.py <facts.json> <post-id>` prints the facts of `<post-id>` as JSON, the
contract of a `facts_command` (`reelforge facts` appends the post identifier and reads stdout).
The file is a JSON object, one entry per post identifier, each with at least `name` and
`research`, the list of facts with their source:

```json
{
  "compound-interest": {
    "name": "Compound interest",
    "research": [{"fact": "100 saved each month at 5% a year become about 15,500 after 10 years",
                  "url": "https://www.example.org/compound-interest-calculator"}]
  }
}
```

An identifier that is not in the file stops the command with the ones that are. Standard library
only, Python 3.9 or later, so the system `python3` runs it.

## From an empty folder to the first post

From the folder of the new project, with `<engine>` a checkout of this repository (or the root of
the installed plugin):

```sh
reelforge init --language en --brand-from <engine>/examples/brand \
  --post-type explainer \
  --facts-command "explainer=python3 <engine>/examples/facts/from_file.py <engine>/examples/facts/facts.json"
reelforge facts explainer compound-interest     # content/drafts/compound-interest/facts.json
cp <engine>/examples/posts/compound-interest/copy.json content/drafts/compound-interest/
reelforge check compound-interest
reelforge fill compound-interest                # out/compound-interest/carousel/ and reel/
reelforge render compound-interest              # then reel.mp4, post-N.jpg and caption.txt
```
