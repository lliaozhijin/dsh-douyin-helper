// 插件外壳（index.mjs、plugin/*.mjs）的单元测试：node --test tests/node
// 不真的下载、不真的装 Python：跑命令和下载都换成假的。
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import * as rt from '../../plugin/runtime.mjs'
import { Progress } from '../../plugin/progress.mjs'
import * as plugin from '../../index.mjs'

const tmp = () => fs.mkdtempSync(join(tmpdir(), 'dshh-'))

function fakeRoot(req = 'numpy>=1.26\n') {
  const root = tmp()
  fs.mkdirSync(join(root, 'app', '__pycache__'), { recursive: true })
  fs.mkdirSync(join(root, 'web'), { recursive: true })
  fs.mkdirSync(join(root, 'assets'), { recursive: true })
  fs.writeFileSync(join(root, 'run.py'), 'print(1)\n')
  fs.writeFileSync(join(root, 'requirements.txt'), req)
  fs.writeFileSync(join(root, 'app', 'main.py'), 'x = 1\n')
  fs.writeFileSync(join(root, 'app', 'old.pyc'), 'junk')
  fs.writeFileSync(join(root, 'app', '__pycache__', 'main.cpython-312.pyc'), 'junk')
  fs.writeFileSync(join(root, 'web', 'index.html'), '<html></html>')
  fs.writeFileSync(join(root, 'assets', 'app.ico'), 'ico')
  fs.writeFileSync(join(root, 'package.json'), JSON.stringify({ version: '9.9.9' }))
  return root
}

// 假的“跑命令”：记下每次调用；python 探测、建 venv、pip 都按真的样子回答
function fakeRunner(L, { base, pipCode = 0, noPip = false } = {}) {
  const calls = []
  const runFn = async (file, args = [], opts = {}) => {
    calls.push({ file, args, opts })
    if (file === 'powershell.exe') return { code: 1, out: '', err: '', tail: [] }
    if (args.includes('-c')) {
      const exe = file === 'py' ? base : file
      if (!exe || !fs.existsSync(exe)) { const e = new Error('spawn ENOENT'); e.code = 'ENOENT'; throw e }
      return { code: 0, out: `3 12 64\n${exe}\n`, err: '', tail: [] }
    }
    if (args[0] === '-m' && args[1] === 'venv') {
      fs.mkdirSync(join(L.venv, 'Scripts'), { recursive: true })
      fs.writeFileSync(L.python, '')
      fs.writeFileSync(L.pythonw, '')
      return { code: 0, out: '', err: '', tail: [] }
    }
    if (args[0] === '-m' && args[1] === 'pip') {
      if (args.includes('--version')) {
        return noPip ? { code: 1, out: '', err: 'No module named pip', tail: [] } : { code: 0, out: 'pip 25.0.1 from x (python 3.12)', err: '', tail: [] }
      }
      if (args.includes('-r')) {
        opts.onLine?.('Collecting numpy>=1.26')
        opts.onLine?.('  Downloading numpy-2.1.3-cp312-cp312-win_amd64.whl (12.6 MB)')
        opts.onLine?.('Installing collected packages: numpy')
        return { code: pipCode, out: '', err: '', tail: pipCode ? ['ERROR: network'] : [] }
      }
      return { code: 0, out: '', err: '', tail: [] }
    }
    const e = new Error(`spawn ${file} ENOENT`)
    e.code = 'ENOENT'
    throw e
  }
  return { calls, runFn }
}

test('默认把运行环境放在 LOCALAPPDATA 下；可以用 home 改', () => {
  assert.equal(rt.homeDir({}, { LOCALAPPDATA: '/x/Local' }), join('/x/Local', 'aiWannaTikTok-dsh'))
  assert.equal(rt.homeDir({ home: '/d/h' }, { LOCALAPPDATA: '/x' }), '/d/h')
  const L = rt.layout('/h')
  assert.equal(L.python, join('/h', 'venv', 'Scripts', 'python.exe'))
  assert.equal(L.data, join('/h', 'data'))
  assert.equal(L.log, join('/h', 'data', 'logs', 'dsh-plugin.log'))
})

