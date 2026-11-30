// “设置 → AI也要刷抖音”页面的宿主半边：给浏览器半边（lib/client.js）提供两个远程方法。
//
//   douyinHelper/snapshot()               仪表盘要的全部状态：运行环境准备到哪了、软件开没开、她现在在做什么
//   douyinHelper/invoke(action, payload)  点按钮 / 改设置：转给软件的本机接口（app/control.py），或者插件自己做（重试、打开文件夹）
//   douyinHelper/call(method, args)       完整控制面板里的每个按钮：原样转给软件（能调哪些由 app/control.py 的 ALLOWED 决定）
//
// 用的是 DeepSeek Harness 自带的远程调用通道（Typert Gateway 的 SRC 方式）：一个普通的 Cordis 服务，
// 带上 typertRemote 绑定和方法标记，Gateway 就能按 “douyinHelper/<方法名>” 找到它；浏览器那边经 ctx.connection 调用。
// Web 版和桌面版走的是同一条通道（桌面版没有 HTTP，靠 IPC 转发）。
import http from 'node:http'
import fs from 'node:fs'
import { join } from 'node:path'

export const SERVICE_KEY = 'douyinHelper'
export const REMOTE_METHODS_KEY = '@deepseek-ai/dsh-typert-protocol/remote-methods'
export const CONTROL_FILE = 'control.json'

// 设置页能让软件做的事：和 app/control.py 的 ALLOWED 一致
export const ENGINE_ACTIONS = new Set([
  'get_state', 'get_history', 'report_get', 'doctor_info', 'storage_info', 'growth_info',
  'start_agent', 'pause_agent', 'douyin_login', 'browser_window', 'check_inbox_now', 'dismiss_alert',
  'get_messages', 'get_rules', 'save_rules', 'groups_list', 'group_mute',
  'get_persona', 'get_pet', 'save_pet', 'pet_action',
  'tools_jobs', 'jianying_info', 'tools_cancel', 'list_drafts', 'about',
  'open_panel', 'open_data_dir',
])
// 插件自己做的事（软件没开起来时也能用）
export const HOST_ACTIONS = new Set(['retry_setup', 'restart_engine', 'open_home', 'open_log', 'open_data', 'pick_folder', 'pick_paths',
  'check_data_dir', 'move_data', 'check_update', 'panel_font'])

// 完整控制面板调软件：等多久。要弹“选择文件”的不走这里（插件先弹窗选好路径，再一次性交给软件）；
// 生成东西、联网的（AI 配图、配音、测模型、登录……）给足时间
export const PANEL_SLOW = new Set(['draft_ai_image', 'draft_voice', 'draft_cards', 'try_chat', 'test_provider', 'voice_test',
  'sticker_preview', 'growth_card', 'report_get', 'doctor_feedback', 'fetch_friends', 'sync_signature', 'dump_page',
  'douyin_login', 'publish_draft', 'tools_setup', 'tools_start', 'pet_preview', 'storage_clean', 'card_bg_upload',
  'draft_add_files', 'upload_avatar', 'save_persona'])
export function panelTimeout(method) {
  if (method === 'get_state') return 10000
  return PANEL_SLOW.has(method) ? 150000 : 60000
}
export const METHOD_NAME = /^[a-z][a-z0-9_]{0,48}$/

// ---------- 和软件说话（本机接口） ----------

export function readControl(dataDir) {
  try {
    const j = JSON.parse(fs.readFileSync(join(dataDir, CONTROL_FILE), 'utf8'))
    const port = Number(j.port)
    return port > 0 && port < 65536 ? { port, pid: Number(j.pid) || 0 } : null
  } catch {
    return null
  }
}

