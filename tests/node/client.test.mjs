// 设置页浏览器半边（lib/client.js）的测试：像 DeepSeek 的模块加载器那样运行这个文件，
// 用一个极简的“假 React”把页面画出来、点按钮，检查它向宿主半边发的请求对不对。
import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const SOURCE = fs.readFileSync(new URL('../../lib/client.js', import.meta.url), 'utf8')

// ---------- 极简 React：函数组件 + useState/useEffect/useCallback/useRef，够测这个页面 ----------
function miniReact() {
  const Fragment = Symbol('Fragment')
  const store = new Map()
  let cur = null
  let idx = 0
  let dirty = false
  const pending = []
  const same = (a, b) => Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((x, i) => Object.is(x, b[i]))
  const React = {
    Fragment,
    createElement(type, props, ...children) { return { type, props: props || {}, children } },
    useState(init) {
      const i = idx++
      if (!(i in cur.hooks)) cur.hooks[i] = { v: typeof init === 'function' ? init() : init }
      const cell = cur.hooks[i]
      return [cell.v, (nv) => { const v = typeof nv === 'function' ? nv(cell.v) : nv; if (!Object.is(v, cell.v)) { cell.v = v; dirty = true } }]
    },
    useRef(v) { const i = idx++; if (!(i in cur.hooks)) cur.hooks[i] = { current: v }; return cur.hooks[i] },
    useCallback(fn, deps) {
      const i = idx++
      const c = cur.hooks[i]
      if (c && same(c.deps, deps)) return c.fn
      cur.hooks[i] = { fn, deps }
      return fn
    },
    useEffect(fn, deps) {
      const i = idx++
      const c = cur.hooks[i]
      if (c && deps !== undefined && same(c.deps, deps)) return
      const cell = { deps, cleanup: c && c.cleanup }
      cur.hooks[i] = cell
      pending.push(() => { if (typeof cell.cleanup === 'function') cell.cleanup(); cell.cleanup = fn() })
    },
  }
  const renderTree = (node, path) => {
    if (node === null || node === undefined || typeof node === 'boolean') return []
    if (typeof node === 'string' || typeof node === 'number') return [String(node)]
    if (Array.isArray(node)) {
      return node.flatMap((n, i) => renderTree(n, `${path}.${n && n.props && n.props.key != null ? `k${n.props.key}` : i}`))
    }
    if (node.type === Fragment) return renderTree(node.children, `${path}F`)
    if (typeof node.type === 'function') {
      const key = `${path}:${node.type.name || 'anon'}`
      let inst = store.get(key)
      if (!inst) { inst = { hooks: [] }; store.set(key, inst) }
      const prev = [cur, idx]
      cur = inst
      idx = 0
      const kids = node.children.length ? (node.children.length === 1 ? node.children[0] : node.children) : node.props.children
      const out = node.type({ ...node.props, children: kids })
      ;[cur, idx] = prev
      return renderTree(out, `${key}>`)
    }
    return [{ tag: node.type, props: node.props, children: renderTree(node.children, `${path}/${node.type}`) }]
  }
  const tick = () => new Promise((r) => setTimeout(r, 0))
  let tree = []
  return {
    React,
    async render(el) {
      for (let round = 0; round < 30; round += 1) {
        dirty = false
        tree = renderTree(el, 'root')
        const effects = pending.splice(0)
        for (const e of effects) e()
        for (let i = 0; i < 5; i += 1) await tick()
        if (!dirty && pending.length === 0) break
      }
      return tree
    },
    unmount() {
      for (const inst of store.values()) for (const h of inst.hooks) if (h && typeof h.cleanup === 'function') h.cleanup()
      store.clear()
    },
  }
}

const textOf = (nodes) => nodes.map((n) => (typeof n === 'string' ? n : textOf(n.children))).join('')
function findAll(nodes, pred, out = []) {
  for (const n of nodes) {
    if (typeof n === 'string') continue
    if (pred(n)) out.push(n)
    findAll(n.children, pred, out)
  }
  return out
}
const button = (tree, label) => {
  const b = findAll(tree, (n) => n.tag === 'button' && textOf(n.children) === label)[0]
  assert.ok(b, `找不到按钮“${label}”：${textOf(tree).slice(0, 300)}`)
  return b
}

function loadBundle(mini) {
  let captured = null
  const appended = []
  const sandbox = {
    window: { __ModuleLoader__: { load: (x) => { captured = x } } },
    document: { querySelector: () => (appended.length ? appended[0] : null), createElement: () => ({ dataset: {} }), head: { appendChild: (t) => appended.push(t) } },
    setTimeout, clearTimeout, AbortController, console, Date, Math, Number, String, Object, Array, JSON, Promise, Symbol, Error,
  }
  vm.runInNewContext(SOURCE, sandbox, { filename: 'client.js' })
  const exp = captured.factory((name) => {
    if (name === 'react') return mini.React
    throw new Error(`没想到会 require ${name}`)
  })
  return { id: captured.id, exp, appended }
}