test('只认 64 位的 Python 3.11 / 3.12，不要微软商店版', () => {
  const p = rt.parseProbe('3 12 64\r\nC:\\Py312\\python.exe\r\n')
  assert.deepEqual(p, { major: 3, minor: 12, bits: 64, exe: 'C:\\Py312\\python.exe' })
  assert.ok(rt.goodPython(p))
  assert.ok(rt.goodPython(rt.parseProbe('3 11 64\nC:\\a\\python.exe')))
  assert.ok(!rt.goodPython(rt.parseProbe('3 13 64\nC:\\a\\python.exe')))
  assert.ok(!rt.goodPython(rt.parseProbe('3 12 32\nC:\\a\\python.exe')))
  assert.ok(!rt.goodPython(rt.parseProbe('3 12 64\nC:\\Users\\a\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe')))
  assert.ok(!rt.goodPython(rt.parseProbe('Python was not found')))
})

test('代理地址统一成 http://（pip 不认 https:// 开头的）', () => {
  assert.equal(rt.proxyFromSetting('127.0.0.1:7890'), 'http://127.0.0.1:7890')
  assert.equal(rt.proxyFromSetting('https://127.0.0.1:7890/'), 'http://127.0.0.1:7890')
  assert.equal(rt.proxyFromSetting('http=1.2.3.4:80;https=5.6.7.8:443'), 'http://5.6.7.8:443')
  assert.equal(rt.proxyFromSetting('socks5://127.0.0.1:1080'), 'socks5://127.0.0.1:1080')
  assert.equal(rt.proxyFromSetting(''), '')
  assert.deepEqual(rt.pipAttempts(['a', 'b', 'c'], ''), [{ index: 'a', proxy: '' }, { index: 'b', proxy: '' }, { index: 'c', proxy: '' }])
  const withProxy = rt.pipAttempts(['a', 'b', 'c'], 'http://p:1')
  assert.equal(withProxy.length, 5)
  assert.deepEqual(withProxy.slice(3), [{ index: 'a', proxy: '' }, { index: 'b', proxy: '' }])
})

test('读得懂 pip 的进度输出', () => {
  assert.deepEqual(rt.pipStatus('Collecting yt-dlp[default]>=2025.11.12'), { kind: 'collect', name: 'yt-dlp' })
  assert.deepEqual(rt.pipStatus('  Downloading https://pypi.tuna.tsinghua.edu.cn/packages/aa/onnxruntime-1.20.1-cp312-cp312-win_amd64.whl (11.3 MB)'),
    { kind: 'download', name: 'onnxruntime', size: '11.3 MB' })
  assert.deepEqual(rt.pipStatus('Installing collected packages: a, b'), { kind: 'install' })
  assert.equal(rt.pipStatus('Requirement already satisfied: x'), null)
})

test('依赖清单的指纹不看注释、空行和换行符', () => {
  assert.equal(rt.reqHash('# c\nnumpy>=1\r\n\r\nPillow\n'), rt.reqHash('numpy>=1\nPillow'))
  assert.notEqual(rt.reqHash('numpy>=1'), rt.reqHash('numpy>=2'))
})

test('程序文件复制一份到 app\\<版本>；没变就不重复复制，变了换新的，旧的只留一份', async () => {
  const root = fakeRoot()
  const apps = join(tmp(), 'app')
  const files = rt.listFiles(root).map((f) => f.rel.split(/[\\/]/).join('/'))
  assert.deepEqual(files, ['app/main.py', 'web/index.html', 'assets/app.ico', 'run.py', 'requirements.txt'])
  const a = await rt.deployApp(root, apps)
  assert.ok(fs.existsSync(join(a, 'run.py')))
  assert.ok(!fs.existsSync(join(a, 'app', '__pycache__')))
  assert.equal(await rt.deployApp(root, apps), a)
  fs.writeFileSync(join(root, 'app', 'main.py'), 'x = 22\n')
  const b = await rt.deployApp(root, apps)
  assert.notEqual(b, a)
  fs.writeFileSync(join(root, 'app', 'main.py'), 'x = 333\n')
  const c = await rt.deployApp(root, apps)
  const removed = rt.cleanOldApps(apps, join(c).split(/[\\/]/).pop())
  assert.equal(removed.length, 1)
  assert.ok(fs.existsSync(c))
  assert.equal(fs.readdirSync(apps).length, 2)
  await assert.rejects(rt.deployApp(tmp(), apps), /run\.py/)
})

