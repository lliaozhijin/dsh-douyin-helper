// 数据存放位置（plugin/datadir.mjs）和“搬数据”（index.mjs 的 move_data）的测试：不启动 DeepSeek，也不启动 Python。
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import fs from 'node:fs'
import os from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import * as dd from '../../plugin/datadir.mjs'
import * as rt from '../../plugin/runtime.mjs'
import { createHelper, pickFolderCommand } from '../../index.mjs'

const tmp = () => fs.mkdtempSync(join(os.tmpdir(), 'aiw-dd-'))
const write = (f, s) => { fs.mkdirSync(join(f, '..'), { recursive: true }); fs.writeFileSync(f, s) }
const until = async (fn, ms = 3000) => {
  const t = Date.now()
  while (!fn()) {
    if (Date.now() - t > ms) throw new Error('等太久了')
    await new Promise((r) => setTimeout(r, 10))
  }
}

function seedData(dir) {
  write(join(dir, 'app.db'), 'x'.repeat(5000))
  write(join(dir, 'browser_profile', 'Default', 'Cookies'), 'cookie')
  write(join(dir, 'browser_profile', 'SingletonLock'), 'lock')
  write(join(dir, 'drafts', '3', 'a.png'), 'png')
  write(join(dir, 'control.json'), '{"port":1}')
  fs.mkdirSync(join(dir, 'reports'), { recursive: true })
}

test('数据文件夹：插件配置 dataDir > 设置页选的 > 默认 home\\data', () => {
  const home = tmp()
  assert.deepEqual(dd.resolveDataDir(home, {}), { dir: join(home, 'data'), source: 'default' })
  dd.writePointer(home, join(home, 'elsewhere'))
  assert.equal(dd.readPointer(home), join(home, 'elsewhere'))
  assert.deepEqual(dd.resolveDataDir(home, {}), { dir: join(home, 'elsewhere'), source: 'custom' })
  assert.deepEqual(dd.resolveDataDir(home, { dataDir: join(home, 'cfg') }), { dir: join(home, 'cfg'), source: 'config' })
  const L = rt.resolveLayout({ home }, {})
  assert.equal(L.data, join(home, 'elsewhere'))
  assert.equal(L.log, join(home, 'elsewhere', 'logs', 'dsh-plugin.log'))
  assert.equal(L.dataSource, 'custom')
  assert.equal(L.dataDefault, join(home, 'data'))
  assert.equal(L.venv, join(home, 'venv'), '运行环境还在 home 里')
  dd.clearPointer(home)
  assert.equal(dd.readPointer(home), '')
  fs.writeFileSync(join(home, dd.POINTER_FILE), '{坏的')
  assert.equal(dd.resolveDataDir(home, {}).source, 'default', '记录文件坏了就用默认位置')
})

test('设置页选的数据文件夹不见了：不悄悄新建一个空的，准备环境时报出来', async () => {
  const home = tmp()
  const gone = join(home, 'gone')
  dd.writePointer(home, gone)
  assert.match(dd.missingReason(gone, 'custom'), /不见了/)
  assert.equal(dd.missingReason(join(home, 'data'), 'default'), '', '默认位置没有就新建')
  await assert.rejects(rt.ensureRuntime({ root: home, config: { home }, env: {} }), (e) => e.code === 'DATA_MISSING' && /找不到她的数据文件夹/.test(e.message))
  assert.equal(fs.existsSync(gone), false, '没有新建空文件夹')
  fs.mkdirSync(gone)
  dd.markData(gone)
  assert.equal(dd.missingReason(gone, 'custom'), '', '有标记文件就算是她的数据')
})

test('检查新位置：拒绝空的、相对路径、网络共享、现在的文件夹和它里面、插件会清掉的地方', async () => {
  const home = tmp()
  const L = rt.layout(home)
  seedData(L.data)
  const opts = { L, current: L.data, forbidden: [L.apps, L.venv, L.setup], env: {} }
  const bad = async (dir, re) => {
    const r = await dd.checkTarget(dir, opts)
    assert.equal(r.ok, false, dir)
    assert.match(r.error, re, dir)
  }
  await bad('', /先选/)
  await bad('relative/dir', /完整的路径/)
  await bad('\\\\server\\share\\x', /网络/)
  await bad(L.data, /就是现在/)
  await bad(join(L.data, 'sub'), /里面/)
  await bad(join(L.apps, '1.0'), /插件更新/)
  await bad(join(L.venv), /插件更新/)
  const sysEnv = { ...opts, env: { SystemRoot: join(home, 'win') } }
  const r = await dd.checkTarget(join(home, 'win', 'x'), sysEnv)
  assert.equal(r.ok, false)
  assert.match(r.error, /系统文件夹/)
})

