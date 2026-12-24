const string = { type: 'string' }
const choice = (...values) => ({ type: 'string', enum: values })
const object = (properties, required = []) => ({
  type: 'object',
  properties,
  required,
  additionalProperties: false,
})
const syntax = ['keyword', 'constant', 'string', 'comment', 'entity']
const style = choice('highlight', 'redline', 'strike', 'ghost')
const name = { ...string, pattern: '^[A-Za-z0-9_-]{1,48}$' }
const indices = {
  type: 'array',
  items: { type: 'integer', minimum: 0, maximum: 127 },
  minItems: 2,
  maxItems: 128,
}
const plugin = object(
  {
    name,
    version: { type: 'integer', enum: [1, 2] },
    style,
    classes: { type: 'array', items: choice('plain', ...syntax) },
    head: indices,
    transition: {
      type: 'array',
      items: { ...indices, minItems: 26, maxItems: 26 },
      minItems: 2,
      maxItems: 128,
    },
  },
  ['version', 'name', 'head', 'transition'],
)
const training = object(
  {
    name,
    positiveText: string,
    negativeText: string,
    style,
    states: { type: 'integer', enum: [32, 64] },
    epochs: { type: 'integer', minimum: 1, maximum: 500 },
    classes: object(
      Object.fromEntries(['plain', ...syntax].map((k) => [k, string])),
      ['plain'],
    ),
  },
  ['name'],
)
training.oneOf = [
  { required: ['positiveText', 'negativeText'] },
  { required: ['classes'] },
]
const $ = (id) => document.getElementById(id)

function validate(value, schema, path = 'arguments') {
  const {
    type,
    properties,
    required,
    items,
    minimum,
    maximum,
    pattern,
    minItems,
    maxItems,
  } = schema
  if (type === 'object') {
    if (!value || typeof value !== 'object' || Array.isArray(value))
      throw Error('Expected object at ' + path)
    for (const k of required)
      if (!Object.hasOwn(value, k)) throw Error('Missing ' + k)
    for (const [k, v] of Object.entries(value)) {
      if (!Object.hasOwn(properties, k)) throw Error('Unknown field ' + k)
      validate(v, properties[k], k)
    }
    if (
      schema.oneOf &&
      schema.oneOf.filter((s) =>
        s.required.every((k) => Object.hasOwn(value, k)),
      ).length !== 1
    )
      throw Error('Choose binary or syntax classes')
  } else if (type === 'array') {
    if (
      !Array.isArray(value) ||
      value.length < minItems ||
      value.length > maxItems
    )
      throw Error('Expected array at ' + path)
    for (const v of value) validate(v, items, path)
  } else if (
    type === 'integer'
      ? !Number.isInteger(value) || value < minimum || value > maximum
      : typeof value !== type
  )
    throw Error('Invalid ' + path)
  if (
    (schema.enum && !schema.enum.includes(value)) ||
    (pattern && !new RegExp(pattern).test(value))
  )
    throw Error('Invalid ' + path)
}

