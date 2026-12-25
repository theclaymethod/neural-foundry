// Trains the discrete heads in heads.wgsl, then writes out their integer form.
// The CPU engine mirrors the shader for browsers that lack WebGPU.
const B = 3,
  S = 2 ** B,
  O = 7,
  LINK = 26 * B,
  SHIFT = LINK + B * B,
  VOTE = SHIFT + B,
  HEAD = VOTE + S * O,
  CODES = O + 1,
  LETTERS = 2 + CODES,
  STATES = 8,
  K = 6,
  ROW = STATES + K,
  TABLES = STATES * CODES * ROW,
  CELL = STATES + CODES,
  SMOOTH = 0.05
export const LIMIT = 63
const SHARE = 0.6,
  HARD = 3,
  REVIEW = 3,
  INSIST = 1.5

// The last fifth of a list never trains. It scores the finished font.
export const holdout = (rows, least) =>
  rows.length < least ? [] : rows.splice(-Math.floor(rows.length / 5))
export const words = (text) => text.toLowerCase().match(/[a-z]+/g) || []
const encode = (word) => Array.from(word, (c) => c.charCodeAt(0) - 97)

// The font keeps each total on a mark, and that mark counts from -63 to 63.
const add = (a, b) => Math.max(-LIMIT, Math.min(LIMIT, a + b))
function elect(model, word) {
  const letters = encode(word),
    totals = [...model.bias]
  const read = (head, order) => {
    const state = order.reduce((s, c) => head.next[s][c], 0)
    head.votes[state].forEach((v, k) => {
      totals[k] = add(totals[k], v)
    })
  }
  for (const head of model.forward) read(head, letters)
  const reversed = letters.toReversed()
  for (const head of model.backward) read(head, reversed)
  return totals.reduce(
    (best, v, k) => (v > (best ? totals[best - 1] : 0) ? k + 1 : best),
    0,
  )
}

export function classify(model, word) {
  if (model.version >= 3) return elect(model, word.toLowerCase())
  const state = encode(word.toLowerCase()).reduce(
    (s, c) => model.transition[s][c],
    0,
  )
  return model.head[state]
}

// The compiled font splits text by the same two rules.
export const clauses = (text) =>
  text
    .split(/[.,;:!?\n]/)
    .map(words)
    .filter((clause) => clause.length)

export function verdicts(model, clause) {
  let state = 0
  return clause.map((word) => {
    state = model.phrases[state][elect(model, word)]
    return model.head[state]
  })
}

export const hardware = (async () => {
  if (!navigator.gpu) return { backend: 'cpu', adapter: 'CPU fallback' }
  const gpu = await navigator.gpu.requestAdapter()
  if (!gpu || gpu.info?.isFallbackAdapter)
    return { backend: 'unavailable', adapter: 'No hardware adapter' }
  const { vendor, architecture, description } = gpu.info || {}
  return {
    backend: 'webgpu',
    adapter:
      description ||
      [vendor, architecture].filter(Boolean).join(' ') ||
      'WebGPU',
    gpu,
  }
})()
const shader = await (await fetch('./heads.wgsl')).text()
const everyday = words(await (await fetch('./everyday.json')).json())

function initial(heads, seed) {
  const next = () => {
    let t = (seed = (seed + 0x6d2b79f5) | 0)
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  const normal = (size) =>
    size * Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next())
  const w = new Float32Array(heads * HEAD + O + TABLES)
  for (let g = 0; g < heads; g++)
    for (let j = 0; j < HEAD; j++)
      w[g * HEAD + j] =
        j < LINK
          ? normal(0.6)
          : j < SHIFT
            ? normal(0.3) + ((j - LINK) % (B + 1) ? 0 : 0.9)
            : normal(j < VOTE ? 0.3 : 0.1)
  const tables = heads * HEAD + O
  for (let j = 0; j < TABLES; j++) {
    const state = Math.floor(j / (CODES * ROW))
    w[tables + j] = normal(0.3) + (j % ROW === state ? 1 : 0)
  }
  return w
}

// A label leaves a little room for doubt. A teacher supplies its own odds.
const aim = (label, n) =>
  Array.from(
    { length: n },
    (_, k) => (1 - SMOOTH) * Number(k === label) + SMOOTH / n,
  )

