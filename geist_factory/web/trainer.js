const D = 12,
  R = 26 * D,
  OUT = R + D,
  P = OUT + 6 * (D + 1)
export const words = (text) => text.toLowerCase().match(/[a-z]+/g) || []
const encode = (w) => Array.from(w, (c) => c.charCodeAt(0) - 97)
export function classify(model, word) {
  const state = encode(word.toLowerCase()).reduce(
    (s, c) => model.transition[s][c],
    0,
  )
  return model.head[state]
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
const shader = await (await fetch('./fit.wgsl')).text()
function initial() {
  let seed = 47
  return Float32Array.from({ length: P }, (_, j) => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return j >= R && j < OUT
      ? 0.75 + (j - R) * 0.022
      : (seed / 4294967296 - 0.5) * (j < OUT ? 0.22 : 0.64)
  })
}
async function gpuEngine(samples, K) {
  const adapter = await navigator.gpu.requestAdapter()
  if (!adapter || adapter.info?.isFallbackAdapter)
    throw Error('Hardware WebGPU unavailable')
  const device = await adapter.requestDevice()
  try {
    const N = samples.length,
      stride = Math.max(...samples.map(([x]) => x.length)) + 2
    const packed = new Uint32Array(N * stride)
    samples.forEach(([x, k], i) => packed.set([x.length, k, ...x], i * stride))
    const U = GPUBufferUsage
    const buffer = (size, usage = U.STORAGE | U.COPY_SRC | U.COPY_DST) =>
      device.createBuffer({ size, usage })
    const config = buffer(16, U.UNIFORM | U.COPY_DST),
      input = buffer(packed.byteLength)
    const weights = [buffer(P * 4), buffer(P * 4)],
      history = buffer(N * stride * D * 4)
    const gradient = buffer(N * P * 4),
      loss = buffer(N * 4)
    const read = buffer(Math.max(N, P) * 4, U.MAP_READ | U.COPY_DST)
    device.queue.writeBuffer(input, 0, packed)
    device.queue.writeBuffer(weights[0], 0, initial())
    const module = device.createShaderModule({ code: shader })
    const errors = (await module.getCompilationInfo()).messages.filter(
      (m) => m.type === 'error',
    )
    if (errors.length)
      throw Error(errors.map((e) => e.lineNum + ' ' + e.message).join('\n'))
    const groupLayout = device.createBindGroupLayout({
      entries: [
        'uniform',
        'read-only-storage',
        'read-only-storage',
        'storage',
        'storage',
        'storage',
        'storage',
      ].map((type, binding) => ({
        binding,
        visibility: GPUShaderStage.COMPUTE,
        buffer: { type },
      })),
    })
    const layout = device.createPipelineLayout({
      bindGroupLayouts: [groupLayout],
    })
    const [forward, update] = await Promise.all(
      ['forwardBackward', 'optimize'].map((entryPoint) =>
        device.createComputePipelineAsync({
          layout,
          compute: { module, entryPoint },
        }),
      ),
    )
    const groups = weights.map((w, i) =>
      device.createBindGroup({
        layout: groupLayout,
        entries: [
          config,
          input,
          w,
          history,
          gradient,
          loss,
          weights[1 - i],
        ].map((buffer, binding) => ({ binding, resource: { buffer } })),
      }),
    )
    async function collect(encoder, source, size) {
      encoder.copyBufferToBuffer(source, 0, read, 0, size * 4)
      device.queue.submit([encoder.finish()])
      await read.mapAsync(GPUMapMode.READ)
      const values = new Float32Array(read.getMappedRange(), 0, size).slice()
      read.unmap()
      if (!values.every(Number.isFinite)) throw Error('Nonfinite GPU result')
      return values
    }
    let index = 0
    return {
      async step(rate) {
        const block = new Uint32Array([N, stride, K, 0])
        new Float32Array(block.buffer)[3] = rate
        device.queue.writeBuffer(config, 0, block)
        const e = device.createCommandEncoder()
        const dispatch = (pipeline, n) => {
          const p = e.beginComputePass()
          p.setPipeline(pipeline)
          p.setBindGroup(0, groups[index])
          p.dispatchWorkgroups(n)
          p.end()
        }
        if (rate) {
          dispatch(update, Math.ceil(P / 64))
          index = 1 - index
        }
        dispatch(forward, Math.ceil(N / 32))
        const losses = await collect(e, loss, N)
        return losses.reduce((a, b) => a + b) / N
      },
      rollback() {
        index = 1 - index
      },
      weights: () => collect(device.createCommandEncoder(), weights[index], P),
      close: () => device.destroy(),
    }
  } catch (e) {
    device.destroy()
    throw e
  }
}

