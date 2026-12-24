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
const shader = await (await fetch('/fit.wgsl')).text()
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
function quantize(w, samples, states, K) {
  const cloud = []
  for (const [x] of samples) {
    let h = zero()
    for (const c of x) {
      h = advance(w, h, c)
      cloud.push(h)
    }
    cloud.push(h, h)
  }
  let centers = Array.from(
    { length: states - 1 },
    (_, i) => cloud[Math.floor((i * cloud.length) / (states - 1))],
  )
  function nearest(h) {
    let best = Infinity,
      index = 0
    for (let i = 0; i < centers.length; i++) {
      let d = 0
      for (let j = 0; j < D; j++) d += (h[j] - centers[i][j]) ** 2
      if (d < best) {
        best = d
        index = i
      }
    }
    return index
  }
  for (let r = 0; r < 15; r++) {
    const sums = centers.map(zero),
      sizes = centers.map(() => 0)
    for (const h of cloud) {
      const i = nearest(h)
      sizes[i]++
      for (let j = 0; j < D; j++) sums[i][j] += h[j]
    }
    centers = centers.map((h, i) =>
      sizes[i] ? sums[i].map((v) => v / sizes[i]) : h,
    )
  }
  const book = [zero(), ...centers]
  const table = {
    transition: book.map((h) =>
      Array.from({ length: 26 }, (_, c) => 1 + nearest(advance(w, h, c))),
    ),
    head: book.map((h) => {
      const z = logits(w, h, K)
      return z.indexOf(Math.max(...z))
    }),
  }
  // Quantization can merge final states. Calibrate each occupied state from
  // training labels alone, retaining the neural prediction on ties.
  const counts = book.map(() => new Uint32Array(K))
  for (const [letters, label] of samples) {
    const end = letters.reduce((state, c) => table.transition[state][c], 0)
    counts[end][label]++
  }
  table.head = table.head.map((prediction, i) => {
    const row = counts[i]
    const peak = Math.max(...row)
    const first = row.indexOf(peak)
    return row.lastIndexOf(peak) === first ? first : prediction
  })
  return table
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
