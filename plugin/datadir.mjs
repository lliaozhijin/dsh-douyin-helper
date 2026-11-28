// 桌宠的数据（记忆数据库 app.db、抖音登录状态、草稿、日报……）放在哪个文件夹，以及怎么搬家。
//
// 数据文件夹按这个顺序定：
//   1. 插件配置里的 dataDir（写在 profile 的 cordis.patch.yml 里，给高级用户；这时设置页不能改）
//   2. 设置页“运行环境 → 数据存放位置”选的文件夹：记在 <运行环境文件夹>\data-location.json
//   3. 默认：<运行环境文件夹>\data
//
// 搬家：先让软件正常退出，整个文件夹复制过去、核对大小，再改 data-location.json、用新位置重新启动；
// 旧文件夹按用户的选择删掉或留着。复制中出错：删掉复制了一半的东西，还用原来的位置。
import fs from 'node:fs'
import path from 'node:path'
import { randomBytes } from 'node:crypto'

export const POINTER_FILE = 'data-location.json'
export const DATA_MARK = '.aiw-data'
export const SUBFOLDER = 'aiWannaTikTok-data'
// 不用搬的临时文件（软件 / 剪映服务运行时才有意义）
const SKIP_TOP = new Set(['control.json', 'dsh-stop.flag', 'jianying.lock', 'jianying.stop', 'jianying.pause', '.write_test'])
// 浏览器运行时的锁文件（任何一层）
const SKIP_ANY = new Set(['SingletonLock', 'SingletonCookie', 'SingletonSocket', 'lockfile', 'LOCK'])
const SPARE = 200 * 1024 * 1024

const WIN = process.platform === 'win32'

export function norm(p) {
  let s = path.resolve(String(p))
  const root = path.parse(s).root
  while (s.length > root.length && /[\\/]$/.test(s)) s = s.slice(0, -1)
  return WIN ? s.toLowerCase() : s
}

export function samePath(a, b) {
  return norm(a) === norm(b)
}

// child 在 parent 里面（或就是它）
export function isInside(child, parent) {
  const c = norm(child)
  const p = norm(parent)
  if (c === p) return true
  const sep = p.endsWith(path.sep) ? '' : path.sep
  return c.startsWith(p + sep)
}

export function readPointer(home) {
  try {
    const j = JSON.parse(fs.readFileSync(path.join(home, POINTER_FILE), 'utf8'))
    return j && typeof j.dir === 'string' && j.dir.trim() ? j.dir.trim() : ''
  } catch {
    return ''
  }
}

export function writePointer(home, dir, extra = {}) {
  const file = path.join(home, POINTER_FILE)
  fs.mkdirSync(home, { recursive: true })
  const tmp = `${file}.${randomBytes(4).toString('hex')}.tmp`
  fs.writeFileSync(tmp, JSON.stringify({ dir, at: new Date().toISOString(), ...extra }, null, 2), 'utf8')
  fs.renameSync(tmp, file)
}

export function clearPointer(home) {
  fs.rmSync(path.join(home, POINTER_FILE), { force: true })
}

export function defaultDataDir(home) {
  return path.join(home, 'data')
}

// { dir, source: 'config' | 'custom' | 'default' }
export function resolveDataDir(home, config = {}) {
  if (config && typeof config.dataDir === 'string' && config.dataDir.trim()) return { dir: path.resolve(config.dataDir.trim()), source: 'config' }
  const p = readPointer(home)
  if (p) return { dir: path.resolve(p), source: 'custom' }
  return { dir: defaultDataDir(home), source: 'default' }
}

export function hasData(dir) {
  return fs.existsSync(path.join(dir, 'app.db')) || fs.existsSync(path.join(dir, DATA_MARK))
}

export function markData(dir) {
  try { fs.writeFileSync(path.join(dir, DATA_MARK), 'AI也要刷抖音的数据文件夹（记忆、登录状态、草稿）。别删这个文件。\n', 'utf8') } catch { /* 写不了标记不影响使用 */ }
}

// 设置页选的数据文件夹不见了（移动硬盘没插、被删了）：不能悄悄新建一个空的，不然看起来像是记忆全丢了
export function missingReason(dir, source) {
  if (source !== 'custom' || hasData(dir)) return ''
  const root = path.parse(dir).root
  if (root && !fs.existsSync(root)) return `找不到 ${root} 盘（移动硬盘、U 盘没插上？）`
  return fs.existsSync(dir) ? '这个文件夹里没有她的数据了' : '这个文件夹不见了（被删除或改名了？）'
}

function isEmptyDir(dir) {
  try { return fs.readdirSync(dir).length === 0 } catch { return true }
}

function skipped(rel) {
  const parts = rel.split(/[\\/]/)
  return (parts.length === 1 && SKIP_TOP.has(parts[0])) || SKIP_ANY.has(parts[parts.length - 1])
}