// items: [letters, target, weight]. phrases: [word indexes, label, weight].
function pack({ items, phrases, width }) {
  const stride = (width ?? Math.max(...items.map(([x]) => x.length))) + LETTERS,
    length = phrases.length
      ? Math.max(...phrases.map(([x]) => x.length)) + 3
      : 0
  const phraseAt = items.length * stride,
    usesAt = phraseAt + phrases.length * length
  const uses = items.map(() => [])
  phrases.forEach(([x], i) =>
    x.forEach((word, t) => uses[word].push(i * length + t)),
  )
  const data = new Uint32Array(usesAt + items.length + 1 + uses.flat().length),
    floats = new Float32Array(data.buffer)
  items.forEach(([x, target, weight], i) => {
    data[i * stride] = x.length
    floats.set([weight, ...target], i * stride + 1)
    data.set(x, i * stride + LETTERS)
  })
  phrases.forEach(([x, label, weight], i) => {
    const at = phraseAt + i * length
    data.set([x.length, label, 0, ...x], at)
    floats[at + 2] = weight
  })
  let at = usesAt + items.length + 1
  uses.forEach((list, i) => {
    data[usesAt + i] = at
    data.set(list, at)
    at += list.length
  })
  data[usesAt + items.length] = at
  return { data, stride, length, phraseAt, usesAt }
}

// Every network in a session shares one device and one set of pipelines.
const PASSES = [
  'readWords',
  'count',
  'readPhrases',
  'gatherWords',
  'learnWords',
  'optimize',
]
let opened = null
async function openDevice(bytes) {
  if (opened && !opened.lost && opened.bytes >= bytes) return opened
  opened?.device.destroy()
  const adapter = await navigator.gpu.requestAdapter()
  if (!adapter || adapter.info?.isFallbackAdapter)
    throw Error('Hardware WebGPU unavailable')
  if (bytes > adapter.limits.maxStorageBufferBindingSize)
    throw Error('This dataset is too large for the graphics adapter')
  const room = Math.max(bytes, 2 ** 27)
  const device = await adapter.requestDevice({
    requiredLimits: {
      maxStorageBufferBindingSize: room,
      maxBufferSize: Math.max(room, 2 ** 28),
    },
  })
  const module = device.createShaderModule({ code: shader })
  const errors = (await module.getCompilationInfo()).messages.filter(
    (m) => m.type === 'error',
  )
  if (errors.length)
    throw Error(errors.map((e) => e.lineNum + ' ' + e.message).join('\n'))
  const groupLayout = device.createBindGroupLayout({
    entries: ['uniform', 'read-only-storage', ...Array(6).fill('storage')].map(
      (type, binding) => ({
        binding,
        visibility: GPUShaderStage.COMPUTE,
        buffer: { type },
      }),
    ),
  })
  const layout = device.createPipelineLayout({
    bindGroupLayouts: [groupLayout],
  })
  const pipelines = Object.fromEntries(
    await Promise.all(
      PASSES.map(async (entryPoint) => [
        entryPoint,
        await device.createComputePipelineAsync({
          layout,
          compute: { module, entryPoint },
        }),
      ]),
    ),
  )
  const session = { device, groupLayout, pipelines, bytes: room, lost: false }
  device.lost.then(() => (session.lost = true))
  return (opened = session)
}
// The system can take the graphics device away. Only that network starts over.
async function steady(run, tries = 3) {
  try {
    return await run()
  } catch (e) {
    await new Promise((resolve) => setTimeout(resolve, 50))
    if (!opened?.lost || tries === 1) throw e
    return steady(run, tries - 1)
  }
}

