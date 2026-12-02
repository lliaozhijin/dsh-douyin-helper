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

function loadBundle(mini, extraWindow = {}) {
  let captured = null
  const appended = []
  const sandbox = {
    window: { __ModuleLoader__: { load: (x) => { captured = x } }, ...extraWindow },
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

test('标签页：控制面板菜单栏的每一项各是一个标签页，加上“运行环境”；页面放在同一个 iframe 里切换；页面下面写着作者 liaozhijin', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const { ctx, regs, calls } = fakeCtx((endpoint) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: READY }
    return { ok: true, value: { ok: true, data: true } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  const tabs = findAll(tree, (n) => n.tag === 'button' && n.props.role === 'tab').map((n) => textOf(n.children))
  assert.deepEqual(tabs, ['仪表盘', '历史记录', '消息中心', '记忆', '作品', '人设', '桌宠', '模型与 API Key', '规则与预算', '其他功能', '设置', '运行环境'])
  const sel = () => findAll(tree, (n) => n.tag === 'button' && n.props.role === 'tab' && n.props['aria-selected']).map((n) => textOf(n.children))
  assert.deepEqual(sel(), ['仪表盘'], '默认是仪表盘')
  let frames = findAll(tree, (n) => n.tag === 'iframe')
  assert.equal(frames.length, 1, '页面放在 iframe 里')
  assert.equal(frames[0].props.className, 'aiwd-frame')
  assert.equal(frames[0].props.src, undefined, 'iframe 不加载别的地址，界面由插件写进去')
  assert.equal(frames[0].props.hidden, undefined)
  const text = textOf(tree)
  for (const s of ['作者：liaozhijin', '插件版本 1.2.0', '桌宠美术设计 谢欣雨Rain']) assert.ok(text.includes(s), s)
  for (const s of ['完整控制面板', '放大']) assert.ok(!text.includes(s), '不再是整个控制面板嵌进来：' + s)
  button(tree, '规则与预算').props.onClick()
  tree = await mini.render(el)
  assert.deepEqual(sel(), ['规则与预算'])
  assert.match(findAll(tree, (n) => n.tag === 'iframe')[0].props.title, /规则与预算/)
  assert.deepEqual(calls.map((c) => c.endpoint), ['douyinHelper/snapshot'], '设置页自己只读 snapshot，页面里的按钮由页面自己调')
  // 运行环境页签：页面先藏起来（不重新加载），作者也在
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  frames = findAll(tree, (n) => n.tag === 'iframe')
  assert.equal(frames.length, 1)
  assert.equal(frames[0].props.hidden, true)
  assert.ok(textOf(tree).includes('作者：liaozhijin'))
  mini.unmount()
})

test('插件版的页面跟着 DeepSeek 的配色：主题 dsh，没有粉色 / 蓝白主题可选；页面里自己跳页时标签跟着走', () => {
  assert.ok(SOURCE.includes('data-theme=\\"dsh\\" class=\\"aiw-in-dsh\\"') || SOURCE.includes('data-theme="dsh" class="aiw-in-dsh"'))
  assert.ok(SOURCE.includes('--dsw-alias-bg-layer-1'))
  assert.ok(/IN_DSH \? "dsh"/.test(SOURCE), '插件版固定用 dsh 主题')
  assert.ok(SOURCE.includes('window.__aiwOnPage'), '页面里跳页会告诉标签栏')
  assert.ok(SOURCE.includes('window.__aiwShowPage'), '标签栏能让页面换页')
})

test('控制面板：软件没开 / 正在启动 / 正在搬数据 / 在准备运行环境时说清楚；“启动软件”调 restart_engine', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const snap = { ...READY, state: null, engine: { running: false, lastExit: '退出码 1' } }
  const invoked = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: snap }
    invoked.push(args)
    return { ok: true, value: { ok: true, data: 'started' } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  assert.ok(textOf(tree).includes('软件没在运行'))
  assert.ok(textOf(tree).includes('上次退出：退出码 1'))
  assert.equal(findAll(tree, (n) => n.tag === 'iframe').length, 0)
  button(tree, '启动软件').props.onClick()
  tree = await mini.render(el)
  assert.ok(invoked.some((a) => a.action === 'restart_engine'))
  mini.unmount()

  const { EngineGate } = exp.__test
  const gate = async (s) => {
    const m = miniReact()
    const t = await m.render(m.React.createElement(EngineGate, { snap: s, act: async () => true, busy: false, goEnv() {} }))
    m.unmount()
    return textOf(t)
  }
  // EngineGate 用的是加载 bundle 时那份“假 React”的 h，换一个 mini 也能画（结构一样）
  assert.ok((await gate({ ...READY, state: null })).includes('软件正在启动'))
  assert.ok((await gate({ ...READY, move: { state: 'working', text: '正在复制… 1 MB / 9 MB', percent: 11 } })).includes('正在搬她的数据'))
  const preparing = await gate({ ...READY, setup: { state: 'working', text: '正在装依赖', percent: 40 } })
  assert.ok(preparing.includes('正在准备运行环境') && preparing.includes('正在装依赖'))
})

function panelApi(handler) {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const { ctx, calls } = fakeCtx(handler)
  return { api: exp.__test.makeApi(ctx), calls, t: exp.__test }
}

test('完整面板调软件：原样转给 douyinHelper/call，软件的回话原样交回界面；出错也给界面一个 { ok:false }', async () => {
  const { api, calls, t } = panelApi((endpoint, args) => {
    if (endpoint !== 'douyinHelper/call') return { ok: false, error: { code: 'x', message: '不该调到这里' } }
    if (args.method === 'boom') return { ok: false, error: { code: 'gateway/handler-failed', message: '软件没开' } }
    if (args.method === 'bad') return { ok: true, value: { ok: false, error: '找不到这个草稿' } }
    return { ok: true, value: { ok: true, data: { method: args.method, args: args.args } } }
  })
  let closed = false
  const bridge = t.panelBridge(api, () => closed)
  assert.equal(JSON.stringify(await bridge('get_state', [])), JSON.stringify({ ok: true, data: { method: 'get_state', args: [] } }))
  assert.equal(JSON.stringify(await bridge('save_rules', [{ skip_ads: false }])), JSON.stringify({ ok: true, data: { method: 'save_rules', args: [{ skip_ads: false }] } }))
  assert.equal(calls[0].endpoint, 'douyinHelper/call')
  assert.equal(JSON.stringify(calls[0].args), JSON.stringify({ method: 'get_state', args: [] }))
  assert.equal(JSON.stringify(await bridge('bad', [1])), JSON.stringify({ ok: false, error: '找不到这个草稿' }))
  const boom = await bridge('boom', [])
  assert.equal(boom.ok, false)
  assert.equal(boom.error, '软件没开')
  // 设置页关掉以后：不再回话（界面已经没了，别再动它）
  closed = true
  const n = calls.length
  const late = await Promise.race([bridge('get_state', []), new Promise((r) => setTimeout(() => r('还在等'), 50))])
  assert.equal(late, '还在等')
  assert.equal(calls.length, n, '关掉以后不再调软件')
})

test('完整面板里要选文件的地方：先在 DeepSeek 这边弹窗选好，再把选好的路径交给软件', async () => {
  const picked = ['D:\\素材\\a.mp4', 'D:\\素材\\b.mp4']
  const pickReq = []
  let seq = 0
  const { api, calls, t } = panelApi((endpoint, args) => {
    if (endpoint === 'douyinHelper/invoke' && args.action === 'pick_paths') {
      pickReq.push(args.payload)
      seq += 1
      if (seq === 1) return { ok: true, value: { ok: true, data: { pending: true, seq } } }   // 第一次：选得慢，结果从 snapshot 里拿
      return { ok: true, value: { ok: true, data: { paths: picked, seq } } }
    }
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: { pick: { open: false, seq: 1, paths: picked, dir: picked[0], cancelled: false, error: '' } } }
    if (endpoint === 'douyinHelper/call') return { ok: true, value: { ok: true, data: { picked: args.args } } }
    return { ok: false, error: { code: 'x', message: 'no' } }
  })
  const bridge = t.panelBridge(api, () => false)
  const r = await bridge('tools_pick', ['cut_files'])
  assert.equal(JSON.stringify(r.data.picked), JSON.stringify(['cut_files', picked]))
  assert.equal(pickReq[0].mode, 'files')
  assert.match(pickReq[0].filter, /\*\.mp4/)
  await bridge('card_bg_upload', [])
  await bridge('draft_add_files', [7])
  await bridge('tools_pick', ['jy_exe'])
  await bridge('tools_pick', ['jy_drafts'])
  const sent = calls.filter((c) => c.endpoint === 'douyinHelper/call').map((c) => JSON.stringify(c.args))
  assert.deepEqual(sent, [
    JSON.stringify({ method: 'tools_pick', args: ['cut_files', picked] }),
    JSON.stringify({ method: 'card_bg_upload', args: [0, picked] }),
    JSON.stringify({ method: 'draft_add_files', args: [7, picked] }),
    JSON.stringify({ method: 'tools_pick', args: ['jy_exe', picked] }),
    JSON.stringify({ method: 'tools_pick', args: ['jy_drafts', picked] }),
  ])
  assert.deepEqual(pickReq.map((p) => p.mode), ['files', 'files', 'files', 'file', 'folder'])
  assert.match(pickReq[3].filter, /\*\.exe/)
  assert.match(pickReq[4].title, /剪映草稿/)
  // 选择窗口打不开：告诉界面原因，不调软件
  const { api: api2, calls: calls2, t: t2 } = panelApi((endpoint) => {
    if (endpoint === 'douyinHelper/invoke') return { ok: true, value: { ok: false, error: '已经开着一个选择窗口了' } }
    return { ok: true, value: { ok: true, data: true } }
  })
  const r2 = await t2.panelBridge(api2, () => false)('tools_pick', ['cookies'])
  assert.equal(r2.ok, false)
  assert.equal(r2.error, '已经开着一个选择窗口了')
  assert.equal(calls2.filter((c) => c.endpoint === 'douyinHelper/call').length, 0)
})

