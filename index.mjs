// AI也要刷抖音（dsh-douyin-helper）—— DeepSeek Harness 插件。
//
// 在 DeepSeek Harness 里“添加第三方插件”，填这个 git 仓库的地址就能装（不用运行任何 .bat）：
//   1. DeepSeek 启动时加载本插件；第一次会自己准备运行环境（找 / 装 Python 3.12，建环境，装依赖），弹个小窗口显示进度；
//   2. 准备好就把“AI也要刷抖音”打开（控制面板 + 桌宠）。控制面板上的“开始刷抖音”：先回完私信和评论，再刷视频；
//   3. DeepSeek 的“设置”里多一页“AI也要刷抖音”：仪表盘、功能开关、桌宠、运行环境（浏览器那半边在 lib/client.js，
//      数据经 DeepSeek 自己的远程调用通道向这里要，见 plugin/panel.mjs；这里再经本机接口问软件，见 app/control.py）；
//   4. 剪映“一句话出成片”同时挂成 DeepSeek 的 MCP 工具：mcp__jianying__jianying_make_video / jianying_status / jianying_cancel；
//   5. DeepSeek 关掉、插件被卸载 / 热更新：先通知软件正常退出（关好浏览器、存好登录状态），25 秒还没退再强制结束；
//   6. 模型默认直接用 DeepSeek Harness 自己的 DeepSeek API Key（凭据 DEEPSEEK_API_KEY，见 resolveDshKey），不用再填一遍；
//      桌宠被单击时报的余额也是这把 Key 的余额。单独运行的桌面版还是在“模型与 API Key”里自己填。
//
// 运行环境和数据都在 %LOCALAPPDATA%\aiWannaTikTok-dsh（插件配置 home 可以改），插件更新 / 重装不会丢数据。
// 数据（记忆、登录状态、草稿）可以在“设置 → AI也要刷抖音 → 运行环境 → 数据存放位置”里搬到别的文件夹（plugin/datadir.mjs）。
// 只在出错时记日志：<数据文件夹>\logs\dsh-plugin.log。
//
// 可选配置（写在 profile 的 cordis.patch.yml 里，按 id: dsh-douyin-helper 覆盖）：
//   home        运行环境和数据放哪
//   dataDir     数据单独放哪（写了这个，设置页就不能再改数据位置）
//   checkUpdates  false：不自动去 npm 查新版本（设置页上手动“检查更新”还能用）
//   python      指定用哪个 Python 3.11 / 3.12（python.exe 的完整路径）
//   pipIndex    指定装依赖用的下载源（默认依次试清华、PyPI 官方、阿里云）
//   jianyingMcp 设成 false 就不在 DeepSeek 里挂剪映工具（软件自己剪视频不受影响）
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import fs from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ensureRuntime, engineEnv, killTree, logError, resolveLayout } from './plugin/runtime.mjs'
import { checkTarget, clearPointer, copyTree, fmtBytes, hasData, markData, missingReason, removeTree, samePath, writePointer } from './plugin/datadir.mjs'
import { Progress } from './plugin/progress.mjs'
import { CHECK_DELAY_MS, CHECK_EVERY_MS, checkLatest } from './plugin/update.mjs'
import { ENGINE_ACTIONS, HOST_ACTIONS, METHOD_NAME, asArgs, callEngine, loadServiceBase, makeServiceClass, panelTimeout, slimState } from './plugin/panel.mjs'

export const name = 'dsh-douyin-helper'