// 列出要搬的文件：[{ rel, size }]，以及空文件夹
export async function listTree(dir) {
  const files = []
  const dirs = []
  const walk = async (abs, rel) => {
    let ents
    try { ents = await fs.promises.readdir(abs, { withFileTypes: true }) } catch (e) {
      if (e.code === 'ENOENT') return
      throw e
    }
    if (rel && ents.length === 0) dirs.push(rel)
    for (const e of ents) {
      const r = rel ? path.join(rel, e.name) : e.name
      if (skipped(r)) continue
      const a = path.join(abs, e.name)
      if (e.isDirectory()) await walk(a, r)
      else if (e.isFile()) {
        const st = await fs.promises.stat(a)
        files.push({ rel: r, size: st.size })
      }
      // 链接之类的跳过：数据文件夹里不该有
    }
  }
  await walk(dir, '')
  return { files, dirs, bytes: files.reduce((s, f) => s + f.size, 0) }
}

// 那个位置（或它最近的已存在的上级）还剩多少空间；查不到返回 null
export async function freeBytes(dir) {
  let d = path.resolve(dir)
  while (!fs.existsSync(d)) {
    const up = path.dirname(d)
    if (up === d) return null
    d = up
  }
  try {
    if (typeof fs.promises.statfs !== 'function') return null
    const s = await fs.promises.statfs(d)
    return Number(s.bavail) * Number(s.bsize)
  } catch {
    return null
  }
}

function probeWritable(dir) {
  // 记下要新建的最上面那一层，试完删掉，不留空文件夹
  let first = null
  let d = path.resolve(dir)
  while (!fs.existsSync(d)) {
    first = d
    const up = path.dirname(d)
    if (up === d) break
    d = up
  }
  try {
    fs.mkdirSync(dir, { recursive: true })
    const f = path.join(dir, `.aiw-probe-${randomBytes(4).toString('hex')}`)
    fs.writeFileSync(f, 'ok')
    fs.rmSync(f, { force: true })
    return ''
  } catch (e) {
    return e.code === 'EACCES' || e.code === 'EPERM' ? '没有写入权限' : e.message
  } finally {
    if (first) { try { fs.rmSync(first, { recursive: true, force: true }) } catch { /* 删不掉就算了 */ } }
  }
}

