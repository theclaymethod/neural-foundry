# Recipes and CLI

Run from an installed checkout. The commands below use POSIX shell syntax.

```sh
geist-foundry build [--mix KEY ...] [--base sans|mono|PATH] [--name NAME] [--out DIR] \
  [--words WORD ...] [--style redline|highlight|ghost|strike|wavy] [--case fold|exact|title] \
  [--rewrites 'WORD = SUGGESTION !!' ...] [--corrections 'TYPO = WORD' ...]
geist-foundry train --positive FILE --negative FILE --name NAME \
  [--states N] [--style redline|highlight|ghost|strike] [--out DIR] \
  [--eval-positive FILE --eval-negative FILE]
geist-foundry test
geist-foundry serve [--port 8930]
```

Build defaults to the first seven keys below, Sans, Geist Mega, dist/, redline and case folding. Quote a multiword phrase as a single argument. The default words are `leverage`, `circle back` and `synergy`. Case `title` matches the title-cased phrase. The output stem is the lowercased family with spaces replaced by hyphens.

| Key | Example | Priority |
| --- | --- | ---: |
| spoilers | `\|\|hidden text\|\|` | 0 |
| shortcuts | `[Cmd]+[K]`, `[Shift]`, `[Enter]` | 10 |
| sparkline | `[2,4,7,3,9]`, line via allocated set | 11 |
| hex | `#0a0`, `#FF4F00` | 12 |
| redline | `circle back` | 40 |
| codeshape | If API usage is 95% | 45 |
| neural_slop or neural:NAME | `hyperalignment` | 60 |

The font programs use zero-width marks as registers and draw with anchored marks.

| Key | Syntax |
| --- | --- |
| calculator | `12*14=`, `7+5=`, `9-4=`, `26mi=`, `20C=`, `7kg=` |
| tasks | `[x]`, `[ ]`, then `[=]` for the count |
| rewrites | phrases from `--rewrites`, one to three `!` for severity |
| autocorrect | typos from `--corrections`, each at least as long as its word |
| meter, rgb, tint | `72%`, `#ecd17a=`, `red roses` |
| invariants | `inv n<3 \| n=0 -> inc -> dec -> reset ?` |
| pet | `pet: feed play nap` |
| automaton | `rule0:` to `rule255:` followed by 0s and 1s |
| maze | `maze: ` followed by w, a, s, d |
| tokens, bionic | any words |

## Train a reusable classifier

```sh
d=examples/train_data/human_vs_corposlop
geist-foundry train --positive "$d/positive.txt" --negative "$d/negative.txt" \
  --eval-positive "$d/unseen-positive.txt" --eval-negative "$d/unseen-negative.txt" \
  --name slop-detector --states 64 --style highlight
geist-foundry build --mix spoilers hex shortcuts sparkline redline neural:slop-detector \
  --base mono --name "Geist Mega"
```

Training defaults to 64 states and highlight. Use a name containing letters, digits, underscores or hyphens. The trainer extracts ASCII letter runs, folds case and treats each word as a labeled example. Keep both labels disjoint. Files with repeated words give them more weight. Use small, representative lists. The NumPy trainer uses full batches and pads to the longest word. Both optional evaluation files must be disjoint from training.

The JSON in `plugins/` contains version, name, style, transition rows and binary head. Load another location with `neural:path/to/name.json`. Use the CLI to mix a saved model or the [WebMCP bridge](browser-training.md) to compile its JSON directly.

## Python contract

`SmartFontPlugin(name, priority, emit, palette={}, sets=(), model=None)` accepts a callable `emit(compiler, ink, tags)`. Supply a unique name. Lower priorities run first, with ties in input order. Name palette roles locally and give each a tuple of light, optional dark and optional reveal hex values (RGB or RGBA). The compiler supplies the corresponding CPAL indices and assigned stylistic tags. One example paints question marks only when its switch is on.

```python
from geist_factory import SmartFontPlugin, build, recipe
from geist_factory.primitives.word_rules import word_rules
from geist_factory.shaping import Shaper

def emit(c, ink, tags):
    painted = c.paint("?", "strike", ink["correction"])
    c.mapping([(c.cmap["?"], painted)], feature=tags["review"])

review = SmartFontPlugin("questions", 30, emit,
                         {"correction": ("db351b", "fe9b86")}, ("review",))
m = build([recipe("sparkline"), review, word_rules(["due today"], "highlight")],
          name="Review Copy")
tag = next(k for k, v in m["sets"].items() if v == "questions.review")
s = Shaper("dist/review-copy.woff2")
assert s.shape("?", **{tag: True}) != s.shape("?")
```

Use `c.group(glyphs)` or `c.chars(text)` for unique classes. `c.mapping(pairs)` creates a nested lookup and returns its name. Supply `feature="calt"` for unconditional application. `c.lookup(rules)` registers contextual feature syntax in calt. `c.clone(character, [(outline, palette_index), ...])` preserves advances. Build outlines with `c.rect` and `c.shape` on a 1000-unit grid. A layer index of 65535 uses foreground ink. Only match original glyphs unless you intentionally transform an earlier plugin's output.

## Syntax highlighters and custom fonts

Use `codeshape` on its own for deterministic prose coloring. It recognizes logic words, numbers with simple units, double-quoted text, backtick spans, parentheses, hedges, handles, mixed-case identifiers and capitals. It runs at priority 45, after explicit word rules and before neural inference. The reader needs the compiled font and CSS only.

Use labeled files for a learned highlighter. Each repeated `--class LABEL=FILE` supplies a word corpus. Include `plain` plus one to five of `keyword`, `constant`, `string`, `comment` and `entity`. The class names select light and dark syntax colors. Use `--style` only for binary training. The binary evaluation switches are unavailable in class mode.

```sh
d=examples/train_data/syntax
geist-foundry train --name syntax --states 64 \
  --class plain=$d/plain.txt --class keyword=$d/keyword.txt \
  --class constant=$d/constant.txt --class comment=$d/comment.txt \
  --class entity=$d/entity.txt
geist-foundry build --base geist_factory/assets/JetBrainsMono.ttf \
  --mix codeshape shortcuts hex neural:syntax --name "Syntax Notes"
```

Folders `prose` and `legal` in `examples/train_data/` hold the other two word lists shown in Train. The `legal` folder is binary and suits `--style redline`.

The SDK accepts the same base path through `build(plugins, base=path)`. Use a licensed TTF, OTF or WOFF2 with printable ASCII. Base advances and units per em drive the painters. To train with NumPy, call `train("", "", "syntax", classes={"plain": "we the you", "keyword": "push pop yield"})` from `geist_factory.primitives.neural_fsm`, then wrap the result with `neural_fsm(model)`. Version 1 exports hold a binary head and a style. Version 2 exports hold ordered class names with plain at index zero and one integer class index per state. Both formats use one 26-column transition row per state. Version 3 exports from the browser hold forward and backward voting heads. Version 4 adds a phrase automaton for sentence memory.