const zero = () => Array(D).fill(0)
const advance = (w, h, c) =>
  h.map((v, j) => Math.tanh(w[c * D + j] + w[R + j] * v))
const logits = (w, h, K) =>
  Array.from({ length: K }, (_, k) => {
    const p = OUT + k * (D + 1)
    return h.reduce((s, v, j) => s + v * w[p + j], w[p + D])
  })
const softmax = (z) => {
  const high = Math.max(...z),
    e = z.map((v) => Math.exp(v - high)),
    total = e.reduce((a, b) => a + b)
  return e.map((v) => v / total)
}
function cpuEngine(samples, K) {
  let w = initial(),
    previous,
    g
  return {
    step(rate) {
      if (rate) {
        previous = w
        w = w.map((v, i) => v - (rate * g[i]) / samples.length)
      }
      g = new Float64Array(P)
      let loss = 0
      for (const [x, y] of samples) {
        const h = [zero()]
        for (const c of x) h.push(advance(w, h.at(-1), c))
        const z = logits(w, h.at(-1), K),
          high = Math.max(...z),
          e = z.map((v) => Math.exp(v - high)),
          total = e.reduce((a, b) => a + b)
        loss += high - z[y] + Math.log(total)
        const dh = zero()
        e.forEach((v, k) => {
          const err = v / total - Number(y === k),
            p = OUT + k * (D + 1)
          g[p + D] += err
          for (let j = 0; j < D; j++) {
            g[p + j] += err * h.at(-1)[j]
            dh[j] += err * w[p + j]
          }
        })
        for (let t = x.length - 1; t >= 0; t--)
          for (let j = 0; j < D; j++) {
            const dz = dh[j] * (1 - h[t + 1][j] ** 2)
            g[x[t] * D + j] += dz
            g[R + j] += dz * h[t][j]
            dh[j] = dz * w[R + j]
          }
      }
      return loss / samples.length
    },
    rollback() {
      w = previous
    },
    weights: () => w,
    close() {},
  }
}

