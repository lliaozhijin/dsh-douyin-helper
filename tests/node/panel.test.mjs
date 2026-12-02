// 设置页的宿主半边（plugin/panel.mjs）和插件入口 createHelper 的测试：不启动 DeepSeek，也不启动 Python。
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import fs from 'node:fs'
import http from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import * as panel from '../../plugin/panel.mjs'
import * as rt from '../../plugin/runtime.mjs'
import { createHelper, resolveDshKey } from '../../index.mjs'

const tmp = () => fs.mkdtempSync(join(tmpdir(), 'dshp-'))

// 和 app/control.py 说同一种话的假软件
function fakeEngine(dataDir, token, handler) {
  const calls = []
  const server = http.createServer((req, res) => {
    let body = ''
    req.on('data', (c) => { body += c })
    req.on('end', () => {
      const send = (code, obj) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(obj)) }
      if (req.headers['x-aiw-token'] !== token) return send(403, { ok: false, error: '口令不对' })
      const { method, args } = JSON.parse(body)
      calls.push({ method, args })
      send(200, handler(method, args))
    })
  })
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      fs.mkdirSync(dataDir, { recursive: true })
      fs.writeFileSync(join(dataDir, 'control.json'), JSON.stringify({ port: server.address().port, pid: 1 }))
      resolve({ server, calls, close: () => new Promise((r) => server.close(r)) })
    })
  })
}

class FakeService {
  constructor(ctx, name) { this.ctx = ctx; this.name = name }
}

test('服务带着 Gateway 认得的绑定和方法标记，参数名能从源码读出来', () => {
  const Cls = panel.makeServiceClass(FakeService, { snapshot: async () => ({ a: 1 }), invoke: async (a, p) => ({ a, p }), call: async (m, a) => ({ m, a }) })
  const svc = new Cls({})
  assert.equal(svc.name, 'douyinHelper')
  assert.equal(svc.typertRemote.service, svc)
  assert.equal(svc.typertRemote.serviceKey, 'douyinHelper')
  assert.equal(svc.typertRemote.namespace, 'douyinHelper')
  const desc = Object.getPrototypeOf(svc)[panel.REMOTE_METHODS_KEY]
  assert.equal(desc.version, 1)
  assert.deepEqual(desc.methods.map((m) => [m.method, m.invocation.kind]), [['snapshot', 'direct'], ['invoke', 'direct'], ['call', 'direct']])
  // 和 Gateway 的 methodParameterNames 一样的读法
  const names = (fn) => {
    const s = Function.prototype.toString.call(fn)
    const body = s.slice(s.indexOf('(') + 1, s.indexOf(')', s.indexOf('(') + 1)).trim()
    return body ? body.split(',').map((x) => x.trim()) : []
  }
  assert.deepEqual(names(Cls.prototype.snapshot), [])
  assert.deepEqual(names(Cls.prototype.invoke), ['action', 'payload'])
  assert.deepEqual(names(Cls.prototype.call), ['method', 'args'])
})

test('找 Service 基类：优先用 DeepSeek 正在用的那一份，没有再按包名导入', async () => {
  class Service {}
  class Gateway extends Service {}
  const ctx = { get: (k) => (k === 'typertGateway' ? new Gateway() : undefined) }
  assert.equal(await panel.loadServiceBase(ctx, async () => ({ Service: FakeService })), Service)
  assert.equal(await panel.loadServiceBase({}, async () => ({ Service: FakeService })), FakeService)
  assert.equal(await panel.loadServiceBase({}, async () => { throw new Error('no') }), null)
  assert.equal(await panel.loadServiceBase({}, async () => ({})), null)
})

test('和软件说话：带口令、读 control.json 找端口；没开时说清楚', async () => {
  const data = tmp()
  assert.deepEqual(await panel.callEngine(data, 'tok', 'get_state'), { ok: false, error: '软件还没准备好', offline: true })
  const eng = await fakeEngine(data, 'secret-token-123456', (m, a) => ({ ok: true, data: { m, a } }))
  try {
    assert.deepEqual(await panel.callEngine(data, 'secret-token-123456', 'get_rules', [1, 'x']), { ok: true, data: { m: 'get_rules', a: [1, 'x'] } })
    const bad = await panel.callEngine(data, 'wrong', 'get_rules')
    assert.equal(bad.ok, false)
  } finally {
    await eng.close()
  }
  assert.deepEqual(panel.asArgs(undefined), [])
  assert.deepEqual(panel.asArgs(null), [])
  assert.deepEqual(panel.asArgs('x'), ['x'])
  assert.deepEqual(panel.asArgs([1, 2]), [1, 2])
  assert.equal(panel.slimState({ persona: { avatar_url: 'x'.repeat(300000) } }).persona.avatar_url, '')
  assert.equal(panel.slimState({ persona: { avatar_url: 'data:small' } }).persona.avatar_url, 'data:small')
})