test('锁：上次没退干净留下的锁会被接管', async () => {
  const f = join(tmp(), 'setup', 'setup.lock')
  fs.mkdirSync(join(f, '..'), { recursive: true })
  fs.writeFileSync(f, '999999999')
  const release = await rt.takeLock(f)
  assert.equal(fs.readFileSync(f, 'utf8'), String(process.pid))
  release()
  assert.ok(!fs.existsSync(f))
})

test('Python 安装程序必须是 Python 软件基金会签名的', () => {
  assert.ok(rt.signatureOk('Valid|CN=Python Software Foundation, O=Python Software Foundation, L=Beaverton, S=Oregon, C=US'))
  assert.ok(!rt.signatureOk('NotSigned|'))
  assert.ok(!rt.signatureOk('Valid|CN=Someone Else'))
})

test('第一次：找到 Python → 建环境 → 装依赖；第二次什么命令都不跑；依赖变了只补装', async () => {
  const root = fakeRoot()
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const base = join(tmp(), 'python.exe')
  fs.writeFileSync(base, '')
  const { calls, runFn } = fakeRunner(L, { base })
  const seen = []
  const r1 = await rt.ensureRuntime({ root, config: { home }, env: { LOCALAPPDATA: tmp() }, runFn, status: (s) => seen.push(s) })
  assert.equal(r1.python, L.python)
  assert.equal(r1.pythonw, L.pythonw)
  assert.ok(fs.existsSync(join(r1.appDir, 'run.py')))
  assert.ok(calls.some((c) => c.file === base && c.args.join(' ') === `-m venv ${L.venv}`))
  const pip = calls.find((c) => c.args.includes('-r'))
  assert.equal(pip.file, L.python)
  assert.equal(pip.args[pip.args.indexOf('-r') + 1], join(r1.appDir, 'requirements.txt'))
  assert.equal(pip.args[pip.args.indexOf('-i') + 1], rt.PIP_INDEXES[0])
  assert.equal(pip.opts.env.PYTHONNOUSERSITE, '1')
  assert.ok(seen[0].show, '要下载安装时弹出进度窗口')
  assert.ok(seen.some((s) => /numpy/.test(s.text || '')))
  const stamp = JSON.parse(fs.readFileSync(L.stamp, 'utf8'))
  assert.equal(stamp.ok, true)
  assert.ok(!fs.existsSync(L.lock), '用完把锁放掉')

  calls.length = 0
  seen.length = 0
  const r2 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn, status: (s) => seen.push(s) })
  assert.equal(r2.appDir, r1.appDir)
  assert.equal(calls.length, 0, '环境好了就不起任何进程')
  assert.equal(seen.length, 0, '平常启动不弹窗口')

  fs.writeFileSync(join(root, 'requirements.txt'), 'numpy>=1.26\nrequests\n')
  const r3 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.notEqual(r3.appDir, r1.appDir)
  assert.ok(!calls.some((c) => c.args[1] === 'venv'), '环境是好的就不重建')
  assert.ok(calls.some((c) => c.args.includes('-r')))
})

test('依赖怎么都装不上：报清楚原因（带上 pip 最后几行），下次启动接着装', async () => {
  const root = fakeRoot()
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const base = join(tmp(), 'python.exe')
  fs.writeFileSync(base, '')
  const { calls, runFn } = fakeRunner(L, { base, pipCode: 1 })
  await assert.rejects(rt.ensureRuntime({ root, config: { home }, env: {}, runFn }), (e) => {
    assert.match(e.message, /依赖没装上/)
    assert.ok(e.tail.some((l) => /ERROR: network/.test(l)))
    return true
  })
  assert.equal(calls.filter((c) => c.args.includes('-r')).length, rt.PIP_INDEXES.length)
  assert.ok(!fs.existsSync(L.stamp))
  assert.ok(!fs.existsSync(L.lock))
})