// Project the learned recurrence onto a finite codebook. State 0 resets a word.
// Compress the network into a finite state table in three steps: cluster the
// hidden states, snap each transition to a nearby cluster, then search nearby
// targets for the table that best explains the training words.
function quantize(w, samples, states, K) {
  const NEAR = 6,
    PASSES = 16,
    PRIOR = 0.5,
    SMOOTH = 0.02
  const letters = samples.map(([x]) => x),
    label = samples.map(([, y]) => y)
  const describe = (h) => [...h, ...softmax(logits(w, h, K))]
  const distance = (a, b) => a.reduce((d, v, j) => d + (v - b[j]) ** 2, 0)

  const cloud = []
  for (const x of letters) {
    let h = zero()
    for (const c of x) cloud.push((h = advance(w, h, c)))
    cloud.push(h, h)
  }
  const points = cloud.map(describe)

  let seed = 47
  const random = () =>
    (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296
  let centers = [points[0]]
  const gap = points.map((p) => distance(p, points[0]))
  while (centers.length < states - 1) {
    let left = random() * gap.reduce((a, b) => a + b),
      pick = 0
    while (pick < gap.length - 1 && (left -= gap[pick]) > 0) pick++
    centers.push(points[pick])
    points.forEach((p, i) => {
      gap[i] = Math.min(gap[i], distance(p, points[pick]))
    })
  }
  const ranked = (p) =>
    centers
      .map((c, i) => [distance(p, c), i])
      .sort((a, b) => a[0] - b[0])
      .map(([, i]) => i)
  const nearest = (p) => {
    let best = Infinity,
      index = 0
    centers.forEach((c, i) => {
      const d = distance(p, c)
      if (d < best) {
        best = d
        index = i
      }
    })
    return index
  }
  const mean = (rows, fallback) =>
    rows.length
      ? rows[0].map((_, j) => rows.reduce((t, r) => t + r[j], 0) / rows.length)
      : fallback
  let hidden = centers.map((c) => c.slice(0, D))
  for (let round = 0; round < 20; round++) {
    const members = centers.map(() => [])
    points.forEach((p, i) => members[nearest(p)].push(i))
    centers = centers.map((c, i) => mean(members[i].map((m) => points[m]), c))
    hidden = hidden.map((h, i) => mean(members[i].map((m) => cloud[m]), h))
  }

  const book = [zero(), ...hidden]
  const targets = book.map((h) =>
    Array.from({ length: 26 }, (_, c) =>
      ranked(describe(advance(w, h, c))).map((i) => i + 1),
    ),
  )
  const transition = targets.map((row) => row.map(([first]) => first))
  const prior = book.map((h) => softmax(logits(w, h, K)))
  const weight = samples.map(() => 1)
  const end = (x) => x.reduce((state, c) => transition[state][c], 0)
  let scores
  const estimate = () => {
    const counts = prior.map((row) => row.map((p) => p * PRIOR))
    letters.forEach((x, i) => (counts[end(x)][label[i]] += weight[i]))
    scores = counts.map((row) => {
      const total = row.reduce((a, b) => a + b) + SMOOTH * K
      return row.map((n) => Math.log((n + SMOOTH) / total))
    })
  }
  const winner = (row) => row.indexOf(Math.max(...row))
  const wrong = (i) => winner(scores[end(letters[i])]) !== label[i]
  const visits = (x, state, c) => {
    let at = 0
    for (const letter of x) {
      if (at === state && letter === c) return true
      at = transition[at][letter]
    }
    return false
  }
  // Once nearby moves settle, any word still misread gains weight each pass and
  // may route through any state.
  let repairing = false
  estimate()
  for (let pass = 0; pass < PASSES; pass++) {
    if (repairing) {
      const misread = samples.map((_, i) => i).filter(wrong)
      if (!misread.length) break
      for (const i of misread) weight[i] *= 2
      estimate()
    }
    let moved = false
    for (let state = 0; state < states; state++)
      for (let c = 0; c < 26; c++) {
        const affected = samples
          .map((_, i) => i)
          .filter((i) => visits(letters[i], state, c))
        if (!affected.length || (repairing && !affected.some(wrong))) continue
        const current = transition[state][c]
        const likelihood = (target) => {
          transition[state][c] = target
          return affected.reduce(
            (sum, i) => sum + weight[i] * scores[end(letters[i])][label[i]],
            0,
          )
        }
        let best = current,
          high = likelihood(current) + 1e-6
        const options = targets[state][c]
        for (const target of repairing ? options : options.slice(0, NEAR)) {
          const value = likelihood(target)
          if (value > high) {
            high = value
            best = target
          }
        }
        transition[state][c] = best
        moved ||= best !== current
      }
    estimate()
    repairing ||= !moved || pass >= 3
  }
  return { transition, head: scores.map(winner) }
}

export async function fit(
  { name, groups, style, states, epochs, syntax, validation },
  tick,
) {
  const { backend, adapter, gpu } = await hardware
  if (backend === 'unavailable')
    throw Error('WebGPU is exposed but no hardware adapter is available')
  const seen = new Map(),
    test = [],
    samples = []
  const labels = Object.keys(groups)
  for (const [k, text] of Object.values(groups).entries()) {
    const tokens = [...new Set(words(text))]
    if (!tokens.length)
      throw Error(labels[k] + ': supply space-separated ASCII words.')
    for (const word of tokens) {
      if (seen.has(word))
        throw Error(
          'Word “' +
            word +
            '” occurs in ' +
            seen.get(word) +
            ' and ' +
            labels[k] +
            '. Assign it to only one after lowercasing.',
        )
      if (word.length > 64) throw Error('Use words of 64 letters or fewer')
      seen.set(word, labels[k])
    }
    if (validation)
      for (const word of words(validation[k])) test.push([word, k])
    else if (tokens.length >= 5)
      for (const word of tokens.splice(-Math.floor(tokens.length / 5)))
        test.push([word, k])
    for (const word of tokens) samples.push([encode(word), k])
  }
  if (seen.size > 2048) throw Error('Use up to 2048 unique words')
  const start = performance.now(),
    K = labels.length
  const engine = await (gpu ? gpuEngine(samples, K) : cpuEngine(samples, K))
  const losses = []
  try {
    let rate = 0.55,
      loss = await engine.step(0)
    losses.push(loss)
    for (let epoch = 1; epoch <= epochs; epoch++) {
      let next = await engine.step(rate)
      while (next > loss) {
        engine.rollback()
        await engine.step(0)
        rate *= 0.5
        if (rate < 1e-8) throw Error('Could not find a descent step')
        next = await engine.step(rate)
      }
      rate = Math.min(1.2, rate * 1.05)
      losses.push((loss = next))
      tick(losses, performance.now() - start)
      if (epoch % 8 === 0)
        await new Promise((resolve) => setTimeout(resolve, 0))
    }
    const plugin = {
      name,
      ...(syntax ? { version: 2, classes: labels } : { version: 1, style }),
      ...quantize(await engine.weights(), samples, states, K),
    }
    const correct = test.filter(([w, k]) => classify(plugin, w) === k).length
    return {
      backend,
      adapter,
      trainMs: Math.round(performance.now() - start),
      finalLoss: loss,
      losses,
      unseenAccuracy: test.length ? correct / test.length : null,
      correct,
      validationCount: test.length,
      plugin,
    }
  } finally {
    engine.close()
  }
}
