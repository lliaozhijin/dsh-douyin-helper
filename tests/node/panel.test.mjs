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
import { createHelper } from '../../index.mjs'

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
  const Cls = panel.makeServiceClass(FakeService, { snapshot: async () => ({ a: 1 }), invoke: async (a, p) => ({ a, p }) })
  const svc = new Cls({})
  assert.equal(svc.name, 'douyinHelper')
  assert.equal(svc.typertRemote.service, svc)
  assert.equal(svc.typertRemote.serviceKey, 'douyinHelper')
  assert.equal(svc.typertRemote.namespace, 'douyinHelper')
  const desc = Object.getPrototypeOf(svc)[panel.REMOTE_METHODS_KEY]
  assert.equal(desc.version, 1)
  assert.deepEqual(desc.methods.map((m) => [m.method, m.invocation.kind]), [['snapshot', 'direct'], ['invoke', 'direct']])
  // 和 Gateway 的 methodParameterNames 一样的读法
  const names = (fn) => {
    const s = Function.prototype.toString.call(fn)
    const body = s.slice(s.indexOf('(') + 1, s.indexOf(')', s.indexOf('(') + 1)).trim()
    return body ? body.split(',').map((x) => x.trim()) : []
  }
  assert.deepEqual(names(Cls.prototype.snapshot), [])
  assert.deepEqual(names(Cls.prototype.invoke), ['action', 'payload'])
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

function helperWith({ ensure, onSpawn } = {}) {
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
  })
  return { helper, L, spawned, plugins }
}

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