export function postControl({ port, token, method, args = [], timeoutMs = 20000 }) {
  return new Promise((resolve) => {
    const body = Buffer.from(JSON.stringify({ method, args }), 'utf8')
    const req = http.request({
      host: '127.0.0.1',
      port,
      path: '/call',
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Content-Length': body.length, 'X-AIW-Token': token },
      timeout: timeoutMs,
    }, (res) => {
      const chunks = []
      res.on('data', (c) => chunks.push(c))
      res.on('end', () => {
        try {
          const j = JSON.parse(Buffer.concat(chunks).toString('utf8'))
          resolve(j && typeof j === 'object' && 'ok' in j ? j : { ok: false, error: '软件回的话看不懂' })
        } catch {
          resolve({ ok: false, error: `软件回的话看不懂（HTTP ${res.statusCode}）` })
        }
      })
    })
    req.on('timeout', () => { req.destroy(new Error('timeout')) })
    req.on('error', (e) => resolve({ ok: false, error: e.message === 'timeout' ? '软件没有及时回应' : `连不上软件：${e.message}`, offline: true }))
    req.end(body)
  })
}

export function callEngine(dataDir, token, method, args = [], timeoutMs = 20000) {
  const c = readControl(dataDir)
  if (!c || !token) return Promise.resolve({ ok: false, error: '软件还没准备好', offline: true })
  return postControl({ port: c.port, token, method, args, timeoutMs })
}

export function asArgs(payload) {
  if (payload === undefined || payload === null) return []
  return Array.isArray(payload) ? payload : [payload]
}

// 仪表盘不需要很大的头像图片（每 3 秒刷新一次）：太大就不带
export function slimState(data) {
  if (!data || typeof data !== 'object') return data
  const out = { ...data }
  const p = out.persona
  if (p && typeof p.avatar_url === 'string' && p.avatar_url.length > 200000) out.persona = { ...p, avatar_url: '' }
  return out
}

// ---------- Cordis 服务 ----------

// 给方法打上 Gateway 认得的标记（和 @Remote 装饰器写进原型的是同一份数据）
export function markRemote(proto, methods) {
  Object.defineProperty(proto, REMOTE_METHODS_KEY, {
    configurable: true,
    value: Object.freeze({
      version: 1,
      methods: Object.freeze(methods.map((m) => Object.freeze({ method: m, invocation: Object.freeze({ kind: 'direct' }) }))),
    }),
  })
}

export function makeServiceClass(Service, hooks) {
  class DouyinHelperService extends Service {
    constructor(ctx) {
      super(ctx, SERVICE_KEY)
      // Gateway 按这个绑定找到服务（TypertRemoteService / bindTypertRemote 做的就是这件事）
      this.typertRemote = Object.freeze({ service: this, serviceKey: SERVICE_KEY, namespace: SERVICE_KEY })
    }

    async snapshot() {
      return hooks.snapshot()
    }

    async invoke(action, payload) {
      return hooks.invoke(action, payload)
    }

    async call(method, args) {
      return hooks.call(method, args)
    }
  }
  markRemote(DouyinHelperService.prototype, ['snapshot', 'invoke', 'call'])
  return DouyinHelperService
}

// 找 Cordis 的 Service 基类：优先用 DeepSeek 自己正在用的那一份（顺着已有服务的原型链找，保证是同一份 Cordis），
// 找不到再按包名导入
export function serviceBaseFrom(ctx) {
  for (const key of ['typertGateway', 'settings', 'loader', 'timer']) {
    let obj
    try { obj = typeof ctx?.get === 'function' ? ctx.get(key) : ctx?.[key] } catch { obj = undefined }
    let p = obj && typeof obj === 'object' ? Object.getPrototypeOf(obj) : null
    while (p && p !== Object.prototype) {
      if (p.constructor && p.constructor.name === 'Service') return p.constructor
      p = Object.getPrototypeOf(p)
    }
  }
  return null
}

export async function loadServiceBase(ctx, importer = (n) => import(n)) {
  const own = serviceBaseFrom(ctx)
  if (own) return own
  try {
    const mod = await importer('@deepseek-ai/cordis')
    const S = mod?.Service ?? mod?.default?.Service
    if (typeof S === 'function') return S
  } catch {
    // 下面返回 null
  }
  return null
}