async function gpuEngine(task, seed) {
  const { items, phrases, heads, outputs, classes, drop } = task
  const packed = pack(task),
    N = items.length,
    M = phrases.length,
    votesAt = N * 2 * CODES
  const w = initial(heads, seed)
  const sizes = {
    data: packed.data.length,
    w: w.length,
    grad: N * heads * HEAD + M * TABLES,
    signal: votesAt + N * heads * O,
    history: N * heads * packed.stride * B + M * packed.length * CELL,
    moments: 2 * w.length,
    loss: Math.max(N, M),
  }
  const { device, groupLayout, pipelines } = await openDevice(
    4 * Math.max(...Object.values(sizes)),
  )
  const buffers = [],
    close = () => buffers.forEach((buffer) => buffer.destroy())
  try {
    const U = GPUBufferUsage
    const buffer = (size, usage = U.STORAGE | U.COPY_SRC | U.COPY_DST) => {
      buffers.push(device.createBuffer({ size, usage }))
      return buffers.at(-1)
    }
    const config = buffer(64, U.UNIFORM | U.COPY_DST)
    const store = Object.fromEntries(
      Object.entries(sizes).map(([k, size]) => [k, buffer(size * 4)]),
    )
    const read = buffer(
      Math.max(w.length, sizes.loss) * 4,
      U.MAP_READ | U.COPY_DST,
    )
    device.queue.writeBuffer(store.data, 0, packed.data)
    device.queue.writeBuffer(store.w, 0, w)
    const passes = [
      ['readWords', (N * heads) / 64],
      ['count', N / 64],
      ...(M
        ? [
            ['readPhrases', M / 16],
            ['gatherWords', N / 64],
          ]
        : []),
      ['learnWords', (N * heads) / 64],
      ['optimize', w.length / 64],
    ]
    const group = device.createBindGroup({
      layout: groupLayout,
      entries: [config, ...Object.values(store)].map((buffer, binding) => ({
        binding,
        resource: { buffer },
      })),
    })
    async function collect(source, size) {
      const encoder = device.createCommandEncoder()
      encoder.copyBufferToBuffer(source, 0, read, 0, size * 4)
      device.queue.submit([encoder.finish()])
      await read.mapAsync(GPUMapMode.READ)
      const values = new Float32Array(read.getMappedRange(), 0, size).slice()
      read.unmap()
      if (!values.every(Number.isFinite)) throw Error('Nonfinite GPU result')
      return values
    }
    return {
      reload: () => device.queue.writeBuffer(store.data, 0, pack(task).data),
      step(epoch, blend, rate) {
        const block = new Uint32Array(16)
        block.set([
          N,
          packed.stride,
          heads,
          outputs,
          M,
          packed.length,
          classes,
          epoch,
        ])
        block.set([votesAt, packed.phraseAt, packed.usesAt], 13)
        new Float32Array(block.buffer).set(
          [blend, rate, 1 / (1 - 0.9 ** epoch), 1 / (1 - 0.99 ** epoch), drop],
          8,
        )
        device.queue.writeBuffer(config, 0, block)
        const encoder = device.createCommandEncoder()
        passes.forEach(([name, size]) => {
          const pass = encoder.beginComputePass()
          pass.setPipeline(pipelines[name])
          pass.setBindGroup(0, group)
          pass.dispatchWorkgroups(Math.ceil(size))
          pass.end()
        })
        device.queue.submit([encoder.finish()])
      },
      loss: async () =>
        (await collect(store.loss, M || N)).reduce((a, b) => a + b),
      weights: () => collect(store.w, w.length),
      close,
    }
  } catch (e) {
    close()
    throw e
  }
}

const softmax = (z) => {
  const high = Math.max(...z),
    e = z.map((v) => Math.exp(v - high)),
    sum = e.reduce((a, b) => a + b)
  return e.map((v) => v / sum)
}
const best = (row) => row.indexOf(Math.max(...row))
const harden = (row, blend) => {
  const at = best(row)
  return row.map((p, i) => p + blend * (Number(i === at) - p))
}
const sharpen = (z, blend) => {
  const soft = Math.tanh(z)
  return soft + blend * ((z >= 0 ? 1 : -1) - soft)
}
// WGSL rounds ties to even.
const rint = (v) => {
  const r = Math.round(v)
  return Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r
}
// Adding zero turns negative zero into a plain integer.
const integer = (v, limit) => rint(Math.max(-limit, Math.min(limit, v * 8))) + 0
function kept(item, head, epoch, drop) {
  let h =
    Math.imul(item, 73856093) ^
    Math.imul(head, 19349663) ^
    Math.imul(epoch, 83492791)
  h = Math.imul(h ^ (h >>> 16), 73244475)
  h = Math.imul(h ^ (h >>> 16), 73244475)
  h ^= h >>> 16
  return (h & 65535) >= drop * 65536 ? 1 / (1 - drop) : 0
}
const units = Array.from({ length: B }, (_, j) => j)
const side = (s, j) => ((s >> j) & 1 ? 0.5 : -0.5)

