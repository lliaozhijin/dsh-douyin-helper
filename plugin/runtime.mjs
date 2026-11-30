// 运行环境：插件装好后第一次启动时，自己把 Python 和依赖准备好（不用任何 .bat）。
//
// 全部放在当前用户自己的文件夹里（默认 %LOCALAPPDATA%\aiWannaTikTok-dsh，插件配置 home 可以改）：
//   python\        电脑上没有合适的 Python 3.11 / 3.12 时，自动下载官方 Python 3.12 装到这里（只装给当前用户）
//   venv\          这个插件自己的 Python 环境（依赖装在这里，不碰电脑上别的 Python）
//   app\<版本>\    程序文件的副本：插件更新时换一份新的，DeepSeek 更新插件时不会和正在运行的程序抢文件
//   data\          数据（人设、记忆、登录状态……）：插件更新 / 重装都不会动它；设置页可以换到别的文件夹（plugin/datadir.mjs）
//   setup\         准备环境时的临时文件和记录
//
// 只在出错时写日志（data\logs\dsh-plugin.log）。
import { spawn, execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import fs from 'node:fs'
import fsp from 'node:fs/promises'
import { once } from 'node:events'
import { homedir } from 'node:os'
import { basename, dirname, isAbsolute, join, sep } from 'node:path'
import { defaultDataDir, missingReason, resolveDataDir } from './datadir.mjs'

export const PY_VERSION = '3.12.10'          // 3.12 最后一个带 Windows 安装程序的版本
export const PY_MINORS = [12, 11]            // 能用的 Python：3.12 或 3.11（64 位）
export const PIP_INDEXES = [
  'https://pypi.tuna.tsinghua.edu.cn/simple',
  'https://pypi.org/simple',
  'https://mirrors.aliyun.com/pypi/simple/',
]
export const DEPLOY = ['app', 'web', 'assets', 'run.py', 'requirements.txt']
const SKIP_DIRS = new Set(['__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache'])
const SKIP_FILE = /\.(pyc|pyo)$/i
const KEEP_APPS = 2
export const PROBE = "import sys,struct;print(sys.version_info[0],sys.version_info[1],struct.calcsize('P')*8);print(sys.executable)"

// ---------- 文件夹 ----------

export function homeDir(config = {}, env = process.env) {
  if (config && config.home) return String(config.home)
  const base = env.LOCALAPPDATA || join(env.USERPROFILE || homedir(), 'AppData', 'Local')
  return join(base, 'aiWannaTikTok-dsh')
}

export function layout(home, data = join(home, 'data')) {
  const venv = join(home, 'venv')
  const setup = join(home, 'setup')
  return {
    home,
    venv,
    python: join(venv, 'Scripts', 'python.exe'),
    pythonw: join(venv, 'Scripts', 'pythonw.exe'),
    ownPythonDir: join(home, 'python'),
    ownPython: join(home, 'python', 'python.exe'),
    apps: join(home, 'app'),
    data,
    setup,
    stamp: join(setup, 'runtime.json'),
    lock: join(setup, 'setup.lock'),
    status: join(setup, 'status.json'),
    log: join(data, 'logs', 'dsh-plugin.log'),
  }
}

// 运行环境文件夹 + 数据文件夹（数据文件夹可以在设置页改，见 plugin/datadir.mjs）
export function resolveLayout(config = {}, env = process.env) {
  const home = homeDir(config, env)
  const { dir, source } = resolveDataDir(home, config)
  return Object.assign(layout(home, dir), { dataSource: source, dataDefault: defaultDataDir(home) })
}

export function logError(L, msg) {
  try {
    fs.mkdirSync(dirname(L.log), { recursive: true })
    fs.appendFileSync(L.log, `${new Date().toISOString()} ${msg}\n`, 'utf8')
  } catch {
    // 日志都写不了：不影响 DeepSeek
  }
}

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')) } catch { return null }
}

function writeJson(file, obj) {
  fs.mkdirSync(dirname(file), { recursive: true })
  const tmp = `${file}.${process.pid}.tmp`
  fs.writeFileSync(tmp, JSON.stringify(obj, null, 1), 'utf8')
  try { fs.renameSync(tmp, file) } catch { fs.writeFileSync(file, JSON.stringify(obj, null, 1), 'utf8'); fs.rmSync(tmp, { force: true }) }
}

export function sleep(ms, signal) {
  return new Promise((done, fail) => {
    if (signal?.aborted) return fail(abortError())
    const t = setTimeout(() => { signal?.removeEventListener('abort', stop); done() }, ms)
    const stop = () => { clearTimeout(t); fail(abortError()) }
    signal?.addEventListener('abort', stop, { once: true })
  })
}

export function abortError() {
  const e = new Error('已取消')
  e.name = 'AbortError'
  return e
}

// ---------- 跑命令 ----------

