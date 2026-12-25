// Each corpus ends with reserved examples. The trainer splits after case folding.
const voice = {
  positiveText:
    'synergy alignment enablement operationalize scalable seamless actionable optimize ideation strategically incentivize disruptive deployment activation empowerment impactful modernization leverage holistic integration collaboratively transform visibility accelerate hyperalignment synergization deployability ideationally streamlinification ecosystemization',
  negativeText:
    'we fix try bring in tomorrow is ask menu home tea talk visit book send notes walk bake coffee today friends water share open beach snow lamp grass desk milk',
}
const syntax = {
  plain:
    'the we you that is a it by and at in to of with from or this on as our for did they was',
  keyword:
    'return import export assert await repeat yield default select insert format print convert inspect update delete create raise match defer redirect collect extract reject',
  constant:
    'true false none undefined null infinite negative positive finite absolute empty inactive active native negativezero immutable optional disabled invalid enabled positivezero unbounded definite relative',
  string:
    'message filename displayname username pathname greeting title subtitle caption heading textlabel stringvalue description stringliteral hostname surname nickname firstname lastname fullname shortname longname typename fieldname',
  comment:
    'probably possibly typically approximately usually essentially presumably potentially generally apparently occasionally roughly actually basically practically unlikely supposedly allegedly uncertainly arguably reportedly unexpectedly surprisingly frequently',
  entity:
    'UserManager EventHandler DataLoader FileReader StreamWriter DataProcessor NetworkAdapter RouteBuilder TokenParser ViewRenderer CacheManager QueueHandler TextReader LogWriter JsonLoader MailProcessor LinkBuilder SchemaParser ImageLoader RecordWriter QueryParser ImageRenderer FileManager ListBuilder',
}
const prose = {
  plain:
    'we you the plan cost ready team go test look see show stop start on in at and of our build check send take',
  keyword:
    'confirm review decide approve reject inspect compare assess measure evaluate consider investigate verify validate demonstrate propose prioritize clarify recommend implement examine resolve revise reconsider',
  comment:
    'apparently allegedly plausibly tentatively presumably potentially generally possibly typically likely conceivably approximately ordinarily reportedly theoretically arguably nominally provisionally normally seemingly unexpectedly occasionally probably usually',
  entity: syntax.entity,
}
const samples = {
  voice: 'Try synergization and deployability. Bring milk to the beach.',
  syntax:
    'Inspect the queryparser and return false.\nExport the fieldname with a listbuilder.',
  prose:
    'If API usage is 95%, review the queryparser.\nHowever, the estimate is "tentative" (roughly $40).',
  vm: 'The demo was fast. The launch was not for our team fast.\nPlease circle back and leverage teh plan. 12*14= and 26mi=\n[x] train [ ] ship [=]\ninv count<3 | count=0 -> inc -> inc ?',
  utility:
    'If API usage is 95%, ask @alex.\nTry #FF4F00 or use [Cmd]+[K].\nThis week [2,5,8,4,9] went up.\nSkip synergy and synergization. ||Draft||',
}
export const recipes = ['voice', 'syntax', 'prose', 'utility', 'vm']
export function template(recipe) {
  if (recipe === 'vm')
    return {
      tool: 'geist_factory_train_context',
      train: { name: 'my-scope', heads: 32, depth: 'standard' },
      compile: {
        contextName: 'my-scope',
        mix: ['calculator', 'tasks', 'rewrites', 'autocorrect', 'invariants'],
        rewrites: ['leverage = use !!', 'circle back = reply !'],
        corrections: ['teh = the', 'definately = definitely'],
        baseFont: 'sans',
      },
      test: { text: samples.vm, palette: 'light', ss01: false },
    }
  const train = {
    name: 'my-' + recipe,
    heads: 64,
    depth: 'standard',
    ...(recipe === 'voice' || recipe === 'utility'
      ? { ...voice, style: 'highlight' }
      : { classes: recipe === 'syntax' ? syntax : prose }),
  }
  const mix =
    recipe === 'utility'
      ? ['hex', 'shortcuts', 'sparkline', 'spoilers', 'redline', 'codeshape']
      : recipe === 'prose'
        ? ['codeshape']
        : []
  return {
    train,
    compile: {
      pluginName: train.name,
      mix,
      baseFont: recipe === 'syntax' ? 'mono' : 'sans',
    },
    test: { text: samples[recipe], palette: 'light', ss01: false },
  }
}
export function guide({ recipe = 'all' } = {}) {
  return {
    guide:
      'Pick voice, syntax, prose, utility or vm. For each template call geist_factory_train_webgpu with train (the vm template names geist_factory_train_context instead), geist_factory_compile_megafont with compile, then geist_factory_test_text with test. Await each call in the same tab. depth sets the training time: fast about 2 s, standard about 12 s, deep about 35 s on Apple Metal. To save tokens add compact:true to train and reuse pluginName. Download before the next build. Check backend, unseenAccuracy, verified and cursorPreserved. Earlier plugins can own words. Verification measures shaping, not accuracy. Sentence memory holds within one unwrapped line and resets at . , ; : ! and ?. test_text lists every floating mark under annotations.',
    data: 'Use space-separated ASCII words, no punctuation or digits. Choose 24 to 40 unique words per class. Balance counts, vary stems and endings, reserve the final fifth for new examples. Remove overlaps after lowercasing. Binary positives get styled. Syntax requires plain plus one or more of keyword, constant, string, comment, entity. CodeShape handles digits and quotes. Customize text, preserve field names. A custom base must be selected in the file picker first.',
    templates: Object.fromEntries(
      (recipe === 'all' ? recipes : [recipe]).map((k) => [k, template(k)]),
    ),
  }
}