test('完整面板的代码：要选文件的接口都在软件的接口里；界面里没有写在标签上的事件代码', () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  assert.deepEqual(Object.keys(exp.__test.PICKERS).sort(), ['card_bg_upload', 'draft_add_files', 'tools_pick'])
  assert.ok(SOURCE.includes('function runPanel(window, document, setTimeout, setInterval, clearTimeout, clearInterval)'))
  assert.ok(!/\son(click|error|load|change|input)="/.test(SOURCE.slice(SOURCE.indexOf('const PANEL_DOC'))), '不能有 onclick="..." 这样的写法（DeepSeek 的页面可能不让运行）')
  assert.ok(!SOURCE.includes('assets/mascot.svg'), '吉祥物图片已经内嵌')
  assert.ok(!/\beval\(|new Function\(/.test(SOURCE), '不用 eval')
})

test('运行环境没准备好：控制面板页签显示原因和“重试”；后台没加载时提示重启 DeepSeek', async () => {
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

test('运行环境 → 数据存放位置：显示现在的位置；“浏览…”选文件夹后自动检查，“搬过去”带上删旧的选项', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const snap = { ...READY, data: { dir: 'C:\\h\\data', source: 'default', defaultDir: 'C:\\h\\data', missing: '', locked: false }, move: { state: 'idle' } }
  const invoked = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: snap }
    invoked.push(args)
    if (args.action === 'pick_folder') {           // 选得慢：先 pending，下一次 snapshot 里有结果
      snap.pick = { open: false, seq: 4, dir: 'D:\\桌宠数据', cancelled: false, error: '' }
      return { ok: true, value: { ok: true, data: { pending: true, seq: 4 } } }
    }
    if (args.action === 'check_data_dir') {
      return { ok: true, value: { ok: true, data: { dir: 'D:\\桌宠数据', canMove: true, canSwitch: false, existing: false, tips: ['要复制 120 MB，那里还有 80 GB 空间'], warnings: [] } } }
    }
    if (args.action === 'move_data') return { ok: true, value: { ok: true, data: { started: true } } }
    return { ok: true, value: { ok: true, data: true } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  let text = textOf(tree)
  for (const s of ['数据存放位置', 'C:\\h\\data', '默认位置', '记忆（app.db）']) assert.ok(text.includes(s), s)
  assert.equal(button(tree, '检查').props.disabled, true, '没填路径不能检查')
  assert.equal(findAll(tree, (n) => n.tag === 'button' && textOf(n.children) === '改回默认位置').length, 0, '已经是默认位置')

  button(tree, '浏览…').props.onClick()
  tree = await mini.render(el)
  assert.equal(button(tree, '选择中…').props.disabled, true)
  await new Promise((r) => setTimeout(r, 900))         // 等设置页从 snapshot 里拿到选好的文件夹
  tree = await mini.render(el)
  const pick = invoked.find((a) => a.action === 'pick_folder')
  assert.equal(pick.payload.initial, 'C:\\h\\data')
  const chk = invoked.find((a) => a.action === 'check_data_dir')
  assert.equal(chk.payload.dir, 'D:\\桌宠数据')
  text = textOf(tree)
  assert.ok(text.includes('要复制 120 MB'))
  const box = findAll(tree, (n) => n.tag === 'input' && n.props.type === 'checkbox')[0]
  assert.equal(box.props.checked, true, '默认搬完删掉原来的')
  button(tree, '搬过去').props.onClick()
  tree = await mini.render(el)
  const mv = invoked.find((a) => a.action === 'move_data')
  assert.equal(JSON.stringify(mv.payload), JSON.stringify({ dir: 'D:\\桌宠数据', mode: 'move', deleteOld: true }))

  // 搬的时候：显示进度，按钮都不能点；控制面板页签也显示在搬
  snap.move = { state: 'working', text: '正在复制… 10 MB / 120 MB', percent: 8, at: 2 }
  tree = await mini.render(el)
  text = textOf(tree)
  assert.ok(text.includes('正在复制… 10 MB / 120 MB'))
  assert.equal(button(tree, '浏览…').props.disabled, true)
  button(tree, '仪表盘').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('正在搬她的数据'), '搬数据的时候页面先不打开')
  assert.equal(findAll(tree, (n) => n.tag === 'iframe').length, 0)
  mini.unmount()
})

test('数据文件夹找不到了：控制面板页签的错误卡片上能直接去换位置；已有数据的文件夹显示“改用那里的数据”', async () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const snap = {
    ...READY, state: null, engine: { running: false },
    setup: { state: 'error', code: 'DATA_MISSING', text: '没准备好：找不到她的数据文件夹 E:\\pet', detail: [] },
    data: { dir: 'E:\\pet', source: 'custom', defaultDir: 'C:\\h\\data', missing: '找不到 E:\\ 盘（移动硬盘、U 盘没插上？）', locked: false },
    move: { state: 'idle' },
  }
  const invoked = []
  const { ctx, regs } = fakeCtx((endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: snap }
    invoked.push(args)
    if (args.action === 'check_data_dir') {
      return { ok: true, value: { ok: true, data: { dir: 'C:\\h\\data', canMove: false, canSwitch: true, existing: true, tips: ['那里已经有她的数据了'], warnings: [] } } }
    }
    return { ok: true, value: { ok: true, data: { started: true } } }
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  let tree = await mini.render(el)
  button(tree, '换数据位置').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('移动硬盘、U 盘没插上'))
  button(tree, '改回默认位置').props.onClick()
  tree = await mini.render(el)
  assert.equal(invoked.find((a) => a.action === 'check_data_dir').payload.dir, 'C:\\h\\data')
  assert.equal(findAll(tree, (n) => n.tag === 'button' && textOf(n.children) === '搬过去').length, 0)
  button(tree, '改用那里的数据').props.onClick()
  await mini.render(el)
  const mv = invoked.find((a) => a.action === 'move_data')
  assert.equal(mv.payload.mode, 'switch')
  assert.equal(mv.payload.deleteOld, false)
  mini.unmount()
})


// ---------- 插件版本和一键更新 ----------

const NEWER = { state: 'done', newer: true, latest: '1.4.0', current: '1.3.0', notes: ['设置页可以一键更新了'], publishedAt: '2026-11-01T00:00:00.000Z', matureAt: '', checkedAt: 1, error: '' }
const LISTED = {
  status: 'listed', installed: '1.3.0', registry: 'https://registry.npmmirror.com/', omitted: 0, attempts: [],
  versions: [
    { version: '1.5.0-rc.1', prerelease: true, bundle: true, tags: ['next'] },
    { version: '1.4.0', prerelease: false, bundle: true, tags: ['latest'] },
  ],
}

function memoryStorage() {
  const m = new Map()
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), m }
}