export function killTree(pid) {
  if (!pid) return
  if (process.platform === 'win32') execFile('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true }, () => {})
  else { try { process.kill(pid, 'SIGKILL') } catch { /* 已经没了 */ } }
}

// 跑一个命令：返回 { code, out, err, tail }（tail = 最后 80 行输出，出错时写进日志）。找不到程序时抛错。
export function run(file, args = [], { cwd, env, signal, onLine, timeoutMs = 0 } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(abortError())
    let child
    try {
      child = spawn(file, args, { cwd, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
    } catch (e) {
      return reject(e)
    }
    let out = ''
    let err = ''
    const tail = []
    let rest = ''
    const feed = (txt) => {
      rest += txt
      const lines = rest.split(/\r?\n|\r/)
      rest = lines.pop()
      for (const line of lines) {
        if (!line.trim()) continue
        tail.push(line)
        if (tail.length > 80) tail.shift()
        try { onLine?.(line) } catch { /* 显示进度出错不影响安装 */ }
      }
    }
    child.stdout.on('data', (b) => { const t = b.toString('utf8'); if (out.length < 200000) out += t; feed(t) })
    child.stderr.on('data', (b) => { const t = b.toString('utf8'); if (err.length < 200000) err += t; feed(t) })
    let timer = null
    const stop = () => killTree(child.pid)
    if (timeoutMs) timer = setTimeout(stop, timeoutMs)
    signal?.addEventListener('abort', stop, { once: true })
    child.on('error', (e) => { clearTimeout(timer); signal?.removeEventListener('abort', stop); reject(e) })
    child.on('close', (code) => {
      clearTimeout(timer)
      signal?.removeEventListener('abort', stop)
      if (rest.trim()) tail.push(rest)
      if (signal?.aborted) return reject(abortError())
      resolve({ code: code ?? -1, out, err, tail })
    })
  })
}

function powershell(script, { runFn = run, env = process.env, signal, extraEnv = {} } = {}) {
  // 只用单引号：双引号经过命令行转义容易出问题
  const head = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='SilentlyContinue';"
  return runFn('powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', head + script],
    { env: { ...env, ...extraEnv }, signal, timeoutMs: 60000 })
}

// ---------- 找 Python ----------

export function parseProbe(out) {
  const lines = String(out || '').trim().split(/\r?\n/)
  const m = /^(\d+) (\d+) (\d+)$/.exec((lines[0] || '').trim())
  if (!m) return null
  return { major: Number(m[1]), minor: Number(m[2]), bits: Number(m[3]), exe: (lines[1] || '').trim() }
}

export function goodPython(p) {
  if (!p || p.major !== 3 || !PY_MINORS.includes(p.minor) || p.bits !== 64 || !p.exe) return false
  // 微软商店版的 Python 会把写到 AppData 的文件悄悄挪到别处，建出来的环境用不了
  return !/[\\/]WindowsApps[\\/]|PythonSoftwareFoundation\.Python/i.test(p.exe)
}

function probeEnv(env) {
  const e = { ...env, PYTHONIOENCODING: 'utf-8', PYTHONNOUSERSITE: '1' }
  delete e.PYTHONHOME
  delete e.PYTHONPATH
  return e
}

export async function probePython(file, pre = [], { runFn = run, env = process.env, signal } = {}) {
  if (isAbsolute(file) && !fs.existsSync(file)) return null
  try {
    const r = await runFn(file, [...pre, '-c', PROBE], { env: probeEnv(env), signal, timeoutMs: 30000 })
    return r.code === 0 ? parseProbe(r.out) : null
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    return null
  }
}

// 注册表里登记过的 Python 3.12 / 3.11（PEP 514：官方安装程序会登记）
export async function registryPythons({ runFn = run, env = process.env, signal } = {}) {
  const script = "foreach($r in 'HKCU:','HKLM:'){foreach($v in '3.12','3.11'){"
    + "$p=Get-ItemProperty -LiteralPath ($r+'\\Software\\Python\\PythonCore\\'+$v+'\\InstallPath');"
    + "if($p){if($p.ExecutablePath){$p.ExecutablePath}elseif($p.'(default)'){Join-Path $p.'(default)' 'python.exe'}}}}"
  try {
    const r = await powershell(script, { runFn, env, signal })
    return String(r.out || '').split(/\r?\n/).map((s) => s.trim()).filter((s) => /python\.exe$/i.test(s))
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    return []
  }
}

export function pythonCandidates(L, config = {}, env = process.env) {
  const list = []
  if (config.python) list.push([String(config.python), []])
  list.push([L.ownPython, []])
  for (const m of PY_MINORS) list.push(['py', [`-3.${m}`]])
  const lad = env.LOCALAPPDATA || ''
  if (lad) for (const m of PY_MINORS) list.push([join(lad, 'Programs', 'Python', `Python3${m}`, 'python.exe'), []])
  return list
}

