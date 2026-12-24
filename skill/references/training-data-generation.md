# Generate training data as the host model

Read the requested effect and choose one recipe below. Ask the browser for `geist_factory_get_skill` with `{"recipe":"syntax"}` or replace syntax with voice, prose or utility. Use `templates[recipe]`. Each example below is a complete set of tool arguments. Send **only** the inner `train` object to `geist_factory_train_webgpu`, then `compile` to `geist_factory_compile_megafont`, then `test` to `geist_factory_test_text`. Await each result in the same tab. The [main skill](../SKILL.md) includes a bridge script.

## Write and check the examples

Use this instruction when generating new data for any of the four recipes.

> Keep the template's object structure, class keys, and numeric settings. Replace each example string with 30 unique space-separated English words for that label. Use ASCII letters only. Give each class several unrelated stems, varied lengths, ordinary exceptions and at least five different endings. Include short positives and long negatives where meaningful. Put six entirely new words or plausible coinages at the end of each group for validation. Keep related variants out of the training portion if testing a new stem. Lowercase before checking for collisions. If a word could fit two groups, replace it in both. Keep the same counts. Return a JSON object without commentary.

The trainer deduplicates within each group and rejects cross-label collisions. It uses the final floor(N / 5) distinct words per group for evaluation. With 24 examples this leaves 20 for training and 4 for evaluation. Never move a missed holdout back into training and reuse the same score. Use fresh held-out material after tuning. Use at most 64 letters per word and 2,048 distinct words total.

To check a generated `train` object before calling a tool, run this in the host.

```js
function validateExamples(train) {
  const groups = train.classes || {
    positive: train.positiveText, negative: train.negativeText
  }
  const seen = new Set()
  const sizes = Object.values(groups).map(text => {
    const list = text.trim().toLowerCase().split(/\s+/)
    for (const word of list) {
      if (!/^[a-z]{1,64}$/.test(word) || seen.has(word)) throw Error(word)
      seen.add(word)
    }
    return list.length
  })
  if (Math.min(...sizes) < 24 || new Set(sizes).size !== 1 || seen.size > 2048)
    throw Error('Use equal groups of 24 to 40 distinct words')
  return sizes
}
```

## Voice or anti-slop

Mark stiff abstractions and keep concrete everyday language plain. Generate positives with varied verbs, nouns and adjectives such as enablement, mobilize and scalable. Add everyday controls like breakfast and neighborhood that challenge length shortcuts. Always include short function words of 2 to 4 letters in `negativeText`, such as `is`, `it`, `we`, `use` and `this`. Without them the classifier can highlight common words it never saw. Keep them in the first four fifths of the list so they are used for training. Test new coinages alongside plain controls. This is a style preference, never an authorship test. Use highlight, strike, redline or ghost.

```json
{
  "train": {
    "name": "my-voice",
    "states": 64,
    "epochs": 120,
    "positiveText": "synergy alignment enablement operationalize scalable seamless actionable optimize ideation strategically incentivize disruptive deployment activation empowerment impactful modernization leverage holistic integration collaboratively transform visibility accelerate hyperalignment synergization deployability ideationally streamlinification ecosystemization",
    "negativeText": "we fix bike bring apples tomorrow is ask menu home tea talk visit book send notes walk bake coffee today friends water share open beach snow lamp grass desk milk",
    "style": "highlight",
    "compact": true
  },
  "compile": {
    "pluginName": "my-voice",
    "mix": [],
    "baseFont": "sans"
  },
  "test": {
    "text": "Try synergization and deployability. Bring milk to the beach.",
    "palette": "light",
    "ss01": false
  }
}
```

## Syntax highlighter

Choose one language or DSL. Use ordinary identifiers for plain, control words and operations for keyword, fixed values for constant, text-bearing fields for string, explanatory words for comment and type names for entity. Generate 24 or more per group. For SQL put select in keyword and null in constant. For Rust put match in keyword and Result in entity. Resolve ambiguous tokens consistently. This is a case-folded word classifier. It cannot parse grammar or determine whether a token sits inside quotes. Reserve punctuation and mixed-case syntax for the test sample.

```json
{
  "train": {
    "name": "my-syntax",
    "states": 64,
    "epochs": 120,
    "classes": {
      "plain": "the we you that is a it by and at in to of with from or this on as our for did they was",
      "keyword": "return import export assert await repeat yield default select insert format print convert inspect update delete create raise match defer redirect collect extract reject",
      "constant": "true false none undefined null infinite negative positive finite absolute empty inactive active native negativezero immutable optional disabled invalid enabled positivezero unbounded definite relative",
      "string": "message filename displayname username pathname greeting title subtitle caption heading textlabel stringvalue description stringliteral hostname surname nickname firstname lastname fullname shortname longname typename fieldname",
      "comment": "probably possibly typically approximately usually essentially presumably potentially generally apparently occasionally roughly actually basically practically unlikely supposedly allegedly uncertainly arguably reportedly unexpectedly surprisingly frequently",
      "entity": "UserManager EventHandler DataLoader FileReader StreamWriter DataProcessor NetworkAdapter RouteBuilder TokenParser ViewRenderer CacheManager QueueHandler TextReader LogWriter JsonLoader MailProcessor LinkBuilder SchemaParser ImageLoader RecordWriter QueryParser ImageRenderer FileManager ListBuilder"
    },
    "compact": true
  },
  "compile": {
    "pluginName": "my-syntax",
    "mix": [],
    "baseFont": "mono"
  },
  "test": {
    "text": "Inspect the queryparser and return false.\nExport the fieldname with a listbuilder.",
    "palette": "light",
    "ss01": false
  }
}
```