async function openSection(snap, handler, storage) {
  const mini = miniReact()
  const { exp } = loadBundle(mini, storage ? { localStorage: storage } : {})
  const invoked = []
  const { ctx, regs } = fakeCtx(async (endpoint, args) => {
    if (endpoint === 'douyinHelper/snapshot') return { ok: true, value: snap }
    invoked.push({ endpoint, args })
    return handler(endpoint, args)
  })
  exp.apply(ctx)
  const Section = regs.find((r) => r.opts.name === 'settings.section').Comp
  const el = mini.React.createElement(Section, { close() {} })
  return { mini, el, invoked, exp }
}

test('有新版本：控制面板上面提示“去更新”；一键更新交给 DeepSeek 的插件管理，跳过预发布版，带上镜像和请求号', async () => {
  const snap = { ...READY, name: 'dsh-douyin-helper', version: '1.3.0', update: NEWER }
  const storage = memoryStorage()
  const { mini, el, invoked } = await openSection(snap, (endpoint, args) => {
    if (endpoint === 'pluginManager/listBundles') return { ok: true, value: [{ name: 'other' }, { name: 'dsh-douyin-helper', update: 'registry', version: '1.3.0' }] }
    if (endpoint === 'pluginManager/listVersions') return { ok: true, value: LISTED }
    if (endpoint === 'pluginManager/updateBundle') {
      assert.equal(JSON.parse(storage.getItem('aiw.dsh-douyin-helper.updated')).to, '1.4.0', '更新前记下要更新到哪个版本')
      return { ok: true, value: { from: '1.3.0', to: '1.4.0', step: 'install', result: { changed: true, application: 'applied', stage: 'install', target: 'dsh-douyin-helper' } } }
    }
    return { ok: true, value: { ok: true, data: true } }
  }, storage)
  let tree = await mini.render(el)
  assert.ok(textOf(tree).includes('插件有新版本 1.4.0（现在是 1.3.0）'))
  button(tree, '去更新').props.onClick()
  tree = await mini.render(el)
  let text = textOf(tree)
  for (const s of ['插件版本 1.3.0', '有新版本 1.4.0', '设置页可以一键更新了']) assert.ok(text.includes(s), s)
  button(tree, '一键更新到 1.4.0').props.onClick()
  tree = await mini.render(el)
  text = textOf(tree)
  assert.ok(text.includes('更新好了：现在是 1.4.0'), text.slice(0, 400))
  const lv = invoked.find((c) => c.endpoint === 'pluginManager/listVersions')
  assert.equal(JSON.stringify(lv.args), JSON.stringify({ name: 'dsh-douyin-helper', options: {} }))
  const ub = invoked.find((c) => c.endpoint === 'pluginManager/updateBundle')
  assert.equal(ub.args.name, 'dsh-douyin-helper')
  assert.equal(ub.args.version, '1.4.0', '不装预发布版')
  assert.equal(ub.args.options.registry, 'https://registry.npmmirror.com/')
  assert.match(ub.args.options.requestId, /^aiw-update-/)
  mini.unmount()

  // 新版本的设置页打开时：记号对上了，说一声“已经更新到 1.4.0 了”，然后把记号删掉
  const after = { ...READY, name: 'dsh-douyin-helper', version: '1.4.0', update: { ...NEWER, newer: false, latest: '1.4.0' } }
  const again = await openSection(after, () => ({ ok: true, value: [] }), storage)
  let t2 = await again.mini.render(again.el)
  button(t2, '运行环境').props.onClick()
  t2 = await again.mini.render(again.el)
  assert.ok(textOf(t2).includes('已经更新到 1.4.0 了'))
  assert.equal(storage.getItem('aiw.dsh-douyin-helper.updated'), null)
  again.mini.unmount()
})