// DeepSeek Harness 桌面版自带的 Python（完整的 3.12，带 venv 和 ensurepip）：电脑上没有别的 Python 时用它，不用再下载
export function bundledPythons(env = process.env, execPath = process.execPath) {
  const out = []
  for (const exe of [env.DSH_DESKTOP_NODE_EXECUTABLE, execPath]) {
    if (!exe) continue
    out.push(join(dirname(String(exe)), 'resources', 'runtime', 'primary-runtime', 'dependencies', 'python', 'python.exe'))
  }
  return [...new Set(out)]
}

export async function findPython({ L, config = {}, env = process.env, runFn = run, signal, execPath = process.execPath } = {}) {
  const list = pythonCandidates(L, config, env)
  for (const p of await registryPythons({ runFn, env, signal })) list.push([p, []])
  for (const p of bundledPythons(env, execPath)) list.push([p, []])
  list.push(['python', []])
  const seen = new Set()
  for (const [file, pre] of list) {
    const key = `${file}|${pre.join(' ')}`.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    const p = await probePython(file, pre, { runFn, env, signal })
    if (goodPython(p) && fs.existsSync(p.exe)) return p.exe
  }
  return ''
}

// ---------- 下载、装 Python ----------

export function pythonUrls(ver = PY_VERSION) {
  const f = `python-${ver}-amd64.exe`
  return [
    `https://registry.npmmirror.com/-/binary/python/${ver}/${f}`,
    `https://www.python.org/ftp/python/${ver}/${f}`,
    `https://mirrors.huaweicloud.com/python/${ver}/${f}`,
  ]
}

