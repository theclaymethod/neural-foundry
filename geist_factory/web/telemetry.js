// Chromium shapes text with HarfRust, which stops a run that does too much work
// and silently drops the lookups it had left. HarfRust 0.16.0 allows a run 4,096
// operations per character and never fewer than 65,536. It charges a pass one
// operation for every 16 glyphs, a nested lookup one, and a match one for each
// glyph it skips. HarfBuzz charges none of these, so it still shapes such a run.
// This prices the passes HarfBuzz reports the way HarfRust would, assuming a
// matching pass skips every glyph its flag hides once. It is an estimate.
import * as hb from './index.mjs'

const PER_CHARACTER = 4096
const FLOOR = 65536
const buffer = new hb.Buffer()
let skips, table, characters, spent, pass
buffer.setMessageFunc((_buffer, _font, message) => {
  if (message.startsWith('start table ')) table = skips[message.slice(12, 16)]
  else if (message.startsWith('start lookup ')) {
    const glyphs = buffer.getLength()
    const marks = Math.max(0, glyphs - characters)
    const hides = +(table?.[parseInt(message.slice(13))] ?? 0)
    pass =
      (glyphs >> 4) + (hides & 1 ? marks : 0) + (hides & 2 ? glyphs - marks : 0)
    spent += pass
  } else if (message.startsWith('skipped lookup ')) spent -= pass
  else if (message.startsWith('start recursing ')) spent++
  return true
})

function share(font, features, line) {
  buffer.clearContents()
  buffer.addText(line)
  buffer.guessSegmentProperties()
  characters = buffer.getLength()
  spent = 0
  hb.shape(font, buffer, features)
  return spent / Math.max(PER_CHARACTER * characters, FLOOR)
}

// Each line is its own shaping run. The reading is the heaviest line's share
// of its limit, and a line is priced once for as long as the font stays.
export function meter(font, features, lookups) {
  const known = new Map()
  return (text) => {
    skips = lookups
    let worst = 0
    for (const line of text.split('\n')) {
      if (!known.has(line)) known.set(line, share(font, features, line))
      worst = Math.max(worst, known.get(line))
    }
    return worst
  }
}