test('从 git 装的：不给一键更新按钮，告诉她怎么换成 npm 装法', async () => {
  const snap = { ...READY, name: 'dsh-douyin-helper', version: '1.3.0', update: NEWER }
  const { mini, el } = await openSection(snap, (endpoint) => {
    if (endpoint === 'pluginManager/listBundles') return { ok: true, value: [{ name: 'dsh-douyin-helper', version: '1.3.0', source: 'github:lliaozhijin/dsh-douyin-helper' }] }
    return { ok: true, value: { ok: true, data: true } }
  })
  let tree = await mini.render(el)
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  const text = textOf(tree)
  assert.equal(findAll(tree, (n) => n.tag === 'button' && /一键更新/.test(textOf(n.children))).length, 0)
  assert.ok(text.includes('github:lliaozhijin/dsh-douyin-helper'))
  assert.ok(text.includes('用 npm 包名 dsh-douyin-helper 重新添加'))
  mini.unmount()
})

test('更新时连接断了（插件正在被替换）：问 DeepSeek 这次安装的结果；没有 HMR 时提示重启', async () => {
  const snap = { ...READY, name: 'dsh-douyin-helper', version: '1.3.0', update: NEWER }
  const { mini, el, invoked } = await openSection(snap, (endpoint) => {
    if (endpoint === 'pluginManager/listBundles') return { ok: true, value: [{ name: 'dsh-douyin-helper', update: 'registry', version: '1.3.0' }] }
    if (endpoint === 'pluginManager/listVersions') return { ok: true, value: LISTED }
    if (endpoint === 'pluginManager/updateBundle') throw new Error('socket closed')
    if (endpoint === 'pluginManager/waitForInstall') return { ok: true, value: { changed: true, application: 'restart-required', stage: 'install', target: 'dsh-douyin-helper' } }
    return { ok: true, value: { ok: true, data: true } }
  })
  let tree = await mini.render(el)
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  button(tree, '一键更新到 1.4.0').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('新版本 1.4.0 已经装好，重启 DeepSeek 后生效'))
  const w = invoked.find((c) => c.endpoint === 'pluginManager/waitForInstall')
  assert.equal(w.args.requestId, invoked.find((c) => c.endpoint === 'pluginManager/updateBundle').args.options.requestId)
  mini.unmount()
})