function cpuEngine({ items, phrases, heads, outputs, classes, drop }, seed) {
  const w = initial(heads, seed),
    moments = new Float64Array(2 * w.length),
    bias = heads * HEAD,
    tables = bias + O
  let loss = 0
  return {
    reload() {},
    step(epoch, blend, rate) {
      const g = new Float64Array(w.length)
      const vote = (at) => (blend ? integer(w[at], 7) / 8 : w[at])
      loss = 0
      const tapes = items.map(([letters], item) => {
        const totals = Array.from({ length: outputs }, (_, k) =>
          blend ? integer(w[bias + k], 56) / 8 : w[bias + k],
        )
        const reads = Array.from({ length: heads }, (_, head) => {
          const live = kept(item, head, epoch, drop)
          if (!live) return null
          const x = head * 2 < heads ? letters : letters.toReversed(),
            p = head * HEAD,
            z = []
          let h = [0, 0, 0]
          for (const c of x) {
            z.push(
              units.map(
                (j) =>
                  w[p + c * B + j] +
                  w[p + SHIFT + j] +
                  units.reduce((s, k) => s + w[p + LINK + j * B + k] * h[k], 0),
              ),
            )
            h = z.at(-1).map((v) => sharpen(v, blend))
          }
          const mass = Array.from({ length: S }, (_, s) =>
            units.reduce((m, j) => m * (0.5 + side(s, j) * h[j]), 1),
          )
          for (let k = 0; k < outputs; k++)
            for (let s = 0; s < S; s++)
              totals[k] += live * mass[s] * vote(p + VOTE + s * O + k)
          return { live, x, z, h, mass }
        })
        const soft = softmax([0, ...totals])
        return { reads, soft, code: harden(soft, blend) }
      })
      let errors
      if (phrases.length) {
        const used = items.map(() => Array(CODES).fill(0))
        const row = (s, c) => tables + (s * CODES + c) * ROW
        const soft = [],
          hard = []
        for (let s = 0; s < STATES; s++)
          for (let c = 0; c < CODES; c++) {
            soft.push(softmax([...w.subarray(row(s, c), row(s, c) + STATES)]))
            hard.push(harden(soft.at(-1), blend))
          }
        const pairs = soft.map((_, i) => [Math.floor(i / CODES), i % CODES, i])
        for (const [x, label, weight] of phrases) {
          const codes = x.map((word) => tapes[word].code)
          const states = [[1, ...Array(STATES - 1).fill(0)]]
          codes.slice(0, -1).forEach((code, t) => {
            const next = Array(STATES).fill(0)
            for (const [s, c, i] of pairs)
              for (let r = 0; r < STATES; r++)
                next[r] += states[t][s] * code[c] * hard[i][r]
            states.push(next)
          })
          const z = Array(classes).fill(0)
          for (const [s, c] of pairs)
            for (let k = 0; k < classes; k++)
              z[k] +=
                states.at(-1)[s] * codes.at(-1)[c] * w[row(s, c) + STATES + k]
          const p = softmax(z)
          loss -= weight * Math.log(p[label])
          const err = p.map(
            (v, k) =>
              weight *
              (v - (1 - SMOOTH) * Number(k === label) - SMOOTH / classes),
          )
          let ds
          for (let t = x.length - 1; t >= 0; t--) {
            const back = Array(STATES).fill(0)
            for (const [s, c, i] of pairs) {
              const from = states[t][s],
                mass = codes[t][c]
              let flow = 0
              if (ds) {
                const mean = soft[i].reduce((sum, q, r) => sum + q * ds[r], 0)
                for (let r = 0; r < STATES; r++) {
                  flow += ds[r] * hard[i][r]
                  g[row(s, c) + r] += from * mass * soft[i][r] * (ds[r] - mean)
                }
              } else
                err.forEach((e, k) => {
                  flow += e * w[row(s, c) + STATES + k]
                  g[row(s, c) + STATES + k] += from * mass * e
                })
              back[s] += mass * flow
              used[x[t]][c] += from * flow
            }
            ds = back
          }
        }
        errors = tapes.map(({ soft }, i) => {
          const mean = soft.reduce((sum, p, c) => sum + p * used[i][c], 0)
          return soft.map((p, c) => p * (used[i][c] - mean))
        })
      } else
        errors = tapes.map(({ soft }, i) => {
          const [, target, weight] = items[i]
          return soft.map((p, k) => {
            if (target[k]) loss += weight * target[k] * Math.log(target[k] / p)
            return weight * (p - target[k])
          })
        })
      tapes.forEach(({ reads }, i) => {
        for (let k = 0; k < outputs; k++) g[bias + k] += errors[i][k + 1]
        reads.forEach((tape, head) => {
          if (!tape) return
          const { live, x, z, h, mass } = tape,
            p = head * HEAD
          let dh = [0, 0, 0]
          for (let s = 0; s < S; s++) {
            let flow = 0
            for (let k = 0; k < outputs; k++) {
              const at = p + VOTE + s * O + k,
                err = live * errors[i][k + 1]
              flow += err * vote(at)
              if (!blend || Math.abs(w[at] * 8) <= 7) g[at] += err * mass[s]
            }
            dh = dh.map(
              (d, j) =>
                d +
                flow *
                  units.reduce(
                    (m, q) => (q === j ? m : m * (0.5 + side(s, q) * h[q])),
                    side(s, j),
                  ),
            )
          }
          for (let t = x.length - 1; t >= 0; t--) {
            const back = [0, 0, 0]
            for (const j of units) {
              const dz = dh[j] * (1 - Math.tanh(z[t][j]) ** 2)
              g[p + x[t] * B + j] += dz
              g[p + SHIFT + j] += dz
              if (t)
                for (const k of units) {
                  g[p + LINK + j * B + k] += dz * sharpen(z[t - 1][k], blend)
                  back[k] += dz * w[p + LINK + j * B + k]
                }
            }
            dh = back
          }
        })
      })
      const size = phrases.length ? w.length : tables
      for (let j = 0; j < size; j++) {
        const step = j < tables ? rate : rate * 10
        const m = (moments[2 * j] = 0.9 * moments[2 * j] + 0.1 * g[j])
        const v = (moments[2 * j + 1] =
          0.99 * moments[2 * j + 1] + 0.01 * g[j] ** 2)
        w[j] =
          w[j] * (1 - 0.01 * step) -
          (step * m) /
            (1 - 0.9 ** epoch) /
            (Math.sqrt(v / (1 - 0.99 ** epoch)) + 1e-8)
      }
    },
    loss: () => loss,
    weights: () => w,
    close() {},
  }
}