test('电脑上没有 Python：下载官方安装程序、验签名、只装给当前用户', async () => {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const urls = []
  const fetchFn = async (url) => {
    urls.push(url)
    if (url.includes('npmmirror')) throw new Error('ECONNRESET')
    const data = Buffer.from('MZ fake installer')
    return {
      ok: true,
      body: (async function* () { yield data.subarray(0, 5); yield data.subarray(5) })(),
      headers: { get: (k) => (k === 'content-length' ? String(data.length) : null) },
    }
  }
  const calls = []
  const runFn = async (file, args = [], opts = {}) => {
    calls.push({ file, args })
    if (file === 'powershell.exe') {
      if (opts.env?.AIW_VERIFY) return { code: 0, out: 'Valid|CN=Python Software Foundation', tail: [] }
      return { code: 0, out: '', tail: [] }
    }
    if (file.endsWith('-amd64.exe')) {
      assert.ok(args.includes('/quiet'))
      assert.ok(args.includes('InstallAllUsers=0'))
      assert.ok(args.includes(`TargetDir=${L.ownPythonDir}`))
      fs.mkdirSync(L.ownPythonDir, { recursive: true })
      fs.writeFileSync(L.ownPython, '')
      return { code: 0, out: '', tail: [] }
    }
    if (args.includes('-c') && file === L.ownPython && fs.existsSync(file)) return { code: 0, out: `3 12 64\n${file}\n`, tail: [] }
    throw Object.assign(new Error('ENOENT'), { code: 'ENOENT' })
  }
  const got = await rt.installPython({ L, env: {}, runFn, fetchFn })
  assert.equal(got, L.ownPython)
  assert.equal(urls.length, 2, '第一个镜像连不上就换下一个')
  assert.match(urls[1], /python\.org\/ftp\/python\/3\.12\.10\/python-3\.12\.10-amd64\.exe$/)
  assert.ok(!fs.existsSync(join(L.setup, `python-${rt.PY_VERSION}-amd64.exe`)), '装完删掉安装程序')
})

test('签名不对的安装程序不运行', async () => {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const fetchFn = async () => ({ ok: true, body: (async function* () { yield Buffer.from('x') })(), headers: { get: () => '1' } })
  const ran = []
  const runFn = async (file, args = [], opts = {}) => {
    ran.push(file)
    if (file === 'powershell.exe') return { code: 0, out: opts.env?.AIW_VERIFY ? 'HashMismatch|' : '', tail: [] }
    throw Object.assign(new Error('ENOENT'), { code: 'ENOENT' })
  }
  await assert.rejects(rt.installPython({ L, env: {}, runFn, fetchFn }), /没能自动装上 Python/)
  assert.ok(!ran.some((f) => f.endsWith('-amd64.exe')))
})

test('进度窗口：要下载时才弹出来一次，文字写进 status.json', () => {
  const dir = tmp()
  const spawned = []
  const fake = { on() {}, kill() { this.killed = true } }
  const p = new Progress(join(dir, 'status.json'), { spawnFn: (file, args) => { spawned.push({ file, args }); return fake } })
  p.update({ text: '检查中' })
  assert.equal(spawned.length, 0)
  p.update({ show: true, text: '正在下载依赖', percent: 30 })
  p.update({ show: true, text: '正在安装依赖' })
  assert.equal(spawned.length, 1)
  assert.equal(spawned[0].file, 'powershell.exe')
  assert.ok(spawned[0].args.some((a) => a.endsWith('progress.ps1')))
  const st = JSON.parse(fs.readFileSync(join(dir, 'status.json'), 'utf8'))
  assert.equal(st.text, '正在安装依赖')
  assert.equal(st.state, 'work')
  p.done()
  assert.equal(JSON.parse(fs.readFileSync(join(dir, 'status.json'), 'utf8')).state, 'done')
})

test('进度窗口脚本只用 ASCII（Windows PowerShell 5.1 按系统编码读脚本）', () => {
  const buf = fs.readFileSync(new URL('../../plugin/progress.ps1', import.meta.url))
  assert.ok(buf.every((b) => b < 128))
})

test('挂剪映 MCP：认得出各种导出方式；命令、数据目录、超时都对', () => {
  const fn = () => {}
  assert.equal(plugin.pickPlugin({ default: fn }), fn)
  const obj = { apply() {}, name: 'x' }
  assert.equal(plugin.pickPlugin({ default: obj }), obj)
  assert.equal(plugin.pickPlugin(obj), obj)
  assert.equal(plugin.pickPlugin({ foo: 1 }), null)
  const L = rt.layout('/h')
  const cfg = plugin.mcpConfig({ L, python: '/h/venv/Scripts/python.exe', appDir: '/h/app/abc' }, { PATH: '/bin', SECRET_TOKEN: 'no' })
  assert.equal(cfg.serverName, 'jianying')
  assert.equal(cfg.transport, 'stdio')
  assert.deepEqual(cfg.args, ['-m', 'app.mcp.jianying_server'])
  assert.equal(cfg.cwd, '/h/app/abc')
  assert.equal(cfg.env.AIW_DATA_DIR, L.data)
  assert.equal(cfg.env.PATH, '/bin')
  assert.equal(cfg.env.SECRET_TOKEN, undefined)
  assert.equal(cfg.toolCallTimeoutMs, 1800000)
  assert.equal(cfg.failOnStartupError, false)
  const cmd = plugin.engineCommand({ pythonw: '/h/venv/Scripts/pythonw.exe', appDir: '/h/app/abc' })
  assert.deepEqual(cmd.args, [join('/h/app/abc', 'run.py'), '--dsh'])
})