test('更新失败说人话：兼容性、网络、刚发布、装回原版本', () => {
  const mini = miniReact()
  const { exp } = loadBundle(mini)
  const { failText } = exp.__test
  assert.match(failText({ from: '1.3.0', to: '1.4.0', step: 'check', result: { application: 'failed', error: { code: 'incompatible-version' } } }), /先把 DeepSeek 更新.*什么都没动/)
  assert.match(failText({ from: '1.3.0', to: '1.4.0', step: 'install', result: { application: 'failed', packageResult: { kind: 'network', logPath: 'C:\\l.log' } }, restore: { application: 'applied' } }),
    /连不上 npm.*已经装回原来的版本 1\.3\.0.*C:\\l\.log/)
  assert.match(failText({ step: 'install', result: { packageResult: { unmet: 'unexpected-package' } } }), /24 小时/)
  assert.match(failText({ from: '1.3.0', step: 'install', result: { packageResult: { kind: 'unknown' } }, restore: { application: 'failed' } }), /原来的版本也没装回去/)
})

test('检查更新按钮：调 check_update；没有新版本就说已经是最新', async () => {
  const snap = { ...READY, name: 'dsh-douyin-helper', version: '1.4.0', update: { state: 'idle', newer: false, notes: [] } }
  const { mini, el, invoked } = await openSection(snap, (endpoint, args) => {
    if (endpoint === 'douyinHelper/invoke' && args.action === 'check_update') {
      snap.update = { state: 'done', newer: false, latest: '1.4.0', notes: [], checkedAt: Date.now() }
      return { ok: true, value: { ok: true, data: snap.update } }
    }
    if (endpoint === 'pluginManager/listBundles') return { ok: true, value: [{ name: 'dsh-douyin-helper', update: 'registry', version: '1.4.0' }] }
    return { ok: true, value: { ok: true, data: true } }
  })
  let tree = await mini.render(el)
  button(tree, '运行环境').props.onClick()
  tree = await mini.render(el)
  assert.ok(textOf(tree).includes('还没检查过新版本'))
  button(tree, '检查更新').props.onClick()
  tree = await mini.render(el)
  assert.ok(invoked.some((c) => c.args && c.args.action === 'check_update'))
  assert.ok(textOf(tree).includes('已经是最新版本'))
  mini.unmount()
})