function fakeChild(pid = 4321) {
  const c = new EventEmitter()
  c.pid = pid
  return c
}

function helperWith({ ensure, onSpawn, resolveKey } = {}) {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const spawned = []
  const plugins = []
  const progress = { update() {}, done() {}, fail() {}, close() {} }
  const ctx = { plugin: (p) => plugins.push(p) }
  const helper = createHelper(ctx, { home, jianyingMcp: false }, {
    env: {},
    progress,
    ensureRuntime: ensure || (async ({ status }) => { status({ text: '装依赖', percent: 40 }); return { L, appDir: join(home, 'app', 'x'), python: L.python, pythonw: L.pythonw } }),
    spawn: (file, args, opts) => {
      const c = fakeChild()
      spawned.push({ file, args, opts, child: c })
      onSpawn?.(file, args, opts, c)
      return c
    },
    importer: async () => ({ Service: FakeService }),
    ...(resolveKey ? { resolveKey, keyRefreshMs: 3600000 } : {}),
  })
  return { helper, L, spawned, plugins }
}

test('DeepSeek Harness 的 API Key：经凭据服务读（和它自带的插件一个读法），读不到看环境变量', async () => {
  const ctx = (impl) => ({ get: (name) => (name === 'credentials' ? impl : undefined) })
  assert.equal(await resolveDshKey(ctx({ resolve: async (ref) => (ref === 'DEEPSEEK_API_KEY' ? { value: ' sk-a ' } : null) }), {}), 'sk-a')
  assert.equal(await resolveDshKey(ctx({ resolve: async () => 'sk-b' }), {}), 'sk-b')
  assert.equal(await resolveDshKey(ctx({ resolve: async () => { throw new Error('no') } }), { DEEPSEEK_API_KEY: 'sk-env' }), 'sk-env')
  assert.equal(await resolveDshKey(ctx(undefined), { DEEPSEEK_API_KEY: 'sk-env' }), 'sk-env')
  assert.equal(await resolveDshKey({}, {}), '')
  assert.equal(await resolveDshKey(null, {}), '')
})

test('软件启动时带上 DeepSeek Harness 的 Key；换了 Key 经本机接口告诉软件；设置页调不到 dsh_key', async () => {
  let key = 'sk-1'
  const { helper, L, spawned } = helperWith({ resolveKey: async () => key })
  await helper.boot()
  const run = spawned.find((s) => s.file === L.pythonw)
  assert.equal(run.opts.env.AIW_DSH_DEEPSEEK_KEY, 'sk-1')
  assert.equal(helper.hasKey, true)
  const token = run.opts.env.AIW_CONTROL_TOKEN
  const eng = await fakeEngine(L.data, token, (m, a) => (m === 'dsh_key' ? { ok: true, data: { has_key: !!a[0] } } : { ok: true, data: null }))
  try {
    assert.equal(await helper.refreshKey(), false)                  // 没变：不打扰软件
    assert.equal(eng.calls.length, 0)
    key = 'sk-2'
    assert.equal(await helper.refreshKey(), true)
    assert.deepEqual(eng.calls.at(-1), { method: 'dsh_key', args: ['sk-2'] })
    const no = await helper.call('dsh_key', ['sk-evil'])
    assert.equal(no.ok, false)
    assert.ok(!eng.calls.some((c) => c.args[0] === 'sk-evil'))
    const snap = await helper.snapshot()
    assert.equal(snap.dshKey, true)
    assert.ok(!JSON.stringify(snap).includes('sk-2'), '仪表盘里不带 Key 本身')
  } finally {
    await eng.close()
  }
  const stopping = helper.stop()
  run.child.emit('exit', 0, null)
  await stopping
})