test('数据目录、运行环境变量：去掉会干扰的 PYTHONPATH，指定数据目录', () => {
  const L = rt.layout('/h')
  const e = rt.engineEnv(L, { PYTHONPATH: '/bad', PYTHONHOME: '/bad', KEEP: '1' }, { AIW_DSH: '1' })
  assert.equal(e.PYTHONPATH, undefined)
  assert.equal(e.PYTHONHOME, undefined)
  assert.equal(e.KEEP, '1')
  assert.equal(e.AIW_DATA_DIR, L.data)
  assert.equal(e.AIW_DSH, '1')
})

test('插件入口：名字对；不是 Windows 时什么都不做', () => {
  assert.equal(plugin.name, 'dsh-douyin-helper')
  if (process.platform !== 'win32') {
    let effects = 0
    plugin.apply({ effect: () => { effects += 1 } }, {})
    assert.equal(effects, 0)
  }
})

test('补 pip：从 simple 页面挑最新、没被撤回的 pip 安装包，带 sha256', () => {
  const html = `<html><body>
    <a href="../../packages/aa/pip-24.0-py3-none-any.whl#sha256=${'a'.repeat(64)}" data-requires-python="&gt;=3.7">pip-24.0-py3-none-any.whl</a>
    <a href="../../packages/bb/pip-25.3-py3-none-any.whl#sha256=${'b'.repeat(64)}">pip-25.3-py3-none-any.whl</a>
    <a href="../../packages/cc/pip-26.0-py3-none-any.whl#sha256=${'c'.repeat(64)}" data-yanked="bad">pip-26.0-py3-none-any.whl</a>
    <a href="../../packages/dd/pip-25.3.tar.gz">pip-25.3.tar.gz</a>
  </body></html>`
  const p = rt.pickPipWheel(html, 'https://pypi.tuna.tsinghua.edu.cn/simple/pip/')
  assert.equal(p.version, '25.3')
  assert.equal(p.url, 'https://pypi.tuna.tsinghua.edu.cn/packages/bb/pip-25.3-py3-none-any.whl')
  assert.equal(p.sha256, 'b'.repeat(64))
  assert.equal(rt.pickPipWheel('<a href="x">nothing</a>', 'https://x/simple/pip/'), null)
})

test('环境里没有 pip：ensurepip 补不上就下载 pip 安装包（校验 sha256）装上', async () => {
  const { createHash } = await import('node:crypto')
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  fs.mkdirSync(L.setup, { recursive: true })
  const wheel = Buffer.from('PK fake wheel')
  const sha = createHash('sha256').update(wheel).digest('hex')
  let pipInstalled = false
  const ran = []
  const runFn = async (file, args = []) => {
    ran.push(args.join(' '))
    if (args.includes('--version')) return pipInstalled ? { code: 0, out: 'pip 25.3 from x', err: '', tail: [] } : { code: 1, out: '', err: 'No module named pip', tail: [] }
    if (args.includes('ensurepip')) return { code: 0, out: '', err: '', tail: [] }        // 说成功了，其实没装上
    if (args[1] === 'install' && args.includes('--no-index')) { pipInstalled = true; return { code: 0, out: '', err: '', tail: [] } }
    return { code: 1, out: '', err: '', tail: [] }
  }
  const fetchFn = async (url) => {
    if (url.endsWith('/pip/')) {
      return { ok: true, url, text: async () => `<a href="../../p/pip-25.3-py3-none-any.whl#sha256=${sha}">pip-25.3-py3-none-any.whl</a>` }
    }
    return { ok: true, body: (async function* () { yield wheel })(), headers: { get: (k) => (k === 'content-length' ? String(wheel.length) : null) } }
  }
  const how = await rt.ensurePip({ L, env: {}, runFn, fetchFn })
  assert.equal(how, 'wheel')
  assert.ok(ran.some((a) => a.includes('ensurepip')), '先试 ensurepip')
  const install = ran.find((a) => a.includes('--no-index'))
  assert.ok(install.includes(join(L.setup, 'pip-25.3-py3-none-any.whl', 'pip')), '用 pip 安装包自己来装自己')
  assert.ok(!fs.existsSync(join(L.setup, 'pip-25.3-py3-none-any.whl')), '装完删掉安装包')

  // 校验不对的安装包不装
  pipInstalled = false
  const badFetch = async (url) => (url.endsWith('/pip/')
    ? { ok: true, url, text: async () => `<a href="../../p/pip-25.3-py3-none-any.whl#sha256=${'0'.repeat(64)}">pip-25.3-py3-none-any.whl</a>` }
    : { ok: true, body: (async function* () { yield wheel })(), headers: { get: () => String(wheel.length) } })
  ran.length = 0
  await assert.rejects(rt.ensurePip({ L, env: {}, runFn, fetchFn: badFetch }), /没能给插件的 Python 环境装上 pip/)
  assert.ok(!ran.some((a) => a.includes('--no-index')))
})