const READY = {
  version: '1.2.0', home: 'C:\\h', control: true, error: '',
  setup: { state: 'ready', text: '运行环境准备好了', percent: null, error: '', detail: [] },
  engine: { running: true, pid: 9, startedAt: 1, restarts: 0, lastExit: '' },
  state: {
    models_ready: true,
    persona: { name: '小抖', avatar_url: '' },
    agent: { running: false, label: '休息中', detail: '', logged_in: true, browser_hidden: true, alert: '' },
    mood: { label: '开心', emoji: '😊' },
    growth: { level: 3, stage_name: '小可爱' },
    usage: [{ key: 'videos', label: '看视频', used: 12, limit: 100, pct: 12 }, { key: 'replies_dm', label: '回复私信', used: 3, limit: 0, unlimited: true }],
    counts: { pending_count: 2 },
    events: { items: [{ id: 1, ts: '2026-11-28 09:41:00', title: '给一个猫猫视频点了赞', detail: '太可爱了' }] },
    wishes: [],
  },
}

const RULES = {
  active_start: '09:00', active_end: '23:00', limits: { videos: 100, likes: 40, comments: 20, collects: 10, publishes: 1, cost: 10 },
  skip_ads: true, collect_enabled: true, engage_comments: true, listen_enabled: true, at_friends_enabled: true, group_enabled: true,
  douyin_emoji: true, sticker_dm: true, sticker_comment: false, sensitive_guard: true, owner_enabled: true, cmd_confirm: true,
  publish_enabled: true, voice_auto: false,
}

function fakeCtx(handler) {
  const regs = []
  const calls = []
  const ctx = {
    slots: { inject: (name, fn) => fn(), register: (opts, Comp) => { regs.push({ opts, Comp }); return () => {} } },
    connection: { rpc: { call: async (path, endpoint, payload, signal) => {
      assert.equal(path, '/api')
      assert.ok(signal && typeof signal.aborted === 'boolean')
      calls.push({ endpoint, args: payload.args })
      return handler(endpoint, payload.args)
    } } },
    get(k) { return this[k] },
  }
  return { ctx, regs, calls }
}

test('按模块加载器的格式登记；在设置里加一页“AI也要刷抖音”和它的图标', () => {
  const mini = miniReact()
  const { id, exp, appended } = loadBundle(mini)
  assert.equal(id, 'dsh-douyin-helper')
  assert.deepEqual([...exp.inject], ['slots', 'connection'])
  const { ctx, regs } = fakeCtx(() => ({ ok: true, value: READY }))
  exp.apply(ctx)
  const section = regs.find((r) => r.opts.name === 'settings.section')
  assert.equal(section.opts.id, 'douyin-helper')
  assert.equal(section.opts.label(), 'AI也要刷抖音')
  assert.equal(typeof section.opts.order, 'number')
  const icon = regs.find((r) => r.opts.name === 'settings.section.icon')
  assert.equal(icon.opts.id, 'douyin-helper')
  assert.equal(appended.length, 1, '样式只加一次')
  exp.apply(ctx)
  assert.equal(appended.length, 1)
})

test('仪表盘：显示她在做什么、今天的数字，点“开始刷抖音”发 invoke(start_agent)', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const { ctx, regs, calls } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: READY }
    if (endpoint === 'douyinHelper/invoke') return { ok: true, value: { ok: true, data: true } }
    return { ok: false, error: { code: 'gateway/x', message: 'no' } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  let tree = await mini.render(mini.React.createElement(Section, { close() {} }))
  const text = textOf(tree)
  for (const s of ['小抖', '休息中', '开始刷抖音', '今天', '看视频', '12 / 100', '她刚刚在做什么', '09:41', '给一个猫猫视频点了赞', '有 2 条消息等你处理']) {
    assert.ok(text.includes(s), `仪表盘里应该有“${s}”`)
  }
  assert.equal(calls[0].endpoint, 'douyinHelper/snapshot')
  assert.equal(JSON.stringify(calls[0].args), '{}')   // 对象来自另一个 vm 环境，按 JSON 比
  button(tree, '开始刷抖音').props.onClick()
  tree = await mini.render(mini.React.createElement(Section, { close() {} }))
  assert.ok(calls.some((c) => c.endpoint === 'douyinHelper/invoke' && c.args.action === 'start_agent' && c.args.payload === null))
  button(tree, '打开完整控制面板').props.onClick()
  await mini.render(mini.React.createElement(Section, { close() {} }))
  assert.ok(calls.some((c) => c.args && c.args.action === 'open_panel' && c.args.payload[0] === 'dashboard'))
  mini.unmount()
})