test('检查新位置：新文件夹可以搬；有别的东西的文件夹放到里面的专门文件夹；已有她的数据可以直接改用', async () => {
  const home = tmp()
  const L = rt.layout(home)
  seedData(L.data)
  const opts = { L, current: L.data, forbidden: [], env: {} }
  const fresh = join(tmp(), 'new', 'deep')
  const a = await dd.checkTarget(`"${fresh}"`, opts)
  assert.equal(a.ok, true)
  assert.equal(a.dir, fresh)
  assert.equal(a.canMove, true)
  assert.equal(a.canSwitch, false)
  assert.equal(a.existing, false)
  assert.ok(a.needBytes >= 5000, '算出要复制多少')
  assert.ok(a.needBytes < 6000, '不算临时文件和锁文件')
  assert.equal(fs.existsSync(join(fresh, '..')), false, '检查完不留下空文件夹')

  const busy = tmp()
  write(join(busy, 'my-notes.txt'), 'hi')
  const b = await dd.checkTarget(busy, opts)
  assert.equal(b.ok, true)
  assert.equal(b.dir, join(busy, dd.SUBFOLDER))
  assert.equal(b.canMove, true)

  const old = tmp()
  write(join(old, 'app.db'), 'old')
  const c = await dd.checkTarget(old, opts)
  assert.equal(c.existing, true)
  assert.equal(c.canSwitch, true)
  assert.equal(c.canMove, false, '不往已有数据的文件夹里搬（不合并两份记忆）')

  const missing = await dd.checkTarget(fresh, { ...opts, currentMissing: true })
  assert.equal(missing.canMove, false)
  assert.equal(missing.canSwitch, true, '现在的找不到了：可以改用一个新文件夹')

  const od = join(tmp(), 'OneDrive', 'pet')
  const w = await dd.checkTarget(od, opts)
  assert.equal(w.ok, true)
  assert.match(w.warnings.join(), /OneDrive/)
})

test('复制数据文件夹：子文件夹和空文件夹都带上，跳过锁文件和临时文件，报进度；删旧的', async () => {
  const src = join(tmp(), 'data')
  seedData(src)
  const dst = join(tmp(), 'to')
  const seen = []
  const r = await dd.copyTree(src, dst, { onProgress: (done, total) => seen.push([done, total]) })
  assert.equal(r.files, 3)
  assert.equal(fs.readFileSync(join(dst, 'app.db'), 'utf8').length, 5000)
  assert.equal(fs.readFileSync(join(dst, 'browser_profile', 'Default', 'Cookies'), 'utf8'), 'cookie')
  assert.ok(fs.existsSync(join(dst, 'drafts', '3', 'a.png')))
  assert.ok(fs.statSync(join(dst, 'reports')).isDirectory(), '空文件夹也建好')
  assert.equal(fs.existsSync(join(dst, 'control.json')), false)
  assert.equal(fs.existsSync(join(dst, 'browser_profile', 'SingletonLock')), false)
  assert.deepEqual(seen.at(-1), [r.bytes, r.bytes])

  const left = await dd.removeTree(src)
  assert.deepEqual(left, [])
  assert.equal(fs.existsSync(src), false)
  const keep = tmp()
  write(join(keep, 'x'), '1')
  await dd.removeTree(keep, { keepDir: true })
  assert.deepEqual(fs.readdirSync(keep), [])
})

test('选择文件夹的窗口：PowerShell 用 -EncodedCommand 运行，选中的路径按 UTF-8 写回', () => {
  const c = pickFolderCommand()
  assert.equal(c.file, 'powershell.exe')
  assert.ok(c.args.includes('-STA'))
  const enc = c.args[c.args.indexOf('-EncodedCommand') + 1]
  const ps = Buffer.from(enc, 'base64').toString('utf16le')
  assert.match(ps, /FolderBrowserDialog/)
  assert.match(ps, /UTF8\.GetBytes/)
  assert.match(ps, /AIW_PICK_INIT/)
})

// ---------- 搬数据的整个过程 ----------

function fakeChild(pid) {
  const c = new EventEmitter()
  c.pid = pid
  c.stdout = new EventEmitter()
  return c
}