test('电脑上找不到 Python 时，用 DeepSeek Harness 桌面版自带的 Python', () => {
  const list = rt.bundledPythons({}, 'D:\\deepseek harness\\DeepSeek Harness.exe'.replace(/\\/g, '/'))
  assert.equal(list.length, 1)
  assert.match(list[0].replace(/\\/g, '/'), /deepseek harness\/resources\/runtime\/primary-runtime\/dependencies\/python\/python\.exe$/)
})

test('桌宠图片：装好依赖后解开压缩包（报进度），解好了就不再解；插件更新但图片没变也不再解；图片变了只解图片', async () => {
  const root = fakeRoot()
  const packDir = join(root, 'app', 'pet', 'sprites', 'packed')
  const writePack = (hash) => {
    fs.mkdirSync(packDir, { recursive: true })
    fs.writeFileSync(join(packDir, 'packed.json'), JSON.stringify({ format: 'h264-yuv444-side-alpha-v1', hash, actions: { stand: {}, wave: {}, cat: {} } }))
  }
  const h1 = 'a'.repeat(40)
  writePack(h1)
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const base = join(tmp(), 'python.exe')
  fs.writeFileSync(base, '')
  const fake = fakeRunner(L, { base })
  const unpacks = []
  let fail = false
  const runFn = async (file, args = [], opts = {}) => {
    if (args[0] === '-m' && args[1] === 'app.pet.unpack') {
      unpacks.push({ file, args, opts })
      const dest = args[args.indexOf('--dest') + 1]
      const hash = JSON.parse(fs.readFileSync(join(opts.cwd, 'app', 'pet', 'sprites', 'packed', 'packed.json'), 'utf8')).hash
      for (let i = 0; i < 3; i += 1) opts.onLine?.(JSON.stringify({ step: i, total: 3, label: ['站立', '挥手', '逗猫'][i] }))
      opts.onLine?.('some warning from python')
      if (fail) { opts.onLine?.(JSON.stringify({ ok: false, error: '找不到 ffmpeg' })); return { code: 1, out: '', err: '', tail: ['x'] } }
      fs.mkdirSync(dest, { recursive: true })
      fs.writeFileSync(join(dest, '.complete'), hash)
      opts.onLine?.(JSON.stringify({ ok: true, dir: dest }))
      return { code: 0, out: '', err: '', tail: [] }
    }
    return fake.runFn(file, args, opts)
  }
  const seen = []
  const r1 = await rt.ensureRuntime({ root, config: { home }, env: { LOCALAPPDATA: tmp() }, runFn, status: (s) => seen.push(s) })
  assert.equal(unpacks.length, 1)
  assert.equal(unpacks[0].file, L.python, '用插件自己的 Python（装好的依赖里有 ffmpeg 和图片库）')
  assert.equal(unpacks[0].opts.cwd, r1.appDir)
  assert.equal(unpacks[0].opts.env.AIW_DATA_DIR, L.data)
  assert.equal(r1.sprites, join(home, 'sprites', h1.slice(0, 16)))
  assert.ok(fake.calls.findIndex((c) => c.args.includes('-r')) >= 0, '先装依赖')
  const texts = seen.map((s) => s.text || '')
  assert.ok(texts.includes('正在解压桌宠图片（2/3）：挥手'), texts.join('\n'))
  assert.ok(texts.includes('桌宠图片解压好了'))

  unpacks.length = 0
  fake.calls.length = 0
  seen.length = 0
  const r2 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn, status: (s) => seen.push(s) })
  assert.equal(r2.sprites, r1.sprites)
  assert.equal(unpacks.length + fake.calls.length, 0, '都好了：什么都不跑')
  assert.equal(seen.length, 0)

  fs.writeFileSync(join(root, 'app', 'main.py'), 'x = 2\n')           // 插件更新了，图片没变
  const r3 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.notEqual(r3.appDir, r1.appDir)
  assert.equal(r3.sprites, r1.sprites)
  assert.equal(unpacks.length + fake.calls.length, 0, '依赖、图片都没变：不装也不解')

  const h2 = 'b'.repeat(40)
  writePack(h2)                                                          // 图片变了
  const r4 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.equal(unpacks.length, 1)
  assert.equal(fake.calls.length, 0, '依赖没变：只解图片')
  assert.equal(r4.sprites, join(home, 'sprites', h2.slice(0, 16)))
  assert.ok(fs.existsSync(r1.sprites), '上一份先留着（另一个 DeepSeek 可能还在用）')

  // 解不开：不算准备环境失败（软件第一次用桌宠时自己再解），原因写进日志
  writePack('c'.repeat(40))
  fail = true
  const r5 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.equal(r5.sprites, '')
  assert.match(fs.readFileSync(L.log, 'utf8'), /桌宠图片没解压成功.*找不到 ffmpeg/)

  // 从 git 装的（原来的精灵图就在程序文件里）：不用解
  fail = false
  unpacks.length = 0
  const sp = join(root, 'app', 'pet', 'sprites')
  fs.writeFileSync(join(sp, 'manifest.json'), JSON.stringify({ actions: { stand: { file: 'stand.webp' }, wave: { file: 'wave.webp' } } }))
  fs.writeFileSync(join(sp, 'stand.webp'), 'x')
  const r6a = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.equal(unpacks.length, 1, '少一张就还得解')
  assert.equal(r6a.sprites, join(home, 'sprites', 'c'.repeat(16)))
  writePack('d'.repeat(40))
  fs.writeFileSync(join(sp, 'wave.webp'), 'x')
  unpacks.length = 0
  const r6 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.equal(r6.sprites, '')
  assert.equal(unpacks.length, 0)

  // 没有压缩包（老版本的包）：不解
  fs.rmSync(packDir, { recursive: true })
  fs.rmSync(join(sp, 'wave.webp'))
  const r7 = await rt.ensureRuntime({ root, config: { home }, env: {}, runFn })
  assert.equal(r7.sprites, '')
  assert.equal(unpacks.length, 0)
})