export async function download(url, dest, { signal, onProgress, stallMs = 30000, fetchFn = globalThis.fetch } = {}) {
  const ctl = new AbortController()
  const onAbort = () => ctl.abort()
  signal?.addEventListener('abort', onAbort, { once: true })
  let timer = null
  const arm = () => { clearTimeout(timer); timer = setTimeout(() => ctl.abort(), stallMs) }
  const tmp = `${dest}.part`
  arm()
  try {
    const res = await fetchFn(url, { signal: ctl.signal, redirect: 'follow' })
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`)
    const total = Number(res.headers.get('content-length')) || 0
    fs.mkdirSync(dirname(dest), { recursive: true })
    const out = fs.createWriteStream(tmp)
    let got = 0
    try {
      for await (const chunk of res.body) {
        arm()
        got += chunk.length
        if (!out.write(chunk)) await once(out, 'drain')
        onProgress?.(got, total)
      }
    } finally {
      await new Promise((done) => out.end(done))
    }
    if (total && got !== total) throw new Error('没下载完整')
    fs.renameSync(tmp, dest)
  } catch (e) {
    fs.rmSync(tmp, { force: true })
    if (signal?.aborted) throw abortError()
    if (ctl.signal.aborted) throw new Error('下载卡住了（30 秒没有数据）')
    throw e
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
}

export function signatureOk(out) {
  const [status = '', subject = ''] = String(out || '').trim().split('|')
  return status.trim() === 'Valid' && /Python Software Foundation/i.test(subject)
}

// 安装程序必须带着 Python 软件基金会的有效数字签名（不管从哪个镜像下的都要验）
export async function verifySignature(file, { runFn = run, env = process.env, signal } = {}) {
  const script = "$s=Get-AuthenticodeSignature -LiteralPath $env:AIW_VERIFY;[Console]::Out.Write($s.Status.ToString()+'|'+$s.SignerCertificate.Subject)"
  try {
    const r = await powershell(script, { runFn, env, signal, extraEnv: { AIW_VERIFY: file } })
    return signatureOk(r.out)
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    return false
  }
}

function mb(n) { return (n / 1048576).toFixed(n >= 10485760 ? 0 : 1) }

export async function installPython({ L, config = {}, env = process.env, runFn = run, fetchFn, signal, status = () => {} } = {}) {
  fs.mkdirSync(L.setup, { recursive: true })
  const file = join(L.setup, `python-${PY_VERSION}-amd64.exe`)
  const problems = []
  for (const url of pythonUrls()) {
    const host = new URL(url).host
    try {
      status({ text: `电脑上没有合适的 Python，正在下载 Python ${PY_VERSION}（${host}）…`, percent: 0 })
      await download(url, file, {
        signal,
        fetchFn,
        onProgress: (got, total) => status({
          text: `正在下载 Python ${PY_VERSION}：${mb(got)}${total ? ` / ${mb(total)}` : ''} MB`,
          percent: total ? Math.floor((got * 100) / total) : null,
        }),
      })
      if (await verifySignature(file, { runFn, env, signal })) break
      problems.push(`${host}：安装程序的数字签名不对，已删掉`)
    } catch (e) {
      if (e?.name === 'AbortError') throw e
      problems.push(`${host}：${e.message}`)
    }
    fs.rmSync(file, { force: true })
  }
  if (fs.existsSync(file)) {
    status({ text: `正在安装 Python ${PY_VERSION}（只装给当前用户，不影响电脑上别的 Python）…`, percent: null })
    const r = await runFn(file, ['/quiet', 'InstallAllUsers=0', `TargetDir=${L.ownPythonDir}`, 'Include_launcher=0',
      'InstallLauncherAllUsers=0', 'Include_test=0', 'Include_doc=0', 'Include_tcltk=0', 'PrependPath=0',
      'Shortcuts=0', 'AssociateFiles=0', 'Include_pip=1'], { env, signal, timeoutMs: 15 * 60000 })
    fs.rmSync(file, { force: true })
    if (goodPython(await probePython(L.ownPython, [], { runFn, env, signal }))) return L.ownPython
    problems.push(`Python 安装程序结束了（代码 ${r.code}），但没在 ${L.ownPythonDir} 找到 python.exe`)
    const again = await findPython({ L, config, env, runFn, signal })   // 1638 = 这个版本以前装过（装在别处）
    if (again) return again
  }
  status({ text: '换用 winget 安装 Python 3.12…', percent: null })
  try {
    await runFn('winget', ['install', '-e', '--id', 'Python.Python.3.12', '--scope', 'user', '--silent',
      '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity'], { env, signal, timeoutMs: 20 * 60000 })
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    problems.push(`winget：${e.message}`)
  }
  const p = await findPython({ L, config, env, runFn, signal })
  if (p) return p
  const err = new Error('没能自动装上 Python 3.12。可以自己到 https://www.python.org/downloads/ 装一个 Python 3.12（64 位），再重启 DeepSeek Harness')
  err.tail = problems
  throw err
}

// ---------- 建环境、装依赖 ----------

export async function ensureVenv({ L, base, env = process.env, runFn = run, signal, status = () => {} } = {}) {
  if (fs.existsSync(L.python)) {
    if (goodPython(await probePython(L.python, [], { runFn, env, signal }))) return false
    fs.rmSync(L.venv, { recursive: true, force: true })      // 旧环境坏了 / 版本不对：重建
  }
  status({ text: '正在建这个插件自己的 Python 环境…', percent: null })
  const r = await runFn(base, ['-m', 'venv', L.venv], { env: probeEnv(env), signal, timeoutMs: 10 * 60000 })
  if (r.code !== 0 || !fs.existsSync(L.python)) {
    const err = new Error(`建 Python 环境失败（${base} -m venv，代码 ${r.code}）`)
    err.tail = r.tail
    throw err
  }
  return true
}

// ---------- pip ----------

export async function hasPip(L, { runFn = run, env = process.env, signal } = {}) {
  try {
    const r = await runFn(L.python, ['-m', 'pip', '--version'], { env: probeEnv(env), signal, timeoutMs: 120000 })
    return r.code === 0 && /\bpip \d/.test(`${r.out}${r.err}`)
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    return false
  }
}

function versionKey(v) {
  return String(v).split('.').map((x) => Number.parseInt(x, 10) || 0)
}

function newer(a, b) {
  const x = versionKey(a)
  const y = versionKey(b)
  for (let i = 0; i < Math.max(x.length, y.length); i += 1) {
    if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0)
  }
  return false
}

// 从 PyPI（或镜像）的 simple 页面里挑最新的 pip 安装包（.whl），带上页面给的 sha256
export function pickPipWheel(html, pageUrl) {
  let best = null
  const re = /<a\b([^>]*)>\s*(pip-(\d+(?:\.\d+)*)-py3-none-any\.whl)\s*<\/a>/gi
  let m
  while ((m = re.exec(String(html || '')))) {
    const attrs = m[1]
    if (/data-yanked/i.test(attrs)) continue
    const href = /href\s*=\s*"([^"]+)"/i.exec(attrs) || /href\s*=\s*'([^']+)'/i.exec(attrs)
    if (!href) continue
    const raw = href[1].replace(/&amp;/g, '&')
    const url = new URL(raw, pageUrl)
    const sha = /sha256=([0-9a-f]{64})/i.exec(url.hash)
    url.hash = ''
    const item = { name: m[2], version: m[3], url: url.toString(), sha256: sha ? sha[1].toLowerCase() : '' }
    if (!best || newer(item.version, best.version)) best = item
  }
  return best
}

function sha256File(file) {
  return createHash('sha256').update(fs.readFileSync(file)).digest('hex')
}

// 环境里没有 pip（有的 Python 建出来的环境会这样）：先用 Python 自带的 ensurepip 补；不行就从下载源拿 pip 的安装包装上
export async function ensurePip({ L, config = {}, env = process.env, runFn = run, fetchFn = globalThis.fetch, signal, status = () => {} } = {}) {
  if (await hasPip(L, { runFn, env, signal })) return 'ok'
  status({ text: '这个 Python 环境里没有 pip，正在补上…', percent: null })
  try {
    await runFn(L.python, ['-m', 'ensurepip', '--upgrade', '--default-pip'], { env: probeEnv(env), signal, timeoutMs: 10 * 60000 })
  } catch (e) {
    if (e?.name === 'AbortError') throw e
  }
  if (await hasPip(L, { runFn, env, signal })) return 'ensurepip'
  const problems = ['ensurepip 没装上 pip']
  const indexes = config.pipIndex ? [String(config.pipIndex)] : PIP_INDEXES
  for (const index of indexes) {
    const page = `${index.replace(/\/+$/, '')}/pip/`
    let file = ''
    try {
      const res = await fetchFn(page, { signal, redirect: 'follow' })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const pick = pickPipWheel(await res.text(), res.url || page)
      if (!pick) throw new Error('页面里没找到 pip 的安装包')
      status({ text: `正在下载 pip ${pick.version}（${new URL(pick.url).host}）…`, percent: null })
      file = join(L.setup, pick.name)
      await download(pick.url, file, { signal, fetchFn })
      if (pick.sha256 && sha256File(file) !== pick.sha256) throw new Error('下载的 pip 安装包校验不对')
      const r = await runFn(L.python, [join(file, 'pip'), 'install', '--no-index', '--no-warn-script-location', file],
        { env: probeEnv(env), signal, timeoutMs: 10 * 60000 })
      if (r.code !== 0) problems.push(...(r.tail || []).slice(-10))
    } catch (e) {
      if (e?.name === 'AbortError') throw e
      problems.push(`${new URL(page).host}：${e.message}`)
    } finally {
      if (file) fs.rmSync(file, { force: true })
    }
    if (await hasPip(L, { runFn, env, signal })) return 'wheel'
  }
  const err = new Error('没能给插件的 Python 环境装上 pip。检查网络后重启 DeepSeek Harness 会再试')
  err.tail = problems
  throw err
}

export function proxyFromSetting(v) {
  let p = String(v || '').trim()
  if (!p) return ''
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(p) && !/^https?:\/\//i.test(p)) return p   // socks5:// 之类：原样用
  if (p.includes('=')) {
    const parts = {}
    for (const kv of p.split(';')) {
      const i = kv.indexOf('=')
      if (i > 0) parts[kv.slice(0, i).trim().toLowerCase()] = kv.slice(i + 1).trim()
    }
    p = parts.https || parts.http || ''
  }
  p = p.replace(/^\s*https?:\/\//i, '').trim().replace(/\/+$/, '')
  return p ? `http://${p}` : ''     // pip 不认 https:// 开头的代理地址
}

export async function detectProxy({ env = process.env, runFn = run, signal } = {}) {
  const fromEnv = env.HTTPS_PROXY || env.https_proxy || env.HTTP_PROXY || env.http_proxy
  if (fromEnv) return proxyFromSetting(fromEnv)
  if (process.platform !== 'win32' && runFn === run) return ''
  try {
    const r = await powershell("$s=Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings';if($s -and $s.ProxyEnable -eq 1 -and $s.ProxyServer){[Console]::Out.Write($s.ProxyServer)}",
      { runFn, env, signal })
    return proxyFromSetting(r.out)
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    return ''
  }
}

// 先用代理（有的话）挨个镜像试；都不行再不用代理试一遍（代理软件没开时）
export function pipAttempts(indexes, proxy) {
  const list = indexes.map((index) => ({ index, proxy }))
  if (proxy) for (const index of indexes.slice(0, 2)) list.push({ index, proxy: '' })
  return list
}

export function pipStatus(line) {
  const s = String(line || '').trim()
  let m
  if ((m = /^Collecting\s+([A-Za-z0-9_.-]+)/.exec(s))) return { kind: 'collect', name: m[1] }
  if ((m = /^Downloading\s+(?:\S*\/)?([A-Za-z0-9_.]+?)-\d\S*\s+\(([^)]+)\)/.exec(s))) return { kind: 'download', name: m[1], size: m[2] }
  if (/^Installing collected packages/.test(s)) return { kind: 'install' }
  if (/^Successfully installed/.test(s)) return { kind: 'done' }
  return null
}