function mover({ copyTree, pick, pickDelay = 5, pickWaitMs } = {}) {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  seedData(L.data)
  const spawned = []
  const mounts = []
  const disposed = []
  let pid = 100
  const ctx = {
    plugin: (plugin, cfg) => {
      if (!cfg) return null
      const fork = { cfg, dispose: async () => { disposed.push(cfg) } }
      mounts.push(fork)
      return fork
    },
  }
  const helper = createHelper(ctx, { home }, {
    env: {},
    progress: { update() {}, done() {}, fail() {}, close() {} },
    ensureRuntime: async () => ({ L: rt.layout(home), appDir: join(home, 'app', 'x'), python: L.python, pythonw: L.pythonw }),
    importMcp: async () => ({ default: { apply() {} } }),
    copyTree,
    pickWaitMs,
    spawn: (file, args, opts) => {
      const c = fakeChild(pid++)
      spawned.push({ file, args, opts, child: c })
      if (file === 'powershell.exe' && pick !== undefined) {
        setTimeout(() => { if (pick) c.stdout.emit('data', Buffer.from(pick, 'utf8')); c.emit('exit', 0, null) }, pickDelay)
      }
      // 软件收到退出标记就退出
      if (file === L.pythonw) {
        const timer = setInterval(() => {
          if (fs.existsSync(opts.env.AIW_STOP_FILE)) { clearInterval(timer); c.emit('exit', 0, null) }
        }, 5)
        c.once('exit', () => clearInterval(timer))
      }
      return c
    },
  })
  return { helper, L, home, spawned, mounts, disposed }
}

const engines = (spawned, L) => spawned.filter((s) => s.file === L.pythonw)

test('搬过去：软件先停、复制、改记录、用新位置重启（剪映工具也换新位置），删掉旧的', async () => {
  const { helper, L, home, spawned, mounts, disposed } = mover()
  await helper.boot()
  assert.equal(engines(spawned, L).length, 1)
  assert.equal(mounts.length, 1)
  assert.equal(mounts[0].cfg.env.AIW_DATA_DIR, L.data)

  const target = join(tmp(), 'pet-data')
  const chk = await helper.invoke('check_data_dir', { dir: target })
  assert.equal(chk.ok, true)
  assert.equal(chk.data.canMove, true)
  assert.match(chk.data.tips.join(), /要复制/)

  const r = await helper.invoke('move_data', { dir: target, mode: 'move', deleteOld: true })
  assert.equal(r.ok, true)
  assert.equal(helper.state.move.state, 'working')
  const during = await helper.invoke('start_agent', null)
  assert.equal(during.ok, false, '搬的时候不让她干活')
  await helper.moving
  assert.equal(helper.state.move.state, 'done', helper.state.move.text)
  assert.match(helper.state.move.text, /搬好了/)

  assert.equal(fs.readFileSync(join(target, 'app.db'), 'utf8').length, 5000)
  assert.ok(fs.existsSync(join(target, dd.DATA_MARK)))
  assert.equal(dd.readPointer(home), target)
  assert.equal(fs.existsSync(L.data), false, '旧的删掉了')
  assert.equal(helper.L.data, target)
  assert.equal(helper.L.log, join(target, 'logs', 'dsh-plugin.log'))

  const runs = engines(spawned, L)
  assert.equal(runs.length, 2, '用新位置重新启动了软件')
  assert.equal(runs[1].opts.env.AIW_DATA_DIR, target)
  assert.equal(runs[1].opts.env.AIW_STOP_FILE, join(target, 'dsh-stop.flag'))
  assert.equal(disposed.length, 1, '旧的剪映工具卸下了')
  assert.equal(mounts.length, 2)
  assert.equal(mounts[1].cfg.env.AIW_DATA_DIR, target)

  const snap = await helper.snapshot()
  assert.equal(snap.data.dir, target)
  assert.equal(snap.data.source, 'custom')
  assert.equal(snap.move.state, 'done')

  // 改回默认位置：搬回 home\data，记录文件删掉
  const back = await helper.invoke('move_data', { dir: join(home, 'data'), mode: 'move', deleteOld: false })
  assert.equal(back.ok, true)
  await helper.moving
  assert.equal(helper.state.move.state, 'done', helper.state.move.text)
  assert.equal(dd.readPointer(home), '')
  assert.equal(helper.L.data, join(home, 'data'))
  assert.equal(helper.L.dataSource, 'default')
  assert.ok(fs.existsSync(join(target, 'app.db')), '没勾“删掉原来的”就留着')
  assert.match(helper.state.move.text, /还留着/)

  const stopping = helper.stop()
  await stopping
})