export function register(keys, actions, ctx = navigator.modelContext) {
  const calls = []
  const definitions = [
    [
      'list_plugins',
      'Inspect plugins, base fonts, active mix and GPU.',
      object({}),
      (r) => r.activeMix.length + ' active plugins',
    ],
    [
      'train_webgpu',
      'Fit a voice or syntax model in this browser.',
      training,
      (r) =>
        [
          r.backend === 'webgpu' ? 'WebGPU' : 'CPU',
          r.plugin.head.length + ' states',
          'loss ' + r.finalLoss.toFixed(3),
        ].join(' · '),
    ],
    [
      'compile_megafont',
      'Build and apply a font with an optional model.',
      object({
        mix: { type: 'array', items: choice(...keys) },
        baseFont: choice('sans', 'mono', 'custom'),
        plugin,
        words: { type: 'array', items: string },
        style,
      }),
      (r) => r.woff2Bytes + ' bytes · ' + r.lookups + ' lookups',
    ],
    [
      'test_text',
      'Shape text and compare predicted and rendered classes.',
      object(
        {
          text: string,
          palette: choice('light', 'dark', 'custom', 'reveal'),
          ss01: { type: 'boolean' },
        },
        ['text'],
      ),
      (r) => r.words.length + ' words · HarfBuzz ' + r.harfbuzz,
    ],
  ]
  function log() {
    $('calls').replaceChildren(
      ...calls.map((c) => {
        const row = document.createElement('div')
        row.className = 'entry'
        for (const t of [c.time, c.name, c.summary, c.duration]) {
          const span = document.createElement('span')
          span.textContent = t
          row.append(span)
        }
        return row
      }),
    )
  }
  const tools = definitions.map(([key, description, inputSchema, summary]) => {
    const name = 'geist_factory_' + key
    async function invoke(input = {}) {
      const start = performance.now()
      const entry = {
        time: new Date().toTimeString().slice(0, 8),
        name,
        summary: 'Running',
        duration: '',
      }
      calls.unshift(entry)
      calls.length = Math.min(8, calls.length)
      log()
      try {
        validate(input, inputSchema)
        const result = await actions[key](structuredClone(input))
        entry.summary = summary(result)
        return structuredClone(result)
      } catch (e) {
        entry.summary = 'Failed'
        throw e
      } finally {
        entry.duration = Math.round(performance.now() - start) + ' ms'
        log()
      }
    }
    return { name, description, inputSchema, invoke }
  })
  function select(i) {
    Array.from($('tools').children).forEach((b, j) =>
      b.setAttribute('aria-pressed', String(i === j)),
    )
    const schema = tools[i].inputSchema
    const lines = Object.entries(schema.properties).map(
      ([k, v]) =>
        '    ' +
        JSON.stringify(k) +
        ': ' +
        JSON.stringify(v).replaceAll('":', '": '),
    )
    const extra = Object.entries(schema)
      .filter(([k]) => !['type', 'properties'].includes(k))
      .map(([k, v]) => '  ' + JSON.stringify(k) + ': ' + JSON.stringify(v))
    $('schema').textContent = [
      '{',
      '  "type": "object",',
      '  "properties": {',
      lines.join(',\n'),
      '  },',
      extra.join(',\n'),
      '}',
    ].join('\n')
    $('schema').scrollTop = 0
  }
  for (const [i, tool] of tools.entries()) {
    const b = document.createElement('button'),
      label = document.createElement('b')
    label.textContent = tool.name
    b.append(label, tool.description)
    b.onclick = () => select(i)
    $('tools').append(b)
  }
  select(1)
  const nativeTools = tools.map(({ invoke, ...tool }) => ({
    ...tool,
    execute: async (input) => {
      try {
        return {
          content: [
            { type: 'text', text: JSON.stringify(await invoke(input)) },
          ],
        }
      } catch (e) {
        return { isError: true, content: [{ type: 'text', text: e.message }] }
      }
    },
  }))
  let registered = false
  if (ctx?.registerTool) {
    for (const tool of nativeTools) ctx.registerTool(tool)
    registered = true
  } else if (ctx?.provideContext) {
    ctx.provideContext({ tools: nativeTools })
    registered = true
  }
  $('transport').textContent = registered
    ? 'Native WebMCP and browser bridge'
    : 'Browser bridge · Native WebMCP unavailable'
  async function callTool(name, input) {
    const tool = tools.find((t) => t.name === name)
    if (!tool) throw Error('Unknown tool')
    return tool.invoke(input)
  }
  window.__geistFactoryWebMCP = {
    tools: nativeTools,
    registered,
    listTools: () =>
      tools.map(({ name, description, inputSchema }) =>
        structuredClone({ name, description, inputSchema }),
      ),
    callTool,
    invoke: callTool,
    get calls() {
      return structuredClone(calls)
    },
  }
}