const ROOT = dirname(fileURLToPath(import.meta.url))
const PKG = (() => { try { return JSON.parse(fs.readFileSync(join(ROOT, 'package.json'), 'utf8')) } catch { return {} } })()
const PKG_VERSION = PKG.version || ''
const PKG_NAME = PKG.name || name
const MAX_RESTARTS = 3
const STOP_WAIT_MS = 25000
const MCP_CLIENT = '@deepseek-ai/dsh-mcp-client'
// 剪映服务需要的系统环境变量（DeepSeek 的 MCP 启动器会清掉像密钥的变量；这些都不是）
const PASS_ENV = ['SystemRoot', 'SYSTEMROOT', 'windir', 'SystemDrive', 'ComSpec', 'PATH', 'Path', 'PATHEXT', 'TEMP', 'TMP',
  'USERPROFILE', 'USERNAME', 'USERDOMAIN', 'HOMEDRIVE', 'HOMEPATH', 'APPDATA', 'LOCALAPPDATA', 'ProgramData', 'ProgramFiles',
  'ProgramFiles(x86)', 'ProgramW6432', 'PUBLIC', 'COMPUTERNAME', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'OS',
  'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'no_proxy']

// Cordis 加载插件的方式：先看 default 导出，模块命名空间对象复制成普通对象（命名空间对象是冻结的）
export function pickPlugin(mod) {
  if (!mod) return null
  let m = mod.default ?? mod
  if (m && m.__esModule) m = m.default ?? m
  if (!m) return null
  if (typeof m === 'function') return m
  if (typeof m.apply === 'function') return Object.prototype.toString.call(m) === '[object Module]' ? { ...m } : m
  return null
}

export function mcpConfig(rt, env = process.env) {
  const pass = {}
  for (const k of PASS_ENV) if (env[k]) pass[k] = env[k]
  return {
    serverName: 'jianying',
    transport: 'stdio',
    command: rt.python,
    args: ['-m', 'app.mcp.jianying_server'],
    cwd: rt.appDir,
    env: { ...pass, AIW_DSH: '1', AIW_DATA_DIR: rt.L.data, AIW_HOME: rt.L.home, PYTHONIOENCODING: 'utf-8', PYTHONNOUSERSITE: '1', ...(rt.sprites ? { AIW_SPRITES_DIR: rt.sprites } : {}) },
    toolCallTimeoutMs: 1800000,          // 出一条成片可能要十几分钟
    failOnStartupError: false,
    reconnect: { enabled: true, initialDelayMs: 1000, maxDelayMs: 30000 },
  }
}

// DeepSeek Harness 自己的 DeepSeek API Key（“设置 → 模型”里存的那把，凭据名 DEEPSEEK_API_KEY）：
// 经 DeepSeek 的凭据服务读（ctx.get('credentials')，和它自带的插件一个读法），读不到再看启动环境变量。
// Key 只交给本机的软件进程（启动时的环境变量 / 本机接口），不写文件、不进日志、不给浏览器。
export const DSH_KEY_REF = 'DEEPSEEK_API_KEY'
export const KEY_REFRESH_MS = 60000
export async function resolveDshKey(ctx, env = process.env) {
  try {
    const cred = typeof ctx?.get === 'function' ? ctx.get('credentials') : null
    if (cred && typeof cred.resolve === 'function') {
      const r = await cred.resolve(DSH_KEY_REF)
      const v = typeof r === 'string' ? r : (r && typeof r.value === 'string' ? r.value : '')
      if (v && v.trim()) return v.trim()
    }
  } catch { /* 没有凭据服务 / 没存 Key：看环境变量 */ }
  return String(env?.[DSH_KEY_REF] || '').trim()
}

export function engineCommand(rt) {
  return { file: rt.pythonw, args: [join(rt.appDir, 'run.py'), '--dsh'], cwd: rt.appDir }
}

// 挂上剪映 MCP 工具；返回挂上的那一份（搬数据时要卸下来、用新位置重新挂）
async function mountJianying(ctx, rt, L, alive, importMod = () => import(MCP_CLIENT)) {
  if (typeof ctx?.plugin !== 'function') return null
  let mod
  try {
    mod = await importMod()
  } catch (e) {
    logError(L, `没找到 ${MCP_CLIENT}，DeepSeek 里暂时用不了剪映工具（软件自己剪视频不受影响）：${e.message}`)
    return null
  }
  const plugin = pickPlugin(mod)
  if (!plugin) { logError(L, `${MCP_CLIENT} 的导出认不出来，没挂上剪映工具`); return null }
  if (!alive()) return null
  try {
    return ctx.plugin(plugin, mcpConfig(rt)) || null
  } catch (e) {
    logError(L, `挂剪映 MCP 工具失败：${e.message}`)
    return null
  }
}

// 弹出 Windows 的“选择文件夹 / 选择文件”窗口（PowerShell + WinForms，窗口放在最前面），把选中的路径（一行一个）用 UTF-8 写到标准输出。
// 选什么由环境变量决定：AIW_PICK_MODE（folder / file / files）、AIW_PICK_FILTER（“说明|*.mp4;*.mov|…”）、AIW_PICK_TITLE、AIW_PICK_INIT
export const PICK_FOLDER_PS = `
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.FormBorderStyle = 'None'
$owner.StartPosition = 'CenterScreen'
$owner.Size = New-Object System.Drawing.Size(1, 1)
$owner.Opacity = 0
$owner.Show()
$owner.Activate()
$mode = $env:AIW_PICK_MODE
if (-not $mode) { $mode = 'folder' }
$picked = @()
if ($mode -eq 'folder') {
  $d = New-Object System.Windows.Forms.FolderBrowserDialog
  $d.Description = if ($env:AIW_PICK_TITLE) { $env:AIW_PICK_TITLE } else { '选一个文件夹放她的数据（记忆、抖音登录状态、草稿）' }
  $d.ShowNewFolderButton = $true
  if ($env:AIW_PICK_INIT -and (Test-Path -LiteralPath $env:AIW_PICK_INIT)) { $d.SelectedPath = $env:AIW_PICK_INIT }
  if ($d.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { $picked = @($d.SelectedPath) }
} else {
  $d = New-Object System.Windows.Forms.OpenFileDialog
  if ($env:AIW_PICK_TITLE) { $d.Title = $env:AIW_PICK_TITLE }
  if ($env:AIW_PICK_FILTER) { $d.Filter = $env:AIW_PICK_FILTER }
  $d.Multiselect = ($mode -eq 'files')
  if ($env:AIW_PICK_INIT -and (Test-Path -LiteralPath $env:AIW_PICK_INIT)) { $d.InitialDirectory = $env:AIW_PICK_INIT }
  if ($d.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { $picked = @($d.FileNames) }
}
$owner.Close()
if ($picked.Count -gt 0) {
  $b = [System.Text.Encoding]::UTF8.GetBytes(($picked -join [char]10))
  $o = [Console]::OpenStandardOutput()
  $o.Write($b, 0, $b.Length)
  $o.Flush()
}
`

export function pickFolderCommand() {
  const enc = Buffer.from(PICK_FOLDER_PS, 'utf16le').toString('base64')
  return {
    file: 'powershell.exe',
    args: ['-NoProfile', '-NonInteractive', '-STA', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-EncodedCommand', enc],
  }
}

export function apply(ctx, config = {}) {
  config = config || {}
  if (process.platform !== 'win32') return          // 这个软件只能在 Windows 上用
  const helper = createHelper(ctx, config)
  helper.boot()
  helper.registerPanel()
  if (typeof ctx?.effect === 'function') ctx.effect(() => () => helper.stop())
  else if (typeof ctx?.on === 'function') ctx.on('dispose', () => helper.stop())
}

// 插件的全部状态和动作（apply 用它；测试里可以换掉启动 / 准备环境的函数）
export function createHelper(ctx, config = {}, deps = {}) {
  const env = deps.env ?? process.env
  const spawnFn = deps.spawn ?? spawn
  const ensure = deps.ensureRuntime ?? ensureRuntime
  const importer = deps.importer
  const importMcp = deps.importMcp                // 测试用：换掉剪映 MCP 客户端
  const resolveKey = deps.resolveKey ?? (() => resolveDshKey(ctx, env))
  const copy = deps.copyTree ?? copyTree
  const L = resolveLayout(config, env)
  const stopFileOf = () => join(L.data, 'dsh-stop.flag')
  const progress = deps.progress ?? new Progress(L.status)
  const state = {
    setup: { state: 'starting', text: '正在检查运行环境…', percent: null, error: '', detail: [], at: Date.now() },
    engine: { running: false, pid: 0, startedAt: 0, restarts: 0, lastExit: '' },
    move: { state: 'idle', text: '', percent: null, error: '', from: '', to: '', at: 0 },
    pick: { open: false, seq: 0, dir: '', paths: [], cancelled: false, error: '' },
    update: { state: 'idle', current: PKG_VERSION, latest: '', newer: false, publishedAt: '', matureAt: '', notes: [], error: '', checkedAt: 0, registry: '' },
  }
  let abort = new AbortController()
  let rt = null
  let child = null
  let token = ''
  let disposed = false
  let restarts = 0
  let booting = null
  let mcp = null              // 挂上的剪映 MCP 工具
  let moving = null           // 正在搬数据
  let picking = null          // “选择文件夹”窗口开着
  let checking = null         // 正在去 npm 查新版本
  let updateTimer = null
  let dshKey = ''             // DeepSeek Harness 的 DeepSeek API Key（软件默认用它，见 app/llm/dshkey.py）
  let keyTimer = null

  const setSetup = (patch) => { Object.assign(state.setup, patch, { at: Date.now() }) }
  const status = (s = {}) => {
    progress.update(s)
    const patch = { state: 'working' }
    if (s.text !== undefined) patch.text = s.text
    if (s.percent !== undefined) patch.percent = s.percent
    setSetup(patch)
  }

  const start = (r) => {
    const stopFile = stopFileOf()
    try { fs.rmSync(stopFile, { force: true }) } catch { /* 没有就算了 */ }
    token = randomBytes(24).toString('hex')     // 设置页和软件说话的口令：每次启动换一个
    const cmd = engineCommand(r)
    // pythonw.exe 本来就没有黑框；不能加 windowsHide：那会让她的第一个窗口（控制面板 / 桌宠）也被藏起来
    const c = spawnFn(cmd.file, cmd.args, {
      cwd: cmd.cwd,
      windowsHide: false,
      stdio: 'ignore',
      env: engineEnv(L, env, { AIW_DSH: '1', AIW_PARENT_PID: String(process.pid), AIW_STOP_FILE: stopFile, AIW_CONTROL_TOKEN: token, ...(r.sprites ? { AIW_SPRITES_DIR: r.sprites } : {}), ...(dshKey ? { AIW_DSH_DEEPSEEK_KEY: dshKey } : {}) }),
    })
    child = c
    c._aiwStopFile = stopFile
    Object.assign(state.engine, { running: true, pid: c.pid || 0, startedAt: Date.now(), restarts })
    c.on('error', (e) => logError(L, `软件没启动起来：${e.message}`))
    c.on('exit', (code, signal) => {
      if (child === c) child = null
      Object.assign(state.engine, { running: false, pid: 0, lastExit: signal ? `信号 ${signal}` : `代码 ${code}` })
      if (disposed || c._aiwStopping) return
      // 0：正常退出（比如已经开着一个了）；不是 0：崩了，过几秒重开（最多 3 次）
      if (code !== 0) {
        logError(L, `软件意外退出了（代码 ${code}，信号 ${signal || '无'}）`)
        if (restarts++ < MAX_RESTARTS) setTimeout(() => { if (!disposed && !child) start(r) }, 5000)
      }
    })
  }

  // 先请软件自己退出（关好浏览器、存好登录状态），25 秒还没退再强制结束
  const stopEngine = () => new Promise((done) => {
    const c = child
    if (!c) return done()
    c._aiwStopping = true
    const stopFile = c._aiwStopFile || stopFileOf()
    try {
      fs.mkdirSync(dirname(stopFile), { recursive: true })
      fs.writeFileSync(stopFile, String(Date.now()))
    } catch (e) {
      logError(L, `没能通知软件退出：${e.message}`)
    }
    const force = setTimeout(() => { killTree(c.pid); done() }, STOP_WAIT_MS)
    c.once('exit', () => { clearTimeout(force); done() })
  })

  const boot = () => {
    scheduleUpdateCheck()
    if (booting) return booting
    if (child || moving) return Promise.resolve()          // 软件已经在运行了 / 正在搬数据（搬完自己会启动）
    booting = (async () => {
      setSetup({ state: 'working', text: '正在检查运行环境…', percent: null, error: '', detail: [] })
      try {
        rt = await ensure({ root: ROOT, config, env, signal: abort.signal, status })
        rt.L = L                                   // 同一份位置信息：搬数据后软件、剪映工具都跟着用新位置
      } catch (e) {
        if (disposed || e?.name === 'AbortError') return progress.close()
        const detail = [].concat(e.tail || []).map(String).slice(-30)
        logError(L, `准备运行环境失败：${e.message}${detail.length ? `\n${detail.join('\n')}` : ''}`)
        setSetup({ state: 'error', text: `没准备好：${e.message}`, error: e.message, detail, percent: null, code: e.code || '' })
        progress.fail(`没准备好：${e.message}`, `可以在 DeepSeek 的“设置 → AI也要刷抖音 → 运行环境”里重试；详细原因在 ${L.log}`)
        return
      }
      progress.done()
      setSetup({ state: 'ready', text: '运行环境准备好了', percent: null, error: '', detail: [], code: '' })
      if (disposed) return
      await refreshKey(false)
      if (disposed) return
      start(rt)
      scheduleKeyRefresh()
      await mountMcp()
    })().finally(() => { booting = null })
    return booting
  }

  // 重新读一次 DeepSeek Harness 的 Key；变了（换了 / 删了 / 刚存上）就经本机接口告诉软件
  const refreshKey = async (push = true) => {
    let k = ''
    try { k = String(await resolveKey() || '').trim() } catch { k = '' }
    if (k === dshKey) return false
    dshKey = k
    if (push && child && token) await callEngine(L.data, token, 'dsh_key', [k], 5000)
    return true
  }

  const scheduleKeyRefresh = () => {
    if (keyTimer || disposed) return
    keyTimer = setInterval(() => { if (!disposed) refreshKey(true).catch(() => {}) }, deps.keyRefreshMs ?? KEY_REFRESH_MS)
    keyTimer.unref?.()
  }

  const mountMcp = async () => {
    if (config.jianyingMcp === false || !rt || rt._mcpMounted) return
    rt._mcpMounted = true
    mcp = await mountJianying(ctx, rt, L, () => !disposed, importMcp)
  }

  // 卸下剪映 MCP 工具（它的服务也开着数据文件夹）；卸不下返回 false
  const unmountMcp = async () => {
    if (!mcp) return true
    const f = mcp
    try {
      if (typeof f.dispose === 'function') await f.dispose()
      else if (typeof f === 'function') await f()
      else return false
    } catch (e) {
      logError(L, `卸下剪映 MCP 工具失败：${e.message}`)
      return false
    }
    mcp = null
    if (rt) rt._mcpMounted = false
    return true
  }

  const dataInfo = () => ({
    dir: L.data,
    source: L.dataSource || 'default',
    defaultDir: L.dataDefault || join(L.home, 'data'),
    missing: missingReason(L.data, L.dataSource),
    locked: L.dataSource === 'config',
  })

  const forbidden = () => [L.apps, L.venv, L.ownPythonDir, L.setup, ROOT, join(L.home, 'node_modules')]

  const checkData = async (dir) => {
    if (L.dataSource === 'config') return { ok: false, error: '数据位置写在插件配置的 dataDir 里了：要改请改 cordis.patch.yml' }
    const miss = !!missingReason(L.data, L.dataSource)
    const r = await checkTarget(dir, { L, current: L.data, currentMissing: miss, forbidden: forbidden(), env })
    if (!r.ok) return r
    const tips = []
    if (r.existing) tips.push('那里已经有她的数据了：可以直接改用那份（现在这份不动）')
    else if (miss) tips.push('现在的数据文件夹找不到了：只能换到一个新的空文件夹（相当于从头开始）')
    else tips.push(`要复制 ${fmtBytes(r.needBytes)}${r.freeBytes === null ? '' : `，那里还有 ${fmtBytes(r.freeBytes)} 空间`}`)
    return { ...r, tips }
  }

  const setMove = (patch) => { Object.assign(state.move, patch, { at: Date.now() }) }

  // 搬数据：mode 'move' 复制过去再改用新位置；'switch' 直接改用那里已有的数据（或者现在的找不到了）
  const moveData = async ({ dir, mode = 'move', deleteOld = false } = {}) => {
    if (moving) return { ok: false, error: '正在搬，等它搬完' }
    if (booting) return { ok: false, error: '运行环境还在准备，等准备好再搬' }
    if (picking) return { ok: false, error: '先关掉“选择文件夹”窗口' }
    const chk = await checkData(dir)
    if (!chk.ok) return chk
    if (mode === 'move' && !chk.canMove) return { ok: false, error: chk.existing ? '那里已经有她的数据了：选“改用那里的数据”，或者换个空文件夹' : '现在的数据找不到了，没法搬' }
    if (mode === 'switch' && !chk.canSwitch) return { ok: false, error: '那里没有她的数据：选“搬过去”' }
    if (mode !== 'move' && mode !== 'switch') return { ok: false, error: `不认识的方式：${mode}` }
    const from = L.data
    const to = chk.dir
    setMove({ state: 'working', text: '正在让她先停下来（关好浏览器、存好登录状态）…', percent: null, error: '', from, to })
    moving = (async () => {
      const wasRunning = !!child
      let createdTo = false
      try {
        await stopEngine()
        if (disposed) throw new Error('插件已经停了')
        const mcpOff = await unmountMcp()
        if (mode === 'move') {
          createdTo = !fs.existsSync(to)
          setMove({ text: '正在复制…', percent: 0 })
          const res = await copy(from, to, {
            signal: abort.signal,
            onProgress: (done, total) => setMove({ text: `正在复制… ${fmtBytes(done)} / ${fmtBytes(total)}`, percent: total ? Math.round((done / total) * 100) : 100 }),
          })
          markData(to)
          setMove({ text: `复制好了（${res.files} 个文件，${fmtBytes(res.bytes)}），正在切换…`, percent: 100 })
        }
        if (samePath(to, L.dataDefault)) clearPointer(L.home)
        else writePointer(L.home, to, { movedFrom: from })
        L.data = to
        L.log = join(to, 'logs', 'dsh-plugin.log')
        L.dataSource = samePath(to, L.dataDefault) ? 'default' : 'custom'
        let left = []
        if (mode === 'move' && deleteOld) {
          setMove({ text: '正在删掉原来的文件夹…' })
          left = await removeTree(from)
        }
        let text = `搬好了：她的数据现在在 ${to}`
        if (mode === 'switch') text = `改好了：现在用的是 ${to} 里的数据`
        if (left.length) text += `。原来的文件夹有 ${left.length} 样东西被占用没删掉，可以以后手动删：${from}`
        else if (mode === 'move' && !deleteOld) text += `。原来的文件夹还留着（${from}），确认没问题后可以手动删掉`
        if (!mcpOff) text += '。DeepSeek 里的剪映工具要重启 DeepSeek 后才会用新位置'
        setMove({ state: 'done', text, percent: null, error: '' })
      } catch (e) {
        logError(L, `搬数据失败：${e.message}`)
        if (mode === 'move' && L.data === from) {
          try { if (createdTo) fs.rmSync(to, { recursive: true, force: true }); else await removeTree(to, { keepDir: true }) } catch { /* 留着就留着 */ }
        }
        setMove({ state: 'error', text: `没搬成：${e.message}（还用原来的位置，数据没动）`, error: e.message, percent: null })
      } finally {
        if (!disposed) {
          if (rt && (wasRunning || state.setup.state === 'ready')) {
            restarts = 0
            start(rt)
            await mountMcp()
          } else if (!rt) {
            restarts = 0
            moving = null
            boot()
          }
        }
        moving = null
      }
    })()
    return { ok: true, data: { started: true, to } }
  }

  // “浏览…”：弹出选择文件夹的窗口。用户可能要选很久：等 15 秒还没选好就先返回 pending，
  // 设置页再从 snapshot().pick 里等结果（远程调用通道不一定允许一直等）
  const pickFolder = (initial, waitMs) => pickPaths({ mode: 'folder', initial }, waitMs)

  const pickPaths = async (spec = {}, waitMs = deps.pickWaitMs ?? 15000) => {
    const pk = state.pick
    if (!picking) {
      pk.seq += 1
      Object.assign(pk, { open: true, dir: '', paths: [], cancelled: false, error: '' })
      picking = new Promise((resolve) => {
        const cmd = pickFolderCommand()
        let out = Buffer.alloc(0)
        let c
        try {
          c = spawnFn(cmd.file, cmd.args, {
            windowsHide: false, detached: true, stdio: ['ignore', 'pipe', 'ignore'],
            env: {
              ...env,
              AIW_PICK_MODE: ['folder', 'file', 'files'].includes(spec.mode) ? spec.mode : 'folder',
              AIW_PICK_FILTER: String(spec.filter || '').slice(0, 400),
              AIW_PICK_TITLE: String(spec.title || '').slice(0, 120),
              AIW_PICK_INIT: String(spec.initial || (spec.mode && spec.mode !== 'folder' ? '' : L.data) || ''),
            },
          })
        } catch (e) {
          resolve({ error: `打不开选择文件夹的窗口：${e.message}` })
          return
        }
        c.stdout?.on('data', (b) => { out = Buffer.concat([out, Buffer.from(b)]) })
        c.on('error', (e) => resolve({ error: `打不开选择文件夹的窗口：${e.message}` }))
        c.on('exit', () => {
          const paths = out.toString('utf8').split(/\r?\n/).map((x) => x.trim()).filter(Boolean)
          resolve(paths.length ? { dir: paths[0], paths } : { cancelled: true })
        })
      }).then((r) => {
        Object.assign(pk, { open: false, dir: r.dir || '', paths: r.paths || [], cancelled: !!r.cancelled, error: r.error || '' })
        return r
      }).finally(() => { picking = null })
    }
    const seq = pk.seq
    let timer
    const r = await Promise.race([picking, new Promise((res) => { timer = setTimeout(() => res(null), waitMs) })])
    clearTimeout(timer)
    if (!r) return { ok: true, data: { pending: true, seq } }
    if (r.error) return { ok: false, error: r.error }
    if (spec.mode && spec.mode !== 'folder') return { ok: true, data: r.paths ? { paths: r.paths, seq } : { paths: [], cancelled: true, seq } }
    return { ok: true, data: r.dir ? { dir: r.dir, seq } : { dir: '', cancelled: true, seq } }
  }

  // 去 npm 查一下有没有新版本（只读；真正的更新由设置页交给 DeepSeek 的插件管理去做）
  const checkUpdate = () => {
    if (checking) return checking
    const u = state.update
    Object.assign(u, { state: 'checking', error: '' })
    checking = checkLatest(PKG_NAME, PKG_VERSION, { fetchFn: deps.fetch ?? globalThis.fetch, registries: deps.registries, signal: abort.signal })
      .then((r) => {
        if (r.ok) {
          Object.assign(u, {
            state: 'done', latest: r.latest, newer: r.newer, publishedAt: r.publishedAt, matureAt: r.matureAt,
            notes: r.notes, registry: r.registry, error: r.deprecated ? `这个版本被标记为不建议使用：${r.deprecated}` : '',
          })
        } else {
          Object.assign(u, { state: 'error', error: r.error, newer: false })
        }
        u.checkedAt = Date.now()
        return { ...u, notes: [...u.notes] }
      })
      .catch((e) => {
        Object.assign(u, { state: 'error', error: String(e?.message || e), checkedAt: Date.now() })
        return { ...u, notes: [...u.notes] }
      })
      .finally(() => { checking = null })
    return checking
  }

  const scheduleUpdateCheck = () => {
    if (updateTimer || config.checkUpdates === false || disposed) return
    const tick = (ms) => {
      updateTimer = setTimeout(async () => {
        if (disposed) return
        await checkUpdate()
        tick(CHECK_EVERY_MS)
      }, ms)
      updateTimer.unref?.()                    // 别因为这个让进程退不出去
    }
    tick(deps.updateDelayMs ?? CHECK_DELAY_MS)
  }

  const openInExplorer = (arg) => {
    try {
      spawnFn('explorer.exe', [arg], { detached: true, stdio: 'ignore', windowsHide: false }).unref?.()
      return { ok: true, data: true }
    } catch (e) {
      return { ok: false, error: e.message }
    }
  }

  // 设置页的仪表盘：每 3 秒来要一次
  const snapshot = async () => {
    const out = {
      name: PKG_NAME,
      version: PKG_VERSION,
      update: { ...state.update, notes: [...state.update.notes] },
      home: L.home,
      data: dataInfo(),
      move: { ...state.move },
      pick: { ...state.pick, paths: [...state.pick.paths] },
      setup: { ...state.setup, detail: [...state.setup.detail] },
      engine: { ...state.engine },
      dshKey: !!dshKey,
      control: false,
      state: null,
      error: '',
    }
    if (child && token && !moving) {
      const r = await callEngine(L.data, token, 'get_state', [1], 8000)
      out.control = !r.offline
      if (r.ok) out.state = slimState(r.data)
      else out.error = r.offline ? '' : String(r.error || '')
    }
    return out
  }

  // 设置页上的按钮和开关
  const invoke = async (action, payload) => {
    action = String(action || '')
    if (HOST_ACTIONS.has(action)) {
      const p = payload && typeof payload === 'object' && !Array.isArray(payload) ? payload : (Array.isArray(payload) ? payload[0] || {} : {})
      if (action === 'pick_folder') return pickFolder(p.initial)
      if (action === 'pick_paths') return pickPaths({ mode: p.mode, filter: p.filter, title: p.title, initial: p.initial })
      if (action === 'panel_font') {
        // 完整控制面板用的卡通字体（iframe 里没法按相对路径加载）：按 base64 给一次
        try { return { ok: true, data: fs.readFileSync(join(ROOT, 'web', 'assets', 'fonts', 'ZCOOLKuaiLe-Regular.ttf')).toString('base64') } } catch { return { ok: false, error: '没有卡通字体' } }
      }
      if (action === 'check_data_dir') {
        const r = await checkData(p.dir)
        return r.ok ? { ok: true, data: r } : r
      }
      if (action === 'move_data') return moveData(p)
      if (action === 'check_update') return { ok: true, data: await checkUpdate() }
      if (moving) return { ok: false, error: '正在搬数据，等搬完再试' }
      if (action === 'retry_setup') {
        if (booting) return { ok: true, data: 'busy' }
        if (child) return { ok: true, data: 'running' }
        restarts = 0
        boot()
        return { ok: true, data: 'started' }
      }
      if (action === 'restart_engine') {
        if (!rt) return { ok: false, error: '运行环境还没准备好' }
        await stopEngine()
        if (disposed) return { ok: false, error: '插件已经停了' }
        restarts = 0
        start(rt)
        return { ok: true, data: true }
      }
      if (action === 'open_home') return openInExplorer(L.home)
      if (action === 'open_data') return openInExplorer(fs.existsSync(L.data) ? L.data : L.home)
      if (action === 'open_log') return fs.existsSync(L.log) ? openInExplorer(`/select,${L.log}`) : openInExplorer(L.home)
    }
    if (!ENGINE_ACTIONS.has(action)) return { ok: false, error: `不支持的操作：${action}` }
    if (moving) return { ok: false, error: '正在搬数据，她先歇一会儿' }
    if (!child) return { ok: false, error: state.setup.state === 'ready' ? '软件没在运行，点“重新启动软件”试试' : '运行环境还没准备好' }
    const r = await callEngine(L.data, token, action, asArgs(payload), action === 'get_state' ? 8000 : 30000)
    const { offline, ...rest } = r
    return offline ? { ok: false, error: '软件还在启动，等几秒再试' } : rest
  }

  // 完整控制面板（设置页里的 iframe）调软件：原样转过去，能调哪些由软件那边（app/control.py 的 ALLOWED）决定
  const call = async (method, args) => {
    method = String(method || '')
    if (!METHOD_NAME.test(method) || method === 'dsh_key') return { ok: false, error: `不认识的操作：${method.slice(0, 40)}` }
    if (moving) return { ok: false, error: '正在搬数据，她先歇一会儿' }
    if (!child) return { ok: false, error: state.setup.state === 'ready' ? '软件没在运行，到“运行环境”里点“重新启动软件”' : '运行环境还没准备好' }
    const r = await callEngine(L.data, token, method, Array.isArray(args) ? args : asArgs(args), panelTimeout(method))
    const { offline, ...rest } = r
    return offline ? { ok: false, error: '软件还在启动，等几秒再试' } : rest
  }

  // 在 DeepSeek 的设置里加上“AI也要刷抖音”这一页（浏览器那半边在 lib/client.js）
  const registerPanel = async () => {
    let Service
    try {
      Service = await loadServiceBase(ctx, importer)
    } catch (e) {
      Service = null
      logError(L, `设置页没挂上：${e.message}`)
    }
    if (!Service) {
      logError(L, '设置页没挂上：找不到 DeepSeek Harness 的 Service 基类')
      return false
    }
    if (disposed || typeof ctx?.plugin !== 'function') return false
    try {
      ctx.plugin(makeServiceClass(Service, { snapshot, invoke, call }))
      return true
    } catch (e) {
      logError(L, `设置页没挂上：${e.message}`)
      return false
    }
  }

  const stop = async () => {
    disposed = true
    clearTimeout(updateTimer)
    clearInterval(keyTimer)
    abort.abort()
    progress.close()
    await stopEngine()
    if (moving) { try { await moving } catch { /* 已经记过日志 */ } }
  }

  return {
    L, state, boot, stop, snapshot, invoke, call, registerPanel, start, stopEngine, moveData, checkData,
    get child() { return child }, get token() { return token }, get moving() { return moving }, get mcp() { return mcp },
    refreshKey, get hasKey() { return !!dshKey },
  }
}