test('改用那里已有的数据：不复制、不动现在这份', async () => {
  const { helper, L, home, spawned } = mover()
  await helper.boot()
  const other = tmp()
  write(join(other, 'app.db'), 'other')
  const wrong = await helper.invoke('move_data', { dir: other, mode: 'move' })
  assert.equal(wrong.ok, false)
  assert.match(wrong.error, /已经有她的数据/)
  const r = await helper.invoke('move_data', { dir: other, mode: 'switch' })
  assert.equal(r.ok, true)
  await helper.moving
  assert.equal(helper.state.move.state, 'done')
  assert.equal(dd.readPointer(home), other)
  assert.equal(fs.readFileSync(join(other, 'app.db'), 'utf8'), 'other')
  assert.equal(fs.readFileSync(join(L.data, 'app.db'), 'utf8').length, 5000, '原来那份还在')
  assert.equal(engines(spawned, L).at(-1).opts.env.AIW_DATA_DIR, other)
  await helper.stop()
})

test('复制失败：删掉复制了一半的，还用原来的位置，软件照常重启', async () => {
  const boom = async (src, dst) => {
    fs.mkdirSync(dst, { recursive: true })
    fs.writeFileSync(join(dst, 'app.db'), 'half')
    throw new Error('文件被占用，复制不了：app.db')
  }
  const { helper, L, home, spawned } = mover({ copyTree: boom })
  await helper.boot()
  const target = join(tmp(), 'nope')
  const r = await helper.invoke('move_data', { dir: target, mode: 'move', deleteOld: true })
  assert.equal(r.ok, true)
  await helper.moving
  assert.equal(helper.state.move.state, 'error')
  assert.match(helper.state.move.text, /没搬成.*数据没动/)
  assert.equal(fs.existsSync(target), false, '复制了一半的删掉了')
  assert.equal(dd.readPointer(home), '')
  assert.equal(helper.L.data, L.data)
  assert.ok(fs.existsSync(join(L.data, 'app.db')), '原来的数据还在')
  const runs = engines(spawned, L)
  assert.equal(runs.length, 2)
  assert.equal(runs[1].opts.env.AIW_DATA_DIR, L.data)
  await helper.stop()
})

test('数据位置写在插件配置里：设置页不能改；“浏览…”把选中的路径带回来', async () => {
  const home = join(tmp(), 'home')
  const helper = createHelper({}, { home, dataDir: join(home, 'cfg') }, {
    env: {}, progress: { update() {}, done() {}, fail() {}, close() {} },
    ensureRuntime: async () => { throw new Error('不用') },
  })
  const snap = await helper.snapshot()
  assert.equal(snap.data.locked, true)
  const r = await helper.invoke('check_data_dir', { dir: join(home, 'x') })
  assert.equal(r.ok, false)
  assert.match(r.error, /dataDir/)

  const picked = join(tmp(), '桌宠数据')
  const { helper: h2, spawned } = mover({ pick: picked })
  const p = await h2.invoke('pick_folder', { initial: 'C:\\x' })
  assert.deepEqual(p, { ok: true, data: { dir: picked, seq: 1 } })
  const ps = spawned.find((s) => s.file === 'powershell.exe')
  assert.equal(ps.opts.env.AIW_PICK_INIT, 'C:\\x')
  assert.equal(ps.opts.windowsHide, false, '不能藏：不然选择窗口也被藏起来')
  const { helper: h3 } = mover({ pick: '' })
  const none = await h3.invoke('pick_folder', {})
  assert.equal(none.data.cancelled, true)

  // 选得慢：先返回 pending，结果从 snapshot().pick 里拿；窗口开着时再点“浏览…”不会再开一个
  const { helper: h4, spawned: sp4 } = mover({ pick: picked, pickDelay: 120, pickWaitMs: 20 })
  const first = await h4.invoke('pick_folder', {})
  assert.deepEqual(first, { ok: true, data: { pending: true, seq: 1 } })
  assert.equal((await h4.snapshot()).pick.open, true)
  const again = await h4.invoke('pick_folder', {})
  assert.equal(again.data.seq, 1)
  assert.equal(sp4.filter((s) => s.file === 'powershell.exe').length, 1)
  await until(() => !h4.state.pick.open)
  const after = await h4.snapshot()
  assert.deepEqual(after.pick, { open: false, seq: 1, dir: picked, paths: [picked], cancelled: false, error: '' })
})