export function fmtBytes(n) {
  if (n === null || n === undefined) return '未知'
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`
  if (n < 1024 ** 3) return `${(n / 1024 / 1024).toFixed(n < 100 * 1024 * 1024 ? 1 : 0)} MB`
  return `${(n / 1024 ** 3).toFixed(1)} GB`
}

// 检查用户选的文件夹能不能放数据。返回
//   { ok: false, error }  或
//   { ok: true, dir（真正要用的文件夹）, existing（那里已经有她的数据）, needBytes, freeBytes, warnings, canMove, canSwitch }
export async function checkTarget(input, { L, current, currentMissing = false, forbidden = [], env = process.env }) {
  let raw = String(input ?? '').trim().replace(/^"(.*)"$/, '$1').trim()
  if (!raw) return { ok: false, error: '先选一个文件夹' }
  if (/^[\\/]{2}/.test(raw)) return { ok: false, error: '不支持网络上的共享文件夹（\\\\ 开头的）：数据库放在网络上容易坏，选本机的文件夹' }
  if (!path.isAbsolute(raw) || (WIN && !/^[a-zA-Z]:[\\/]/.test(raw))) return { ok: false, error: '请填完整的路径，比如 D:\\桌宠数据' }
  let dir = path.resolve(raw)
  const root = path.parse(dir).root
  if (!fs.existsSync(root)) return { ok: false, error: `找不到 ${root} 盘` }
  if (samePath(dir, current)) return { ok: false, error: '就是现在用的文件夹' }
  if (isInside(dir, current)) return { ok: false, error: '不能放在现在的数据文件夹里面' }
  for (const f of forbidden.filter(Boolean)) {
    if (isInside(dir, f)) return { ok: false, error: '这个文件夹插件更新、重装时会被清掉，换一个' }
  }
  const sys = [env.SystemRoot || env.windir, env.ProgramFiles, env['ProgramFiles(x86)'], env.ProgramW6432].filter(Boolean)
  for (const f of sys) {
    if (isInside(dir, f)) return { ok: false, error: '系统文件夹不能放数据，换一个' }
  }
  let sub = false
  if (samePath(dir, root)) { dir = path.join(dir, SUBFOLDER); sub = true }   // 选了整个盘：放到盘里的一个文件夹
  let existing = hasData(dir)
  if (!existing && !sub && fs.existsSync(dir) && !isEmptyDir(dir)) {
    // 选的是一个已经有别的东西的文件夹：在里面建一个专门的文件夹
    dir = path.join(dir, SUBFOLDER)
    sub = true
    existing = hasData(dir)
  }
  if (sub && samePath(dir, current)) return { ok: false, error: '就是现在用的文件夹' }
  if (!existing && fs.existsSync(dir) && !isEmptyDir(dir)) return { ok: false, error: `${dir} 里已经有别的文件了，换一个空文件夹` }
  if (fs.existsSync(dir) && !fs.statSync(dir).isDirectory()) return { ok: false, error: '这是一个文件，不是文件夹' }
  const werr = probeWritable(dir)
  if (werr) return { ok: false, error: `这个文件夹写不进去：${werr}` }
  const warnings = []
  const cloud = [env.OneDrive, env.OneDriveConsumer, env.OneDriveCommercial].filter(Boolean)
  if (cloud.some((c) => isInside(dir, c)) || /[\\/]OneDrive( - [^\\/]*)?([\\/]|$)/i.test(dir)) {
    warnings.push('这个文件夹在 OneDrive 里：同步时可能锁住记忆数据库，最好换一个不同步的文件夹')
  }
  const canMove = !existing && !currentMissing
  const canSwitch = existing || currentMissing
  let needBytes = 0
  if (canMove) needBytes = (await listTree(current)).bytes
  const free = await freeBytes(dir)
  if (canMove && free !== null && free < needBytes + SPARE) {
    return { ok: false, error: `空间不够：要 ${fmtBytes(needBytes + SPARE)}，那里只剩 ${fmtBytes(free)}` }
  }
  return { ok: true, dir, existing, needBytes, freeBytes: free, warnings, canMove, canSwitch }
}

// 复制整个数据文件夹。onProgress(已复制字节, 总字节, 当前文件)。返回 { files, bytes }
export async function copyTree(src, dst, { onProgress = () => {}, signal, retries = 5, retryMs = 1000 } = {}) {
  const { files, dirs, bytes } = await listTree(src)
  fs.mkdirSync(dst, { recursive: true })
  for (const d of dirs) fs.mkdirSync(path.join(dst, d), { recursive: true })
  let done = 0
  let last = 0
  for (const f of files) {
    if (signal?.aborted) throw Object.assign(new Error('取消了'), { name: 'AbortError' })
    const to = path.join(dst, f.rel)
    fs.mkdirSync(path.dirname(to), { recursive: true })
    let gone = false
    for (let attempt = 0; ; attempt += 1) {
      try {
        await fs.promises.copyFile(path.join(src, f.rel), to)
        break
      } catch (e) {
        if (e.code === 'ENOENT') { gone = true; break }          // 复制的时候刚好被删了（临时文件）
        if (e.code === 'EBUSY' || e.code === 'EPERM' || e.code === 'EACCES') {
          // 浏览器的子进程可能晚一两秒才退：等一等再试
          if (attempt < retries) { await new Promise((r) => setTimeout(r, retryMs)); continue }
          throw new Error(`文件被占用，复制不了：${f.rel}（她的浏览器或剪映服务可能还开着，过一会儿再试）`)
        }
        if (e.code === 'ENOSPC') throw new Error('新位置的空间不够了')
        throw new Error(`复制 ${f.rel} 失败：${e.message}`)
      }
    }
    if (gone) continue
    done += f.size
    const now = Date.now()
    if (now - last > 250) { last = now; onProgress(done, bytes, f.rel) }
  }
  onProgress(done, bytes, '')
  // 核对：每个文件都在、大小一样（对不上的再复制一次：比如剪映服务刚好又写了一行日志）
  for (const f of files) {
    const from = path.join(src, f.rel)
    const to = path.join(dst, f.rel)
    const size = (p) => { try { return fs.statSync(p).size } catch { return -1 } }
    if (size(to) === f.size) continue
    if (!fs.existsSync(from)) continue
    try { await fs.promises.copyFile(from, to) } catch { /* 下面报错 */ }
    if (size(to) !== size(from)) throw new Error(`核对时发现 ${f.rel} 没复制完整`)
  }
  return { files: files.length, bytes }
}

// 删掉一个数据文件夹里的东西（搬完以后删旧的）；返回没删掉的条目。keepDir：文件夹本身留着
export async function removeTree(dir, { keepDir = false } = {}) {
  const left = []
  let ents = []
  try { ents = await fs.promises.readdir(dir) } catch { return left }
  for (const name of ents) {
    try {
      await fs.promises.rm(path.join(dir, name), { recursive: true, force: true, maxRetries: 3, retryDelay: 300 })
    } catch {
      left.push(name)
    }
  }
  if (!left.length && !keepDir) { try { await fs.promises.rmdir(dir) } catch { /* 留个空文件夹也没关系 */ } }
  return left
}