// Three signs make a state number, so nothing is left to cluster or snap.
// Row zero is the clean state before the first letter.
function readout(w, heads, outputs) {
  const tables = Array.from({ length: heads }, (_, head) => {
    const p = head * HEAD
    const next = [null, ...Array(S).keys()].map((state) =>
      Array.from({ length: 26 }, (_, c) =>
        units.reduce((found, j) => {
          const pull =
            state === null
              ? 0
              : units.reduce(
                  (sum, k) =>
                    sum + w[p + LINK + j * B + k] * 2 * side(state, k),
                  0,
                )
          return w[p + c * B + j] + w[p + SHIFT + j] + pull >= 0
            ? found + 2 ** j
            : found
        }, 1),
      ),
    )
    const votes = Array.from({ length: S }, (_, s) =>
      Array.from({ length: outputs }, (_, k) =>
        integer(w[p + VOTE + s * O + k], 7),
      ),
    )
    return { next, votes: [Array(outputs).fill(0), ...votes] }
  })
  return {
    forward: tables.slice(0, heads / 2),
    backward: tables.slice(heads / 2),
    bias: Array.from({ length: outputs }, (_, k) =>
      integer(w[heads * HEAD + k], 56),
    ),
  }
}

// Give each reachable pair of scope and verdict its own phrase state.
function phraseTable(w, heads, classes) {
  const tables = heads * HEAD + O,
    known = new Map([['0', 0]]),
    queue = [[0, 0]],
    phrases = [],
    head = [0]
  for (const [scope] of queue)
    phrases.push(
      Array.from({ length: CODES }, (_, c) => {
        const at = tables + (scope * CODES + c) * ROW,
          next = best([...w.subarray(at, at + STATES)]),
          verdict = best([...w.subarray(at + STATES, at + STATES + classes)]),
          key = next + ' ' + verdict
        if (!known.has(key)) {
          known.set(key, known.size)
          queue.push([next, verdict])
          head.push(verdict)
        }
        return known.get(key)
      }),
    )
  return { phrases, head }
}

async function train(task, { epochs, ramp, seed, tick, review, refresh }) {
  const { gpu } = await hardware
  const engine = await (gpu ? gpuEngine(task, seed) : cpuEngine(task, seed))
  const losses = []
  try {
    for (let epoch = 1; epoch <= epochs; epoch++) {
      const progress = (epoch - 1) / epochs
      const blend = Math.min(
        1,
        Math.max(0, (progress - ramp[0]) / (ramp[1] - ramp[0])),
      )
      const rate =
        0.03 *
        Math.min(1, epoch / 10) *
        (0.52 + 0.5 * Math.cos(Math.PI * progress))
      const settled = epoch - Math.ceil(epochs * ramp[1])
      const first = epoch === Math.ceil(epochs * ramp[0]) + 1
      if (review && (first || (settled > 0 && settled % REVIEW === 0))) {
        review(await engine.weights(), settled > 0)
        engine.reload()
      }
      if (refresh?.(epoch)) engine.reload()
      engine.step(epoch, blend, rate)
      if (tick && (epoch === 1 || epoch % 4 === 0 || epoch === epochs)) {
        losses.push(await engine.loss())
        tick(losses, epoch)
      }
      if (!gpu && epoch % 4 === 0)
        await new Promise((resolve) => setTimeout(resolve, 0))
    }
    return { w: await engine.weights(), losses }
  } finally {
    engine.close()
  }
}