test('设置页：准备好环境后启动软件（带口令），仪表盘从软件取数据，按钮转给软件', async () => {
  let eng
  const { helper, L, spawned, plugins } = helperWith()
  assert.equal(await helper.registerPanel(), true)
  assert.equal(plugins.length, 1)
  const svc = new plugins[0]({})
  const early = await svc.snapshot()
  assert.equal(early.engine.running, false)
  assert.equal(early.state, null)

  await helper.boot()
  assert.equal(helper.state.setup.state, 'ready')
  const run = spawned.find((s) => s.file === L.pythonw)
  assert.ok(run, '用 pythonw 启动软件')
  const token = run.opts.env.AIW_CONTROL_TOKEN
  assert.ok(token && token.length >= 32)
  assert.equal(run.opts.env.AIW_DATA_DIR, L.data)
  assert.equal(run.opts.windowsHide, false)

  eng = await fakeEngine(L.data, token, (m, a) => {
    if (m === 'get_state') return { ok: true, data: { agent: { running: false }, persona: { name: '小抖' } } }
    if (m === 'start_agent') return { ok: true, data: true }
    return { ok: false, error: `没有 ${m}` }
  })
  try {
    const snap = await svc.snapshot()
    assert.equal(snap.engine.running, true)
    assert.equal(snap.control, true)
    assert.equal(snap.state.persona.name, '小抖')
    assert.deepEqual(await svc.invoke('start_agent', null), { ok: true, data: true })
    assert.deepEqual(eng.calls.at(-1), { method: 'start_agent', args: [] })
    await svc.invoke('save_rules', [{ skip_ads: false }])
    assert.deepEqual(eng.calls.at(-1), { method: 'save_rules', args: [{ skip_ads: false }] })
    const no = await svc.invoke('rm_rf', null)
    assert.equal(no.ok, false)
    assert.match(no.error, /不支持/)
    assert.ok(!eng.calls.some((c) => c.method === 'rm_rf'), '不在名单里的操作不转给软件')
  } finally {
    await eng.close()
  }

  // 打开文件夹：插件自己做
  const r = await svc.invoke('open_home', null)
  assert.equal(r.ok, true)
  assert.deepEqual(spawned.at(-1).args, [L.home])
  assert.equal(spawned.at(-1).file, 'explorer.exe')

  // 停插件：先写退出标记，软件退出后不再重开
  const stopping = helper.stop()
  assert.ok(fs.existsSync(join(L.data, 'dsh-stop.flag')))
  run.child.emit('exit', 0, null)
  await stopping
  assert.equal(helper.state.engine.running, false)
})

test('准备环境失败：仪表盘显示原因和最后几行记录；点“重试”重新准备，成功后启动软件', async () => {
  let attempt = 0
  const ensure = async () => {
    attempt += 1
    if (attempt === 1) { const e = new Error('依赖没装上'); e.tail = ['ERROR: No module named pip']; throw e }
    return { L: null, appDir: '/x', python: 'p', pythonw: 'pw' }
  }
  const { helper, spawned, plugins } = helperWith({ ensure })
  await helper.registerPanel()
  const svc = new plugins[0]({})
  await helper.boot()
  let snap = await svc.snapshot()
  assert.equal(snap.setup.state, 'error')
  assert.match(snap.setup.text, /依赖没装上/)
  assert.deepEqual(snap.setup.detail, ['ERROR: No module named pip'])
  assert.equal(spawned.length, 0)
  const no = await svc.invoke('start_agent', null)
  assert.equal(no.ok, false)
  assert.match(no.error, /还没准备好/)

  assert.deepEqual(await svc.invoke('retry_setup', null), { ok: true, data: 'started' })
  for (let i = 0; i < 50 && helper.state.setup.state !== 'ready'; i += 1) await new Promise((r) => setTimeout(r, 10))
  await helper.boot()           // 已经在运行：不会再开一个
  snap = await svc.snapshot()
  assert.equal(snap.setup.state, 'ready')
  assert.equal(spawned.length, 1)
  assert.equal(spawned[0].file, 'pw')
  const stopping = helper.stop()
  spawned[0].child.emit('exit', 0, null)
  await stopping
})

test('软件崩了自动重开（最多 3 次）；重新启动按钮先等旧的退出', async () => {
  const { helper, spawned } = helperWith()
  await helper.boot()
  assert.equal(spawned.length, 1)
  const first = spawned[0].child
  const restarting = helper.invoke('restart_engine', null)
  first.emit('exit', 0, null)
  assert.deepEqual(await restarting, { ok: true, data: true })
  assert.equal(spawned.length, 2)
  assert.notEqual(spawned[1].opts.env.AIW_CONTROL_TOKEN, spawned[0].opts.env.AIW_CONTROL_TOKEN, '每次启动换口令')
  const stopping = helper.stop()
  spawned[1].child.emit('exit', 0, null)
  await stopping
})