test('功能开关：读出设置，改开关和数字后保存，只发改过的项（limits 整个带上）', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const saved = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: READY }
    if (args.action === 'get_rules') return { ok: true, value: { ok: true, data: RULES } }
    if (args.action === 'save_rules') { saved.push(args.payload); return { ok: true, value: { ok: true, data: { ok: true } } } }
    return { ok: true, value: { ok: true, data: true } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  button(tree, '功能开关').props.onClick()
  tree = await mini.render(el)
  const text = textOf(tree)
  for (const s of ['刷视频', '刷到广告直接划走', '主人的命令先发确认清单', '每天模型花费上限（元）', '更多设置']) assert.ok(text.includes(s), s)
  assert.equal(button(tree, '保存').props.disabled, true, '没改东西不能保存')
  const switches = findAll(tree, (n) => n.tag === 'button' && n.props.role === 'switch')
  const skipAds = switches.find((n) => n.props['aria-label'] === '刷到广告直接划走')
  assert.equal(skipAds.props['aria-checked'], 'true')
  skipAds.props.onClick()
  const videos = findAll(tree, (n) => n.tag === 'input' && n.props.type === 'number')[0]
  videos.props.onChange({ target: { value: '50' } })
  tree = await mini.render(el)
  assert.equal(button(tree, '保存').props.disabled, false)
  button(tree, '保存').props.onClick()
  tree = await mini.render(el)
  assert.equal(saved.length, 1)
  const [patch] = saved[0]
  assert.equal(patch.skip_ads, false)
  assert.equal(patch.limits.videos, 50)
  assert.equal(patch.limits.likes, 40, 'limits 里没改的项也带上')
  assert.deepEqual(Object.keys(patch).sort(), ['limits', 'skip_ads'])
  mini.unmount()
})

test('桌宠：读设置、点“摸摸头”；运行环境：能重新启动软件', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const invoked = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: READY }
    invoked.push(args)
    if (args.action === 'get_pet') {
      return { ok: true, value: { ok: true, data: { settings: { enabled: true, size: 1, chatter: true, sync: true }, status: { running: true },
        actions: [{ id: 'stand', label: '站立', role: 'idle' }, { id: 'pat', label: '摸头', role: 'click' }, { id: 'balloon', label: '吹气球', role: 'random' }] } } }
    }
    return { ok: true, value: { ok: true, data: true } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  button(tree, '桌宠').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('显示桌宠'))
  button(tree, '摸摸头').props.onClick()
  button(tree, '吹气球').props.onClick()
  tree = await mini.render(el)
  assert.ok(invoked.some((a) => a.action === 'pet_action' && a.payload[0] === 'pat'))
  assert.ok(invoked.some((a) => a.action === 'pet_action' && a.payload[0] === 'balloon'))
  assert.ok(!findAll(tree, (n) => n.tag === 'button' && textOf(n.children) === '站立').length, '站立不是可点的动作')
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('插件版本 1.2.0'))
  button(tree, '重新启动软件').props.onClick()
  await mini.render(el)
  assert.ok(invoked.some((a) => a.action === 'restart_engine'))
  mini.unmount()
})

test('运行环境没准备好：仪表盘显示原因和“重试”；后台没加载时提示重启 DeepSeek', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const failed = { ...READY, state: null, engine: { running: false }, setup: { state: 'error', text: '没准备好：依赖没装上', detail: ['ERROR: No module named pip'] } }
  const invoked = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: failed }
    invoked.push(args)
    return { ok: true, value: { ok: true, data: 'started' } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  const text = textOf(tree)
  assert.ok(text.includes('运行环境没准备好'))
  assert.ok(text.includes('No module named pip'))
  button(tree, '重试').props.onClick()
  tree = await mini.render(el)
  assert.ok(invoked.some((a) => a.action === 'retry_setup'))
  mini.unmount()

  const mini2 = miniReact()
  const b2 = loadBundle(mini2)
  const f2 = fakeCtx(() => ({ ok: false, error: { code: 'gateway/definition-unavailable', message: 'x' } }))
  b2.exp.apply(f2.ctx)
  const S2 = f2.regs.find((r) => r.opts.name === 'settings.section').Comp
  const t2 = await mini2.render(mini2.React.createElement(S2, { close() {} }))
  assert.ok(textOf(t2).includes('重启 DeepSeek Harness'))
  mini2.unmount()
})
