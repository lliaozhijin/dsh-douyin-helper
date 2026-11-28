// AI也要刷抖音（dsh-douyin-helper）—— DeepSeek Harness 插件。
//
// 在 DeepSeek Harness 里“添加第三方插件”，填这个 git 仓库的地址就能装（不用运行任何 .bat）：
//   1. DeepSeek 启动时加载本插件；第一次会自己准备运行环境（找 / 装 Python 3.12，建环境，装依赖），弹个小窗口显示进度；
//   2. 准备好就把“AI也要刷抖音”打开（控制面板 + 桌宠）。控制面板上的“开始刷抖音”：先回完私信和评论，再刷视频；
//   3. 剪映“一句话出成片”同时挂成 DeepSeek 的 MCP 工具：mcp__jianying__jianying_make_video / jianying_status / jianying_cancel；
//   4. DeepSeek 关掉、插件被卸载 / 热更新：先通知软件正常退出（关好浏览器、存好登录状态），25 秒还没退再强制结束。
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
import fs from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ensureRuntime, engineEnv, homeDir, killTree, layout, logError } from './plugin/runtime.mjs'
import { Progress } from './plugin/progress.mjs'

export const name = 'dsh-douyin-helper'

const ROOT = dirname(fileURLToPath(import.meta.url))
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
  const L = layout(homeDir(config))
  const stopFile = join(L.data, 'dsh-stop.flag')
  const progress = new Progress(L.status)
  const abort = new AbortController()
  let child = null
  let disposed = false
  let restarts = 0

  const start = (rt) => {
    try { fs.rmSync(stopFile, { force: true }) } catch { /* 没有就算了 */ }
    const cmd = engineCommand(rt)
    // pythonw.exe 本来就没有黑框；不能加 windowsHide：那会让她的第一个窗口（控制面板 / 桌宠）也被藏起来
    child = spawn(cmd.file, cmd.args, {
      cwd: cmd.cwd,
      windowsHide: false,
      stdio: 'ignore',
      env: engineEnv(L, process.env, { AIW_DSH: '1', AIW_PARENT_PID: String(process.pid), AIW_STOP_FILE: stopFile }),
    })
    child.on('error', (e) => logError(L, `软件没启动起来：${e.message}`))
    child.on('exit', (code, signal) => {
      child = null
      if (disposed) return
      // 0：正常退出（比如已经开着一个了）；不是 0：崩了，过几秒重开（最多 3 次）
      if (code !== 0) {
        logError(L, `软件意外退出了（代码 ${code}，信号 ${signal || '无'}）`)
        if (restarts++ < MAX_RESTARTS) setTimeout(() => { if (!disposed) start(rt) }, 5000)
      }
    })
  }

  const boot = async () => {
    let rt
    try {
      rt = await ensureRuntime({ root: ROOT, config, signal: abort.signal, status: (s) => progress.update(s) })
    } catch (e) {
      if (disposed || e?.name === 'AbortError') return progress.close()
      logError(L, `准备运行环境失败：${e.message}${e.tail?.length ? `\n${[].concat(e.tail).join('\n')}` : ''}`)
      progress.fail(`没准备好：${e.message}`, `详细原因在 ${L.log}`)
      return
    }
    progress.done()
    if (disposed) return
    start(rt)
    if (config.jianyingMcp !== false) await mountJianying(ctx, rt, L, () => !disposed)
  }

  const stop = () => new Promise((done) => {
    disposed = true
    abort.abort()
    progress.close()
    const c = child
    if (!c) return done()
    try {
      fs.mkdirSync(dirname(stopFile), { recursive: true })
      fs.writeFileSync(stopFile, String(Date.now()))
    } catch (e) {
      logError(L, `没能通知软件退出：${e.message}`)
    }
    const force = setTimeout(() => { killTree(c.pid); done() }, STOP_WAIT_MS)
    c.once('exit', () => { clearTimeout(force); done() })
  })

  boot()
  if (typeof ctx?.effect === 'function') ctx.effect(() => () => stop())
  else if (typeof ctx?.on === 'function') ctx.on('dispose', () => stop())
}