test('完整控制面板调软件（douyinHelper/call）：原样转给软件，名字不对的不转；慢的操作等得久一点', async () => {
  const { helper, L, spawned, plugins } = helperWith()
  await helper.registerPanel()
  const svc = new plugins[0]({})
  const before = await svc.call('get_state', [])
  assert.equal(before.ok, false)
  assert.match(before.error, /还没准备好|没在运行/)
  await helper.boot()
  const run = spawned.find((s) => s.file === L.pythonw)
  const eng = await fakeEngine(L.data, run.opts.env.AIW_CONTROL_TOKEN, (m, a) => (m === 'oops' ? { ok: false, error: '找不到这个草稿' } : { ok: true, data: { m, a } }))
  try {
    assert.deepEqual(await svc.call('get_memory', ['events', '', '']), { ok: true, data: { m: 'get_memory', a: ['events', '', ''] } })
    assert.deepEqual(eng.calls.at(-1), { method: 'get_memory', args: ['events', '', ''] })
    assert.deepEqual(await svc.call('save_rules', [{ skip_ads: false }]), { ok: true, data: { m: 'save_rules', a: [{ skip_ads: false }] } })
    assert.deepEqual(await svc.call('oops', []), { ok: false, error: '找不到这个草稿' })
    const n = eng.calls.length
    for (const bad of ['../x', 'Get_state', '__proto__', '', 'a'.repeat(60), 'rm -rf']) {
      const r = await svc.call(bad, [])
      assert.equal(r.ok, false, bad)
    }
    assert.equal(eng.calls.length, n, '名字不对的一个都没转给软件')
  } finally {
    await eng.close()
  }
  assert.equal(panel.panelTimeout('get_state'), 10000)
  assert.equal(panel.panelTimeout('draft_ai_image'), 150000)
  assert.equal(panel.panelTimeout('save_rules'), 60000)
  const stopping = helper.stop()
  run.child.emit('exit', 0, null)
  await stopping
})

test('完整控制面板选文件：pick_paths 按要求弹“选文件 / 选几个文件 / 选文件夹”，把选中的路径全部带回来；字体按 base64 给', async () => {
  const picked = ['D:\\素材\\a.mp4', 'D:\\素材\\b 2.mp4']
  const { helper, spawned, plugins } = helperWith({
    onSpawn: (file, args, opts, c) => {
      if (file !== 'powershell.exe') return
      c.stdout = new EventEmitter()
      const out = opts.env.AIW_PICK_MODE === 'folder' ? 'D:\\素材' : opts.env.AIW_PICK_MODE === 'file' ? picked[0] : picked.join('\r\n')
      setTimeout(() => { c.stdout.emit('data', Buffer.from(out, 'utf8')); c.emit('exit', 0, null) }, 5)
    },
  })
  await helper.registerPanel()
  const svc = new plugins[0]({})
  const files = await svc.invoke('pick_paths', { mode: 'files', filter: '视频|*.mp4;*.mov', title: '选要剪的视频' })
  assert.deepEqual(files.data.paths, picked)
  const ps = spawned.filter((s) => s.file === 'powershell.exe')
  assert.equal(ps[0].opts.env.AIW_PICK_MODE, 'files')
  assert.equal(ps[0].opts.env.AIW_PICK_FILTER, '视频|*.mp4;*.mov')
  assert.equal(ps[0].opts.env.AIW_PICK_TITLE, '选要剪的视频')
  assert.equal(ps[0].opts.env.AIW_PICK_INIT, '', '选文件时不默认打开她的数据文件夹')
  const one = await svc.invoke('pick_paths', { mode: 'file', filter: '程序|*.exe' })
  assert.deepEqual(one.data.paths, [picked[0]])
  const dir = await svc.invoke('pick_paths', { mode: 'folder', title: '选剪映草稿文件夹' })
  assert.equal(dir.data.dir, 'D:\\素材')
  const weird = await svc.invoke('pick_paths', { mode: 'rm', filter: 'x'.repeat(1000) })
  assert.equal(spawned.filter((s) => s.file === 'powershell.exe').at(-1).opts.env.AIW_PICK_MODE, 'folder', '不认识的方式按选文件夹')
  assert.equal(spawned.filter((s) => s.file === 'powershell.exe').at(-1).opts.env.AIW_PICK_FILTER.length, 400)
  assert.equal(weird.ok, true)
  // 弹窗的 PowerShell 脚本：三种方式都有
  const { PICK_FOLDER_PS } = await import('../../index.mjs')
  for (const s of ['FolderBrowserDialog', 'OpenFileDialog', 'Multiselect', 'AIW_PICK_FILTER', 'FileNames']) assert.ok(PICK_FOLDER_PS.includes(s), s)

  const font = await svc.invoke('panel_font', null)
  assert.equal(font.ok, true)
  const buf = Buffer.from(font.data, 'base64')
  assert.ok(buf.length > 100000, '是那个卡通字体文件')
  assert.equal(buf.readUInt32BE(0), 0x00010000, 'TrueType 字体')
})

test('启动软件时告诉它桌宠图片解在哪', async () => {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const { helper, spawned } = helperWith({ ensure: async () => ({ L, appDir: join(home, 'app', 'x'), python: L.python, pythonw: L.pythonw, sprites: join(home, 'sprites', 'abc') }) })
  await helper.boot()
  const run = spawned.find((s) => s.file === L.pythonw)
  assert.equal(run.opts.env.AIW_SPRITES_DIR, join(home, 'sprites', 'abc'))
  const stopping = helper.stop()
  run.child.emit('exit', 0, null)
  await stopping
})