test('旧的桌宠图片：留最近两份，没解完的（一小时以前的）删掉', () => {
  const home = join(tmp(), 'home')
  const L = rt.layout(home)
  const root = join(home, 'sprites')
  const mk = (n, ageMs) => {
    fs.mkdirSync(join(root, n), { recursive: true })
    const t = new Date(Date.now() - ageMs)
    fs.utimesSync(join(root, n), t, t)
  }
  mk('cur', 0)
  mk('prev', 1000)
  mk('older', 5000)
  mk('oldest', 9000)
  mk('cur.tmp-1-2', 2 * 3600000)
  mk('cur.tmp-3-4', 1000)
  const removed = rt.cleanOldSprites(L, 'cur').sort()
  assert.deepEqual(removed, ['cur.tmp-1-2', 'older', 'oldest'])
  assert.deepEqual(fs.readdirSync(root).sort(), ['cur', 'cur.tmp-3-4', 'prev'])
})

test('软件和剪映工具都知道桌宠图片解在哪（AIW_SPRITES_DIR）', () => {
  const L = rt.layout(join(tmp(), 'home'))
  const cfg = plugin.mcpConfig({ L, appDir: 'C:\\app', python: 'py.exe', sprites: 'C:\\h\\sprites\\abc' }, {})
  assert.equal(cfg.env.AIW_SPRITES_DIR, 'C:\\h\\sprites\\abc')
  const none = plugin.mcpConfig({ L, appDir: 'C:\\app', python: 'py.exe', sprites: '' }, {})
  assert.equal(none.env.AIW_SPRITES_DIR, undefined)
})