// Every class carries equal weight, however many examples it has.
const balance = (rows, size) => {
  const counts = Array(K).fill(0)
  for (const [, label] of rows) counts[label]++
  return rows.map(([x, label]) => [x, label, 1 / (counts[label] * size)])
}
// Compute buys an ensemble. The font only ever holds the student it taught.
export const DEPTHS = {
  fast: {
    teachers: 4,
    epochs: 250,
    words: 2000,
    batch: 1024,
    seeds: 1,
  },
  standard: {
    teachers: 16,
    epochs: 1000,
    words: 6000,
    batch: 3072,
    seeds: 6,
  },
  deep: {
    teachers: 32,
    epochs: 1800,
    words: 12000,
    batch: 6144,
    seeds: 16,
  },
}
// Without a GPU every depth falls back to this.
const BY_CPU = { teachers: 1, epochs: 120, words: 400, batch: 256, seeds: 1 }
const TEACHER_HEADS = 32,
  TEACHER_EPOCHS = 200,
  STUDENT = 8,
  POOL_SHARE = 3

// Splice, inflect and misspell listed words. None of them may be a test word.
function invent(listed, common, held, size) {
  let seed = 11
  const pick = (n) => {
    seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff
    return (seed >>> 8) % n
  }
  const endings = 's ed ing er ly ion ment ness able ize al ity'.split(' ')
  const any = () =>
    pick(4) || !common.length
      ? listed[pick(listed.length)]
      : common[pick(common.length)]
  const found = new Set([...listed, ...common])
  for (let tries = 0; found.size < size && tries < size * 8; tries++) {
    const word = any(),
      other = any(),
      kind = pick(4),
      cut = 1 + pick(word.length)
    const made =
      kind < 2
        ? word.slice(0, cut) + other.slice(pick(other.length))
        : kind === 2
          ? word + endings[pick(endings.length)]
          : word.slice(0, cut - 1) +
            String.fromCharCode(97 + pick(26)) +
            word.slice(cut)
    if (made.length > 1 && made.length <= 12 && !held.has(made)) found.add(made)
  }
  return [...found].filter((word) => word.length <= 12)
}

function odds(teachers, word, size) {
  const letters = encode(word),
    reversed = letters.toReversed(),
    sum = Array(size).fill(0)
  for (const { forward, backward, bias } of teachers) {
    const totals = [0, ...bias]
    const read = (head, order) => {
      let state = 0
      for (const c of order) state = head.next[state][c]
      const votes = head.votes[state]
      for (let k = 0; k < votes.length; k++) totals[k + 1] += votes[k]
    }
    for (const head of forward) read(head, letters)
    for (const head of backward) read(head, reversed)
    softmax(totals.map((v) => v / 8)).forEach((p, k) => {
      sum[k] += p / teachers.length
    })
  }
  return sum
}

const checkHeads = (heads) => {
  if (![8, 16, 32, 64].includes(heads))
    throw Error('Use 8, 16, 32 or 64 voting heads')
}

async function ready() {
  const { backend, adapter } = await hardware
  if (backend === 'unavailable')
    throw Error('WebGPU is exposed but no hardware adapter is available')
  return { backend, adapter }
}

