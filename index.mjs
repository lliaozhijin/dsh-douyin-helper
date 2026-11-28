// AI也要刷抖音（dsh-douyin-helper）—— DeepSeek Harness 插件。
//
// 在 DeepSeek Harness 里“添加第三方插件”，填这个 git 仓库的地址就能装（不用运行任何 .bat）：
//   1. DeepSeek 启动时加载本插件；第一次会自己准备运行环境（找 / 装 Python 3.12，建环境，装依赖），弹个小窗口显示进度；
//   2. 准备好就把“AI也要刷抖音”打开（控制面板 + 桌宠）。控制面板上的“开始刷抖音”：先回完私信和评论，再刷视频；
//   3. DeepSeek 的“设置”里多一页“AI也要刷抖音”：仪表盘、功能开关、桌宠、运行环境（浏览器那半边在 lib/client.js，
//      数据经 DeepSeek 自己的远程调用通道向这里要，见 plugin/panel.mjs；这里再经本机接口问软件，见 app/control.py）；
//   4. 剪映“一句话出成片”同时挂成 DeepSeek 的 MCP 工具：mcp__jianying__jianying_make_video / jianying_status / jianying_cancel；
//   5. DeepSeek 关掉、插件被卸载 / 热更新：先通知软件正常退出（关好浏览器、存好登录状态），25 秒还没退再强制结束。
//
// 运行环境和数据都在 %LOCALAPPDATA%\aiWannaTikTok-dsh（插件配置 home 可以改），插件更新 / 重装不会丢数据。
// 只在出错时记日志：%LOCALAPPDATA%\aiWannaTikTok-dsh\data\logs\dsh-plugin.log。
//
// 可选配置（写在 profile 的 cordis.patch.yml 里，按 id: dsh-douyin-helper 覆盖）：
//   home        运行环境和数据放哪
//   python      指定用哪个 Python 3.11 / 3.12（python.exe 的完整路径）
//   pipIndex    指定装依赖用的下载源（默认依次试清华、PyPI 官方、阿里云）
//   jianyingMcp 设成 false 就不在 DeepSeek 里挂剪映工具（软件自己剪视频不受影响）
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import fs from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ensureRuntime, engineEnv, homeDir, killTree, layout, logError } from './plugin/runtime.mjs'
import { Progress } from './plugin/progress.mjs'
import { ENGINE_ACTIONS, HOST_ACTIONS, asArgs, callEngine, loadServiceBase, makeServiceClass, slimState } from './plugin/panel.mjs'

export const name = 'dsh-douyin-helper'

const ROOT = dirname(fileURLToPath(import.meta.url))
const PKG_VERSION = (() => { try { return JSON.parse(fs.readFileSync(join(ROOT, 'package.json'), 'utf8')).version || '' } catch { return '' } })()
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
    env: { ...pass, AIW_DSH: '1', AIW_DATA_DIR: rt.L.data, AIW_HOME: rt.L.home, PYTHONIOENCODING: 'utf-8', PYTHONNOUSERSITE: '1' },
    toolCallTimeoutMs: 1800000,          // 出一条成片可能要十几分钟
    failOnStartupError: false,
    reconnect: { enabled: true, initialDelayMs: 1000, maxDelayMs: 30000 },
  }
}

export function engineCommand(rt) {
  return { file: rt.pythonw, args: [join(rt.appDir, 'run.py'), '--dsh'], cwd: rt.appDir }
}

