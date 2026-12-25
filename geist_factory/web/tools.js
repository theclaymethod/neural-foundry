import { guide, recipes } from './guide.js'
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
const heads = {
  type: 'integer',
  enum: [8, 16, 32, 64],
  description: 'Small discrete networks that vote on each word.',
}
const depth = {
  ...choice('fast', 'standard', 'deep'),
  description:
    'Training time: about 2, 12 or 35 seconds on Apple Metal. Defaults to standard.',
}
const epochs = {
  type: 'integer',
  minimum: 1,
  maximum: 2000,
  description: 'Overrides the epochs of the chosen depth.',
}
const indices = {
  type: 'array',
  items: { type: 'integer', minimum: 0, maximum: 127 },
  minItems: 2,
  maxItems: 128,
}
const votingHeads = {
  type: 'array',
  minItems: 4,
  maxItems: 32,
  items: object(
    Object.fromEntries(
      ['next', 'votes'].map((k) => [
        k,
        {
          type: 'array',
          minItems: 9,
          maxItems: 9,
          items: {
            type: 'array',
            minItems: 1,
            maxItems: 26,
            items: { type: 'integer', minimum: -7, maximum: 8 },
          },
        },
      ]),
    ),
    ['next', 'votes'],
  ),
}
const plugin = object(
  {
    name,
    version: { type: 'integer', enum: [1, 2, 3] },
    style,
    classes: { type: 'array', items: choice('plain', ...syntax) },
    head: indices,
    transition: {
      type: 'array',
      items: { ...indices, minItems: 26, maxItems: 26 },
      minItems: 2,
      maxItems: 128,
    },
    forward: votingHeads,
    backward: votingHeads,
    bias: {
      type: 'array',
      minItems: 1,
      maxItems: 5,
      items: { type: 'integer', minimum: -56, maximum: 56 },
    },
  },
  ['version', 'name'],
)
const training = object(
  {
    name,
    positiveText: {
      ...string,
      description:
        'Space-separated words to style. Use negativeText for plain examples.',
    },
    negativeText: {
      ...string,
      description: 'Plain words, disjoint from positiveText.',
    },
    compact: {
      type: 'boolean',
      description:
        'Return a model name instead of the full transition table and loss history.',
    },
    style,
    heads,
    depth,
    epochs,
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
      if (!Object.hasOwn(properties, k))
        throw Error(
          'Unknown field ' +
            k +
            '. Choose from ' +
            Object.keys(properties).join(', '),
        )
      validate(v, properties[k], k)
    }
    if (
      schema.oneOf &&
      schema.oneOf.filter((s) =>
        s.required.every((k) => Object.hasOwn(value, k)),
      ).length !== 1
    )
      throw Error(
        'Supply positiveText AND negativeText, or classes with plain plus at least one colored class. Call geist_factory_get_skill for examples.',
      )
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
    throw Error(
      'Invalid ' +
        path +
        '. Expected ' +
        (schema.enum?.join(' or ') ||
          pattern ||
          (type === 'integer'
            ? type + ' from ' + minimum + ' to ' + maximum
            : type)),
    )
  if (
    (schema.enum && !schema.enum.includes(value)) ||
    (pattern && !new RegExp(pattern).test(value))
  )
    throw Error(
      'Invalid ' +
        path +
        '. Expected ' +
        (schema.enum?.join(' or ') ||
          pattern ||
          (type === 'integer'
            ? type + ' from ' + minimum + ' to ' + maximum
            : type)),
    )
}

export function register(
  keys,
  actions,
  ctx = document.modelContext ?? navigator.modelContext,
) {
  const calls = []
  actions.get_skill = guide
  const definitions = [
    [
      'get_skill',
      'Start here. Get training data and copy-ready train, compile and test arguments.',
      object({ recipe: choice('all', ...recipes) }),
      (r) => Object.keys(r.templates).join(', '),
    ],
    [
      'list_plugins',
      'Inspect plugins, base fonts, active mix and GPU.',
      object({}),
      (r) => r.activeMix.length + ' active plugins',
    ],
    [
      'train_webgpu',
      'Fit binary words or syntax classes locally. Reuse name as pluginName.',
      training,
      (r) =>
        [
          r.backend === 'webgpu' ? 'WebGPU' : 'CPU',
          r.heads + ' heads',
          'loss ' + r.finalLoss.toFixed(3),
        ].join(' · '),
    ],
    [
      'train_context',
      'Fit a sentence network whose memory crosses spaces. Reuse name as contextName.',
      object(
        {
          name,
          classes: {
            type: 'array',
            minItems: 2,
            maxItems: 6,
            description:
              'Put plain first. Each label describes the last word of its phrases. Omit to use the built-in negation dataset.',
            items: object(
              {
                label: { ...string, pattern: '^[A-Za-z][A-Za-z0-9 ]{0,15}$' },
                phrases: { ...string, description: 'One phrase per line.' },
              },
              ['label', 'phrases'],
            ),
          },
          heads,
          depth,
          epochs,
          compact: { type: 'boolean' },
        },
        ['name'],
      ),
      (r) =>
        [
          r.heads + ' heads',
          r.validationCount
            ? r.correct + '/' + r.validationCount + ' unseen'
            : 'no holdout',
        ].join(' · '),
    ],
    [
      'compile_megafont',
      'Build and apply a font with an optional model.',
      object({
        mix: {
          type: 'array',
          items: choice(...keys),
          description:
            'Built-ins only. Use [] and pluginName for a trained model alone.',
        },
        baseFont: choice('sans', 'mono', 'custom'),
        pluginName: {
          ...name,
          description:
            'Name returned by train_webgpu in this tab. Replaces neural_slop.',
        },
        plugin,
        contextName: {
          ...name,
          description:
            'Name returned by train_context in this tab. Runs beside pluginName.',
        },
        chips: {
          type: 'boolean',
          description:
            'Float class names above words that the word model flags.',
        },
        rewrites: {
          type: 'array',
          minItems: 1,
          maxItems: 64,
          items: string,
          description:
            'Lines such as "leverage = use !!" for the rewrites program.',
        },
        corrections: {
          type: 'array',
          minItems: 1,
          maxItems: 128,
          items: string,
          description:
            'Lines such as "teh = the" for the autocorrect program. The word needs at least as many letters as the typo.',
        },
        words: {
          type: 'array',
          items: string,
          description:
            'Redline phrases, up to 16 ASCII strings of 40 characters each.',
        },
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
      }
    }
    return { name, description, inputSchema, invoke }
  })
  const direct = ctx && ctx === document.modelContext
  const nativeTools = tools.map(({ invoke, ...tool }) => ({
    ...tool,
    execute: async (input) => {
      try {
        const result = await invoke(input)
        if (direct) return result
        return {
          content: [{ type: 'text', text: JSON.stringify(result) }],
        }
      } catch (e) {
        if (direct) return { error: e.message }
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
  async function callTool(name, input) {
    const tool = tools.find((t) => t.name === name)
    if (!tool)
      throw Error('Unknown tool. Call geist_factory_get_skill or listTools().')
    return tool.invoke(input)
  }
  window.__geistFoundryWebMCP = window.__geistFactoryWebMCP = {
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