export async function fit(
  {
    name,
    groups,
    style,
    heads,
    depth = 'standard',
    epochs,
    syntax,
    validation,
    background = true,
    seed = 47,
  },
  tick,
) {
  const machine = await ready()
  checkHeads(heads)
  // Class zero is always the plain class.
  const labels = Object.keys(groups),
    order = syntax ? labels : ['negative', 'positive']
  const seen = new Map(),
    test = [],
    items = []
  for (const [slot, label] of labels.entries()) {
    const k = order.indexOf(label),
      tokens = [...new Set(words(groups[label]))]
    if (!tokens.length)
      throw Error(label + ': supply space-separated ASCII words.')
    for (const word of tokens) {
      if (seen.has(word))
        throw Error(
          `Word “${word}” occurs in ${seen.get(word)} and ${label}. Assign it to only one after lowercasing.`,
        )
      if (word.length > 64) throw Error('Use words of 64 letters or fewer')
      seen.set(word, label)
    }
    if (validation)
      for (const word of words(validation[slot])) test.push([word, k])
    else for (const word of holdout(tokens, 5)) test.push([word, k])
    for (const word of tokens) items.push([encode(word), k])
  }
  if (seen.size > 2048) throw Error('Use up to 2048 unique words')
  const start = performance.now(),
    outputs = order.length - 1,
    spell = (x) => String.fromCharCode(...x.map((c) => c + 97))
  // Everyday words teach the plain class. Your words and tests never repeat.
  const held = new Set(test.map(([word]) => word)),
    listed = balance(items, order.length)
  const common = background
    ? everyday.filter((word) => !seen.has(word) && !held.has(word))
    : []
  const extra = common.map((word) => [
    encode(word),
    0,
    SHARE / (order.length * common.length),
  ])
  const size = order.length
  const plan = machine.backend === 'cpu' ? BY_CPU : DEPTHS[depth]
  epochs ??= plan.epochs
  const width = Math.max(...items.map(([x]) => x.length), 12)
  const share = { done: 0, total: plan.teachers + STUDENT }
  // Until a student has settled, the ensemble answers for it.
  const advance = (part, losses, draft) =>
    tick({
      losses,
      share: (share.done + part) / share.total,
      read: (word) =>
        draft ? elect(draft, word) : best(odds(teachers, word, size)),
    })

  // Many networks start from different seeds and disagree where they guess.
  const teachers = []
  for (let i = 0; i < plan.teachers; i++) {
    const { w } = await steady(() =>
      train(
        {
          items: [...listed, ...extra].map(([x, k, weight]) => [
            x,
            aim(k, size),
            weight,
          ]),
          phrases: [],
          heads: TEACHER_HEADS,
          outputs,
          classes: size,
          drop: 0.5,
        },
        { epochs: TEACHER_EPOCHS, ramp: [0.3, 0.7], seed: seed * 1000 + i },
      ),
    )
    teachers.push(readout(w, TEACHER_HEADS, outputs))
    share.done++
    advance(0)
  }
  // Averaging their odds on invented words says far more than your list can.
  const pool = invent(
    [...seen.keys()].filter((word) => !held.has(word)),
    common,
    held,
    plan.words,
  ).map((word) => [encode(word), odds(teachers, word, size)])

  // Your own words must all read correctly, so any that still miss gain weight.
  // The draft that misreads the fewest wins, and a tie goes to the later one.
  const study = async () => {
    const mine = listed.map((row) => [...row]),
      common = extra.map((row) => [...row])
    const targets = [...mine, ...common].map(([x, k]) => {
      const soft = odds(teachers, spell(x), size)
      return aim(k, size).map((p, c) => (p + soft[c]) / 2)
    })
    const batch = Math.min(plan.batch, pool.length)
    const task = {
      items: [],
      phrases: [],
      heads,
      outputs,
      classes: size,
      width,
      drop: 0.05,
    }
    const fill = (epoch) => {
      const rows = [...mine, ...common].map(([x, , weight], j) => [
        x,
        targets[j],
        weight,
      ])
      for (let j = 0; j < batch; j++) {
        const [x, target] = pool[(epoch * 7919 + j * 104729) % pool.length]
        rows.push([x, target, POOL_SHARE / batch])
      }
      task.items = rows
    }
    fill(0)
    let own = { count: Infinity }
    const review = (w, settled) => {
      const draft = readout(w, heads, outputs)
      const misread = ([x, k]) => elect(draft, spell(x)) !== k
      if (!settled) {
        for (const row of common.filter(misread)) row[2] *= HARD
      } else {
        const missed = mine.filter(misread)
        if (missed.length <= own.count) own = { count: missed.length, draft }
        for (const row of missed) row[2] *= INSIST
      }
      fill(0)
    }
    const { w, losses } = await train(task, {
      epochs,
      ramp: [0.3, 0.7],
      seed,
      tick: (losses, epoch) =>
        advance((STUDENT * epoch) / epochs, losses, own.draft),
      review,
      refresh: (epoch) => epoch % 2 === 0 && (fill(epoch), true),
    })
    review(w, true)
    return { ...own, losses }
  }
  const kept = await steady(study)
  const { losses } = kept
  const plugin = {
    name,
    version: 3,
    ...(syntax ? { classes: order } : { style }),
    ...kept.draft,
  }
  const correct = test.filter(([word, k]) => elect(plugin, word) === k).length
  return {
    ...machine,
    trainMs: Math.round(performance.now() - start),
    finalLoss: losses.at(-1),
    losses,
    trainAccuracy:
      items.filter(([x, k]) => elect(plugin, spell(x)) === k).length /
      items.length,
    unseenAccuracy: test.length ? correct / test.length : null,
    correct,
    validationCount: test.length,
    plugin,
  }
}

export const parsePhrases = (text) =>
  text
    .split('\n')
    .map(words)
    .filter((phrase) => phrase.length)