## Prose reader with CodeShape

Give CodeShape the punctuation, numbers, logic words, handles and quotes. Use learned keyword for decisions, comment for tentative wording and entity for named components. Include neutral connective words and unstyled verbs in plain. Use lowercase independent probes to distinguish learned colors from CodeShape's capitalization rules. If the reader only needs the built-in behavior, compile just `{"mix":["codeshape"],"baseFont":"sans"}` and skip fitting.

```json
{
  "train": {
    "name": "my-prose",
    "states": 64,
    "epochs": 120,
    "classes": {
      "plain": "we you the plan cost ready team go test look see show stop start on in at and of our build check send take",
      "keyword": "confirm review decide approve reject inspect compare assess measure evaluate consider investigate verify validate demonstrate propose prioritize clarify recommend implement examine resolve revise reconsider",
      "comment": "apparently allegedly plausibly tentatively presumably potentially generally possibly typically likely conceivably approximately ordinarily reportedly theoretically arguably nominally provisionally normally seemingly unexpectedly occasionally probably usually",
      "entity": "UserManager EventHandler DataLoader FileReader StreamWriter DataProcessor NetworkAdapter RouteBuilder TokenParser ViewRenderer CacheManager QueueHandler TextReader LogWriter JsonLoader MailProcessor LinkBuilder SchemaParser ImageLoader RecordWriter QueryParser ImageRenderer FileManager ListBuilder"
    },
    "compact": true
  },
  "compile": {
    "pluginName": "my-prose",
    "mix": [
      "codeshape"
    ],
    "baseFont": "sans"
  },
  "test": {
    "text": "If API usage is 95%, review the queryparser.\nHowever, the estimate is \"tentative\" (roughly $40).",
    "palette": "light",
    "ss01": false
  }
}
```

## Utility mega-font

Generate a voice model, then combine it with six explicit plugins. Reserve an exact phrase for redline and a distinct unseen word for the learned style. The example uses the default redline word synergy. For a custom marker add `"words":["follow up","urgent"]` and `"style":"redline"` to compile and include those phrases in test text. Try mono instead of sans or choose a local font in the picker before using custom. Verify swatches, shortcuts, a chart, spoiler concealment, an exact marker, CodeShape and the new model in a single textarea. Repeat with palette reveal and ss01 true.

```json
{
  "train": {
    "name": "my-utility",
    "states": 64,
    "epochs": 120,
    "positiveText": "synergy alignment enablement operationalize scalable seamless actionable optimize ideation strategically incentivize disruptive deployment activation empowerment impactful modernization leverage holistic integration collaboratively transform visibility accelerate hyperalignment synergization deployability ideationally streamlinification ecosystemization",
    "negativeText": "we fix bike bring apples tomorrow is ask menu home tea talk visit book send notes walk bake coffee today friends water share open beach snow lamp grass desk milk",
    "style": "highlight",
    "compact": true
  },
  "compile": {
    "pluginName": "my-utility",
    "mix": [
      "hex",
      "shortcuts",
      "sparkline",
      "spoilers",
      "redline",
      "codeshape"
    ],
    "baseFont": "sans"
  },
  "test": {
    "text": "If API usage is 95%, ask @alex.\nTry #FF4F00 or use [Cmd]+[K].\nThis week [2,5,8,4,9] went up.\nSkip synergy and synergization. ||Draft||",
    "palette": "light",
    "ss01": false
  }
}
```

## Read results and recover

- If training rejects a duplicate, replace the named word in one class, check counts and retry. Use identifiers of 1 to 48 letters, digits, hyphens or underscores, distinct from built-in plugin keys. Keep `train.name` and `compile.pluginName` identical.
- Check `backend`, `initialLoss`, `finalLoss`, `correct` and `validationCount`. A lower loss describes the continuous model. Held-out accuracy uses the final quantized model. Its finite states can merge words with different intended labels.
- Check `verified` and `cursorPreserved` for shaping, and compare the intended and predicted labels separately. A verified font can still make prediction errors. If a word says earlier plugin, test with the neural model alone. For exact names, prefer redline rules.
- Save downloads before building the next recipe. Preserve model JSON for future sessions. Within this tab, referencing pluginName saves tokens and avoids transmitting transition matrices to the host.