export function reqHash(text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#'))
  return createHash('sha1').update(lines.join('\n')).digest('hex')
}

export async function pipInstall({ L, appDir, config = {}, env = process.env, runFn = run, signal, status = () => {}, fresh = false } = {}) {
  const req = join(appDir, 'requirements.txt')
  const indexes = config.pipIndex ? [String(config.pipIndex)] : PIP_INDEXES
  const proxy = await detectProxy({ env, runFn, signal })
  const problems = []
  let count = 0
  const onLine = (line) => {
    const s = pipStatus(line)
    if (!s) return
    if (s.kind === 'collect') { count += 1; status({ text: `正在下载依赖（第 ${count} 个）：${s.name}`, percent: null }) }
    else if (s.kind === 'download') status({ text: `正在下载依赖（第 ${count} 个）：${s.name}  ${s.size}`, percent: null })
    else if (s.kind === 'install') status({ text: '正在安装依赖（快好了）…', percent: null })
  }
  for (const [i, at] of pipAttempts(indexes, proxy).entries()) {
    const penv = probeEnv(env)
    Object.assign(penv, { PIP_DISABLE_PIP_VERSION_CHECK: '1', PIP_NO_INPUT: '1', PYTHONUTF8: '1' })
    for (const k of ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']) delete penv[k]
    if (at.proxy) { penv.HTTP_PROXY = at.proxy; penv.HTTPS_PROXY = at.proxy }
    const common = ['-i', at.index, '--timeout', '60', '--retries', '2', '--progress-bar', 'off', '--prefer-binary', '--no-warn-script-location']
    if (fresh && i === 0) {
      status({ text: '正在更新 pip…', percent: null })
      await runFn(L.python, ['-m', 'pip', 'install', '--upgrade', 'pip', ...common], { env: penv, signal, timeoutMs: 10 * 60000 }).catch((e) => { if (e?.name === 'AbortError') throw e })
    }
    count = 0
    status({ text: `正在下载依赖（${new URL(at.index).host}${at.proxy ? '，走代理' : ''}）…`, percent: null })
    const r = await runFn(L.python, ['-m', 'pip', 'install', '-r', req, ...common], { env: penv, signal, onLine, timeoutMs: 60 * 60000 })
    if (r.code === 0) return
    problems.push(`--- ${at.index}${at.proxy ? ` 代理 ${at.proxy}` : ''}：代码 ${r.code}`, ...r.tail.slice(-25))
  }
  const err = new Error('依赖没装上（几个下载源都试过了）。多半是网络不通：检查网络 / 代理后重启 DeepSeek Harness 会接着装')
  err.tail = problems
  throw err
}

// ---------- 程序文件 ----------

export function listFiles(root, entries = DEPLOY) {
  const out = []
  const walk = (rel) => {
    const abs = join(root, rel)
    let st
    try { st = fs.statSync(abs) } catch { return }
    if (st.isDirectory()) {
      for (const name of fs.readdirSync(abs).sort()) {
        if (SKIP_DIRS.has(name) || SKIP_FILE.test(name)) continue
        walk(join(rel, name))
      }
    } else if (st.isFile()) {
      out.push({ rel, size: st.size, mtime: Math.floor(st.mtimeMs) })
    }
  }
  for (const e of entries) walk(e)
  return out
}

export function appStamp(files, extra = '') {
  const h = createHash('sha1').update(String(extra))
  for (const f of files) h.update(`${f.rel.split(sep).join('/')}\0${f.size}\0${f.mtime}\n`)
  return h.digest('hex').slice(0, 12)
}

function packageVersion(root) {
  return readJson(join(root, 'package.json'))?.version || ''
}

// 把程序文件复制一份到 app\<版本>：已经有同样的一份就直接用（异步复制，不卡 DeepSeek）
export async function deployApp(root, appsDir) {
  const files = listFiles(root)
  if (!files.some((f) => f.rel === 'run.py')) throw new Error(`插件文件不全：${root} 里没有 run.py`)
  const id = appStamp(files, packageVersion(root))
  const dest = join(appsDir, id)
  if (fs.existsSync(join(dest, '.complete'))) return dest
  const tmp = `${dest}.tmp-${process.pid}-${Date.now().toString(36)}`
  for (const f of files) {
    const to = join(tmp, f.rel)
    await fsp.mkdir(dirname(to), { recursive: true })
    await fsp.copyFile(join(root, f.rel), to)
  }
  await fsp.writeFile(join(tmp, '.complete'), id)
  if (fs.existsSync(join(dest, '.complete'))) {           // 同时有另一份先复制好了
    await fsp.rm(tmp, { recursive: true, force: true })
    return dest
  }
  await fsp.rm(dest, { recursive: true, force: true })
  // 杀毒软件刚扫完新文件时可能还占着，改名失败就等一下再试
  for (let i = 0; ; i += 1) {
    try { await fsp.rename(tmp, dest); break } catch (e) {
      if (i >= 9 || !['EPERM', 'EBUSY', 'EACCES'].includes(e.code)) throw e
      await sleep(300)
    }
  }
  return dest
}

// 旧版本的程序文件：留最近 2 份（另一个 DeepSeek 可能还在用上一份），其余删掉；删不掉（正在用）就下次再说
export function cleanOldApps(appsDir, current, keep = KEEP_APPS) {
  let names
  try { names = fs.readdirSync(appsDir) } catch { return [] }
  const hourAgo = Date.now() - 3600000
  const stat = (n) => { try { return fs.statSync(join(appsDir, n)).mtimeMs } catch { return null } }
  const doomed = []
  const versions = []
  for (const n of names) {
    if (n === current) continue
    const t = stat(n)
    if (t === null) continue
    if (n.includes('.tmp-')) { if (t < hourAgo) doomed.push(n) }   // 复制到一半的：一小时以前的才算没用了
    else versions.push({ n, t })
  }
  versions.sort((a, b) => b.t - a.t)
  doomed.push(...versions.slice(Math.max(0, keep - 1)).map((v) => v.n))
  const removed = []
  for (const n of doomed) {
    try { fs.rmSync(join(appsDir, n), { recursive: true, force: true }); removed.push(n) } catch { /* 正在用 */ }
  }
  return removed
}

// ---------- 两个 DeepSeek 同时启动：只让一个准备环境 ----------

export function pidAlive(pid) {
  try { process.kill(pid, 0); return true } catch (e) { return e.code === 'EPERM' }
}

export async function takeLock(file, { signal, status = () => {}, waitMs = 2000 } = {}) {
  fs.mkdirSync(dirname(file), { recursive: true })
  for (;;) {
    try {
      fs.writeFileSync(file, String(process.pid), { flag: 'wx' })
      return () => {
        try { if (fs.readFileSync(file, 'utf8').trim() === String(process.pid)) fs.rmSync(file, { force: true }) } catch { /* 没了 */ }
      }
    } catch (e) {
      if (e.code !== 'EEXIST') throw e
    }
    let pid = 0
    try { pid = Number(fs.readFileSync(file, 'utf8').trim()) || 0 } catch { /* 刚被删 */ }
    if (!pid || pid === process.pid || !pidAlive(pid)) { fs.rmSync(file, { force: true }); continue }
    status({ show: true, text: '另一个 DeepSeek Harness 正在准备运行环境，等它弄完…', percent: null })
    await sleep(waitMs, signal)
  }
}

// ---------- 合起来 ----------

export function engineEnv(L, env = process.env, extra = {}) {
  const e = { ...env }
  for (const k of ['PYTHONHOME', 'PYTHONPATH', 'PYTHONSTARTUP', 'VIRTUAL_ENV', 'PYTHONEXECUTABLE', '__PYVENV_LAUNCHER__']) delete e[k]
  return { ...e, PYTHONNOUSERSITE: '1', AIW_DATA_DIR: L.data, AIW_HOME: L.home, ...extra }
}

// ---------- 桌宠图片：发布的是压缩包（app/pet/sprites/packed，小视频），装好后解开成精灵图 ----------
// 解到 <home>\sprites\<压缩包编号>：插件更新了但图片没变就不用再解；软件启动时用环境变量 AIW_SPRITES_DIR 告诉它在哪。

export function spritePack(appDir) {
  const info = readJson(join(appDir, 'app', 'pet', 'sprites', 'packed', 'packed.json'))
  return info && typeof info.hash === 'string' && /^[0-9a-f]{16,}$/.test(info.hash) && info.actions ? info : null
}

// 程序文件里已经有完整的精灵图（不是从 npm 装的）
export function sheetsPresent(appDir) {
  const dir = join(appDir, 'app', 'pet', 'sprites')
  const m = readJson(join(dir, 'manifest.json'))
  const files = m && m.actions ? Object.values(m.actions).map((a) => a && a.file).filter(Boolean) : []
  return files.length > 0 && files.every((f) => fs.existsSync(join(dir, f)))
}

export function spriteDir(L, hash) {
  return join(L.home, 'sprites', hash.slice(0, 16))
}

export function spritesReady(dir, hash) {
  try { return fs.readFileSync(join(dir, '.complete'), 'utf8').trim() === hash } catch { return false }
}

// 解开（已经解好就什么都不做）。返回解好的文件夹；没有压缩包（老版本）返回 ''。
// 解不开不算准备环境失败：返回 ''，软件第一次用桌宠时会自己再解一次（见 app/pet/unpack.py），失败原因写进日志。
export async function unpackSprites({ L, appDir, python, env = process.env, runFn = run, signal, status = () => {} } = {}) {
  const pack = spritePack(appDir)
  if (!pack || sheetsPresent(appDir)) return ''          // 从 git / 开发目录装的：原来的精灵图就在，不用解
  const dir = spriteDir(L, pack.hash)
  if (spritesReady(dir, pack.hash)) return dir
  const total = Object.keys(pack.actions).length
  status({ show: true, text: `正在解压桌宠图片（0/${total}）…`, percent: 0 })
  let error = ''
  const onLine = (line) => {
    let m
    try { m = JSON.parse(line) } catch { return }
    if (typeof m.step === 'number' && m.step < (m.total || total)) {
      status({ text: `正在解压桌宠图片（${m.step + 1}/${m.total || total}）：${m.label || ''}`, percent: Math.round((m.step / (m.total || total)) * 100) })
    } else if (m.ok === false) {
      error = String(m.error || '')
    }
  }
  let r
  try {
    r = await runFn(python, ['-m', 'app.pet.unpack', '--dest', dir], { cwd: appDir, env: engineEnv(L, env, { PYTHONIOENCODING: 'utf-8' }), signal, onLine, timeoutMs: 10 * 60000 })
  } catch (e) {
    if (e?.name === 'AbortError') throw e
    error = e.message
  }
  if (r && r.code === 0 && spritesReady(dir, pack.hash)) {
    status({ text: '桌宠图片解压好了', percent: 100 })
    cleanOldSprites(L, basename(dir))
    return dir
  }
  const tail = r ? (r.tail || []).slice(-5).join(' | ') : ''
  logError(L, `桌宠图片没解压成功（第一次用桌宠时会再试一次）：${error || tail || `退出码 ${r?.code}`}`)
  return ''
}

// 以前的版本解开的图片：留最近 2 份（另一个 DeepSeek 可能还在用上一份），其余删掉
export function cleanOldSprites(L, current, keep = KEEP_APPS) {
  const root = join(L.home, 'sprites')
  let names
  try { names = fs.readdirSync(root) } catch { return [] }
  const hourAgo = Date.now() - 3600000
  const old = []
  for (const n of names) {
    if (n === current) continue
    let t
    try { t = fs.statSync(join(root, n)).mtimeMs } catch { continue }
    if (n.includes('.tmp-')) { if (t < hourAgo) old.push({ n, t: -1 }) } else old.push({ n, t })
  }
  old.sort((a, b) => b.t - a.t)
  const doomed = old.filter((o) => o.t === -1).concat(old.filter((o) => o.t !== -1).slice(Math.max(0, keep - 1)))
  const removed = []
  for (const { n } of doomed) {
    try { fs.rmSync(join(root, n), { recursive: true, force: true }); removed.push(n) } catch { /* 正在用 */ }
  }
  return removed
}

// 准备好运行环境，返回 { L, appDir, python, pythonw, sprites }。环境已经好了就只做文件检查（不起任何进程）。
export async function ensureRuntime({ root, config = {}, env = process.env, signal, status = () => {}, runFn = run, fetchFn } = {}) {
  const L = resolveLayout(config, env)
  const miss = missingReason(L.data, L.dataSource)
  if (miss) {
    throw Object.assign(new Error(`找不到她的数据文件夹 ${L.data}：${miss}。插上硬盘后点“重试”，或者在“运行环境 → 数据存放位置”里换一个`), { code: 'DATA_MISSING' })
  }
  for (const d of [L.home, L.apps, L.data, L.setup]) fs.mkdirSync(d, { recursive: true })
  const release = await takeLock(L.lock, { signal, status })
  try {
    const appDir = await deployApp(root, L.apps)
    const want = reqHash(fs.readFileSync(join(appDir, 'requirements.txt'), 'utf8'))
    const st = readJson(L.stamp)
    if (!(st && st.ok && st.req === want && fs.existsSync(L.python))) {
      const first = !st
      status({
        show: true,
        text: first ? '第一次用：正在准备运行环境（大约 5～15 分钟，只有这一次）…' : '插件更新了：正在补装新的依赖…',
        percent: null,
      })
      let fresh = false
      if (!fs.existsSync(L.python) || !goodPython(await probePython(L.python, [], { runFn, env, signal }))) {
        status({ text: '正在找电脑上的 Python 3.12 / 3.11…', percent: null })
        const base = (await findPython({ L, config, env, runFn, signal })) || (await installPython({ L, config, env, runFn, fetchFn, signal, status }))
        fresh = await ensureVenv({ L, base, env, runFn, signal, status })
      }
      await ensurePip({ L, config, env, runFn, fetchFn, signal, status })
      await pipInstall({ L, appDir, config, env, runFn, signal, status, fresh })
      writeJson(L.stamp, { ok: true, req: want, python: L.python, at: new Date().toISOString() })
    }
    cleanOldApps(L.apps, basename(appDir))
    // 装好依赖以后（要用里面的 ffmpeg 和图片库）：解开桌宠图片。插件更新了、依赖没变时也要看一下
    const sprites = await unpackSprites({ L, appDir, python: L.python, env, runFn, signal, status })
    return { L, appDir, python: L.python, pythonw: fs.existsSync(L.pythonw) ? L.pythonw : L.python, sprites }
  } finally {
    release()
  }
}