// A label describes the last word of its line. Earlier words are context, and
// a word that never ends a flagged phrase counts as plain wherever it appears.
export async function fitContext(
  {
    name,
    groups,
    heads,
    depth = 'standard',
    epochs = 300,
    validation,
    background = true,
  },
  tick,
) {
  const machine = await ready()
  checkHeads(heads)
  const labels = Object.keys(groups),
    listed = new Map(),
    test = []
  labels.forEach((label, k) => {
    const lines = parsePhrases(groups[label])
    if (!lines.length) throw Error(label + ': supply one phrase per line.')
    const held = validation
      ? parsePhrases(validation[label] || '')
      : holdout(lines, 10)
    held.forEach((phrase) => test.push([phrase, k]))
    for (const phrase of lines) {
      const key = phrase.join(' ')
      if (key.length > 160)
        throw Error('Use phrases of 160 characters or fewer')
      if (listed.has(key) && listed.get(key) !== k)
        throw Error(
          `Phrase “${key}” occurs in ${labels[listed.get(key)]} and ${label}. Assign it to only one.`,
        )
      listed.set(key, k)
    }
  })
  if (listed.size > 1024) throw Error('Use up to 1024 unique phrases')
  const lines = [...listed].map(([key, k]) => [key.split(' '), k]),
    known = new Set([...lines, ...test].flatMap(([phrase]) => phrase)),
    strangers = background ? everyday.filter((word) => !known.has(word)) : []
  // A word you never listed is neutral, so splice some in before the last word.
  const spliced = strangers.length
    ? lines.map(([phrase, k], i) => [
        phrase.toSpliced(
          (i * 5) % phrase.length,
          0,
          strangers[(i * 7) % strangers.length],
          strangers[(i * 13 + 5) % strangers.length],
        ),
        k,
      ])
    : []
  const flagged = new Set(
    lines.flatMap(([phrase, k]) => (k ? [phrase.at(-1)] : [])),
  )
  const prefixes = new Map()
  for (const [i, [phrase]] of [...lines, ...spliced].entries()) {
    const ends = phrase.flatMap((word, t) => (flagged.has(word) ? [] : [t]))
    for (const turn of [0, 1]) {
      const prefix = phrase.slice(0, ends[(i * 3 + turn) % ends.length] + 1)
      if (ends.length && !listed.has(prefix.join(' ')))
        prefixes.set(prefix.join(' '), [prefix, 0])
    }
  }
  // The same rule holds at the end: swapping in a stranger makes a line plain.
  const swapped = strangers.length
    ? lines.flatMap(([phrase, k], i) =>
        k
          ? [0, 1].map((turn) => [
              phrase.with(-1, strangers[(i * 2 + turn) % strangers.length]),
              0,
            ])
          : [],
      )
    : []
  const examples = [...lines, ...spliced, ...swapped, ...prefixes.values()],
    vocabulary = [...new Set(examples.flatMap(([phrase]) => phrase))],
    index = new Map(vocabulary.map((word, i) => [word, i]))
  if (vocabulary.some((word) => word.length > 64))
    throw Error('Use words of 64 letters or fewer')
  const task = {
    items: vocabulary.map((word) => [encode(word), [], 0]),
    phrases: balance(
      examples.map(([phrase, k]) => [phrase.map((word) => index.get(word)), k]),
      labels.length,
    ),
    heads,
    outputs: O,
    classes: labels.length,
    drop: 0.2,
  }
  const score = (plugin, set) =>
    set.filter(([phrase, k]) => verdicts(plugin, phrase).at(-1) === k).length
  const start = performance.now()
  let chosen
  // A discrete automaton can settle in a poor spot, so the best start wins.
  const { seeds } = machine.backend === 'cpu' ? BY_CPU : DEPTHS[depth]
  for (let attempt = 0; attempt < seeds; attempt++) {
    const { w, losses } = await steady(() =>
      train(task, {
        epochs,
        ramp: [0.25, 0.75],
        seed: 47 + attempt,
        tick: (losses, epoch) =>
          tick({
            losses,
            share: (attempt + epoch / epochs) / seeds,
            read:
              chosen && ((phrase) => verdicts(chosen.plugin, phrase).at(-1)),
          }),
      }),
    )
    const plugin = {
      name,
      version: 4,
      classes: labels,
      ...readout(w, heads, O),
      ...phraseTable(w, heads, labels.length),
    }
    const learned = score(plugin, examples) / examples.length
    const better =
      learned - chosen?.learned || chosen?.losses.at(-1) - losses.at(-1)
    if (!chosen || better > 0) chosen = { learned, losses, plugin }
  }
  const correct = score(chosen.plugin, test)
  return {
    ...machine,
    trainMs: Math.round(performance.now() - start),
    finalLoss: chosen.losses.at(-1),
    unseenAccuracy: test.length ? correct / test.length : null,
    correct,
    validationCount: test.length,
    trainAccuracy: score(chosen.plugin, lines) / lines.length,
    losses: chosen.losses,
    attempts: seeds,
    plugin: chosen.plugin,
  }
}

// Tests use this to take the device away in the middle of a run.
const loseDevice = () => opened?.device.destroy()
export const internals = {
  loseDevice,
  gpuEngine,
  cpuEngine,
  balance,
  encode,
  aim,
}
