// 检查 npm 上有没有新版本（设置页“运行环境 → 插件版本”和仪表盘上的“有新版本”提示用）。
//
// 只读：同时问 npmmirror（国内快）和 npm 官方源，取两边最新的那个（镜像可能还没同步到）。
// 真正的更新不在这里做：设置页直接调 DeepSeek 自己的插件管理（pluginManager.updateBundle），
// 和 DeepSeek 插件页上的“更新”是同一套，下载、替换、失败时装回原版本都由它负责。
export const REGISTRIES = ['https://registry.npmmirror.com/', 'https://registry.npmjs.org/']
export const CHECK_DELAY_MS = 20 * 1000          // 启动后多久第一次检查
export const CHECK_EVERY_MS = 12 * 60 * 60 * 1000 // 之后每 12 小时查一次
export const FETCH_TIMEOUT_MS = 10 * 1000
export const MATURE_MS = 24 * 60 * 60 * 1000      // pnpm 11 默认要新版本发布满 24 小时才装（minimumReleaseAge）
const MAX_NOTES = 12
const MAX_NOTE_CHARS = 200

// 解析 1.2.3 / 1.2.3-rc.1；认不出来返回 null
export function parseVersion(v) {
  const m = /^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/.exec(String(v ?? '').trim())
  if (!m) return null
  return { nums: [Number(m[1]), Number(m[2]), Number(m[3])], pre: m[4] ? m[4].split('.') : [] }
}

// a > b 返回正数，a < b 返回负数，一样返回 0（按 semver 的规则比预发布标记）
export function compareVersions(a, b) {
  const x = parseVersion(a)
  const y = parseVersion(b)
  if (!x || !y) return 0
  for (let i = 0; i < 3; i += 1) if (x.nums[i] !== y.nums[i]) return x.nums[i] - y.nums[i]
  if (!x.pre.length || !y.pre.length) return y.pre.length - x.pre.length   // 没有预发布标记的更大
  for (let i = 0; i < Math.max(x.pre.length, y.pre.length); i += 1) {
    const p = x.pre[i]
    const q = y.pre[i]
    if (p === undefined) return -1
    if (q === undefined) return 1
    const pn = /^\d+$/.test(p)
    const qn = /^\d+$/.test(q)
    if (pn && qn && Number(p) !== Number(q)) return Number(p) - Number(q)
    if (pn !== qn) return pn ? -1 : 1
    if (p !== q) return p < q ? -1 : 1
  }
  return 0
}

export function packumentUrl(registry, name) {
  const base = registry.endsWith('/') ? registry : `${registry}/`
  return base + String(name).replace('/', '%2f')
}

// 版本说明：package.json 里的 aiwReleaseNotes（字符串数组），只留一点点，防止奇怪的内容撑爆页面
export function releaseNotes(manifest) {
  const raw = manifest && Array.isArray(manifest.aiwReleaseNotes) ? manifest.aiwReleaseNotes : []
  return raw.filter((s) => typeof s === 'string' && s.trim()).slice(0, MAX_NOTES)
    .map((s) => (s.length > MAX_NOTE_CHARS ? `${s.slice(0, MAX_NOTE_CHARS - 1)}…` : s.trim()))
}

async function askRegistry(registry, name, { fetchFn, timeoutMs, signal }) {
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), timeoutMs)
  const stop = () => ctl.abort()
  signal?.addEventListener?.('abort', stop, { once: true })
  try {
    const res = await fetchFn(packumentUrl(registry, name), { headers: { accept: 'application/json' }, signal: ctl.signal })
    if (res.status === 404) return { registry, problem: 'not-published' }
    if (!res.ok) return { registry, problem: 'http', reason: `HTTP ${res.status}` }
    const doc = await res.json()
    const latest = doc?.['dist-tags']?.latest
    if (!parseVersion(latest)) return { registry, problem: 'bad-answer', reason: '没有 latest 版本' }
    return {
      registry,
      latest,
      publishedAt: typeof doc?.time?.[latest] === 'string' ? doc.time[latest] : '',
      notes: releaseNotes(doc?.versions?.[latest]),
      deprecated: typeof doc?.versions?.[latest]?.deprecated === 'string' ? doc.versions[latest].deprecated : '',
    }
  } catch (e) {
    return { registry, problem: 'network', reason: ctl.signal.aborted && !signal?.aborted ? '超时' : String(e?.message || e) }
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener?.('abort', stop)
  }
}

// 问一遍：返回 { ok, latest, publishedAt, notes, registry, newer, mature, attempts } 或 { ok: false, problem, error, attempts }
export async function checkLatest(name, current, { fetchFn = globalThis.fetch, registries = REGISTRIES, timeoutMs = FETCH_TIMEOUT_MS, signal, now = Date.now() } = {}) {
  if (typeof fetchFn !== 'function') return { ok: false, problem: 'network', error: '这个环境不能联网检查', attempts: [] }
  const answers = await Promise.all(registries.map((r) => askRegistry(r, name, { fetchFn, timeoutMs, signal })))
  const attempts = answers.map((a) => ({ registry: a.registry, ...(a.problem ? { problem: a.problem, reason: a.reason || '' } : { latest: a.latest }) }))
  const good = answers.filter((a) => !a.problem)
  if (!good.length) {
    const unpublished = answers.every((a) => a.problem === 'not-published')
    return {
      ok: false,
      problem: unpublished ? 'not-published' : 'network',
      error: unpublished ? '还没有发布到 npm' : `连不上 npm：${answers.map((a) => a.reason || a.problem).join('；')}`,
      attempts,
    }
  }
  good.sort((a, b) => compareVersions(b.latest, a.latest))
  const best = good[0]
  const published = Date.parse(best.publishedAt)
  return {
    ok: true,
    latest: best.latest,
    publishedAt: best.publishedAt,
    notes: best.notes,
    deprecated: best.deprecated,
    registry: best.registry,
    newer: compareVersions(best.latest, current) > 0,
    // 发布不满 24 小时：DeepSeek 用的 pnpm 默认先不装，要等到这个时间以后
    matureAt: Number.isFinite(published) && now - published < MATURE_MS ? new Date(published + MATURE_MS).toISOString() : '',
    attempts,
  }
}