async function mountJianying(ctx, rt, L, alive) {
  if (typeof ctx?.plugin !== 'function') return
  let mod
  try {
    mod = await import(MCP_CLIENT)
  } catch (e) {
    logError(L, `没找到 ${MCP_CLIENT}，DeepSeek 里暂时用不了剪映工具（软件自己剪视频不受影响）：${e.message}`)
    return
  }
  const plugin = pickPlugin(mod)
  if (!plugin) return logError(L, `${MCP_CLIENT} 的导出认不出来，没挂上剪映工具`)
  if (!alive()) return
  try {
    ctx.plugin(plugin, mcpConfig(rt))
  } catch (e) {
    logError(L, `挂剪映 MCP 工具失败：${e.message}`)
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
  const L = layout(homeDir(config, env))
  const stopFile = join(L.data, 'dsh-stop.flag')
  const progress = deps.progress ?? new Progress(L.status)
  const state = {
    setup: { state: 'starting', text: '正在检查运行环境…', percent: null, error: '', detail: [], at: Date.now() },
    engine: { running: false, pid: 0, startedAt: 0, restarts: 0, lastExit: '' },
  }
  let abort = new AbortController()
  let rt = null
  let child = null
  let token = ''
  let disposed = false
  let restarts = 0
  let booting = null

  const setSetup = (patch) => { Object.assign(state.setup, patch, { at: Date.now() }) }
  const status = (s = {}) => {
    progress.update(s)
    const patch = { state: 'working' }
    if (s.text !== undefined) patch.text = s.text
    if (s.percent !== undefined) patch.percent = s.percent
    setSetup(patch)
  }

  const start = (r) => {
    try { fs.rmSync(stopFile, { force: true }) } catch { /* 没有就算了 */ }
    token = randomBytes(24).toString('hex')     // 设置页和软件说话的口令：每次启动换一个
    const cmd = engineCommand(r)
    // pythonw.exe 本来就没有黑框；不能加 windowsHide：那会让她的第一个窗口（控制面板 / 桌宠）也被藏起来
    const c = spawnFn(cmd.file, cmd.args, {
      cwd: cmd.cwd,
      windowsHide: false,
      stdio: 'ignore',
      env: engineEnv(L, env, { AIW_DSH: '1', AIW_PARENT_PID: String(process.pid), AIW_STOP_FILE: stopFile, AIW_CONTROL_TOKEN: token }),
    })
    child = c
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
    if (booting) return booting
    if (child) return Promise.resolve()          // 软件已经在运行了
    booting = (async () => {
      setSetup({ state: 'working', text: '正在检查运行环境…', percent: null, error: '', detail: [] })
      try {
        rt = await ensure({ root: ROOT, config, env, signal: abort.signal, status })
      } catch (e) {
        if (disposed || e?.name === 'AbortError') return progress.close()
        const detail = [].concat(e.tail || []).map(String).slice(-30)
        logError(L, `准备运行环境失败：${e.message}${detail.length ? `\n${detail.join('\n')}` : ''}`)
        setSetup({ state: 'error', text: `没准备好：${e.message}`, error: e.message, detail, percent: null })
        progress.fail(`没准备好：${e.message}`, `可以在 DeepSeek 的“设置 → AI也要刷抖音 → 运行环境”里重试；详细原因在 ${L.log}`)
        return
      }
      progress.done()
      setSetup({ state: 'ready', text: '运行环境准备好了', percent: null, error: '', detail: [] })
      if (disposed) return
      start(rt)
      if (config.jianyingMcp !== false && !rt._mcpMounted) {
        rt._mcpMounted = true
        await mountJianying(ctx, rt, L, () => !disposed)
      }
    })().finally(() => { booting = null })
    return booting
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
      version: PKG_VERSION,
      home: L.home,
      setup: { ...state.setup, detail: [...state.setup.detail] },
      engine: { ...state.engine },
      control: false,
      state: null,
      error: '',
    }
    if (child && token) {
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
      if (action === 'open_log') return fs.existsSync(L.log) ? openInExplorer(`/select,${L.log}`) : openInExplorer(L.home)
    }
    if (!ENGINE_ACTIONS.has(action)) return { ok: false, error: `不支持的操作：${action}` }
    if (!child) return { ok: false, error: state.setup.state === 'ready' ? '软件没在运行，点“重新启动软件”试试' : '运行环境还没准备好' }
    const r = await callEngine(L.data, token, action, asArgs(payload), action === 'get_state' ? 8000 : 30000)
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
      ctx.plugin(makeServiceClass(Service, { snapshot, invoke }))
      return true
    } catch (e) {
      logError(L, `设置页没挂上：${e.message}`)
      return false
    }
  }

  const stop = async () => {
    disposed = true
    abort.abort()
    progress.close()
    await stopEngine()
  }

  return { L, state, boot, stop, snapshot, invoke, registerPanel, start, stopEngine, get child() { return child }, get token() { return token } }
}
