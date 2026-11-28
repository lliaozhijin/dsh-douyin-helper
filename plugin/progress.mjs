// 第一次准备运行环境时的小窗口：只有真要下载 / 安装的时候才弹出来，平常启动不出现。
// 窗口本身是 plugin/progress.ps1（Windows 自带的 PowerShell 画的），它只读 setup\status.json 里的文字。
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
export const TITLE = 'AI也要刷抖音 · 准备运行环境'
export const HINT = '只有第一次（或插件更新了依赖时）需要。可以先用 DeepSeek，弄好了她会自己出来。'

export class Progress {
  constructor(statusFile, { parentPid = process.pid, spawnFn = spawn, script = join(here, 'progress.ps1') } = {}) {
    this.file = statusFile
    this.parentPid = parentPid
    this.spawnFn = spawnFn
    this.script = script
    this.child = null
    this.closed = false
    this.state = { title: TITLE, text: '', hint: HINT, percent: null, state: 'work', button: '知道了' }
  }

  write() {
    try {
      fs.mkdirSync(dirname(this.file), { recursive: true })
      const tmp = `${this.file}.${process.pid}.tmp`
      fs.writeFileSync(tmp, JSON.stringify(this.state), 'utf8')
      try { fs.renameSync(tmp, this.file) } catch { fs.writeFileSync(this.file, JSON.stringify(this.state), 'utf8'); fs.rmSync(tmp, { force: true }) }
    } catch {
      // 写不了状态：窗口不更新而已
    }
  }

  open() {
    if (this.child || this.closed || process.platform !== 'win32' && this.spawnFn === spawn) return
    try {
      // detached：PowerShell 不带控制台运行（不闪黑框）；不加 windowsHide，否则小窗口本身也会被藏起来。
      // 窗口自己盯着 DeepSeek 的进程，DeepSeek 退出它就关。
      this.child = this.spawnFn('powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-STA',
        '-WindowStyle', 'Hidden', '-File', this.script, '-Status', this.file, '-Parent', String(this.parentPid)],
      { windowsHide: false, stdio: 'ignore', detached: true })
      this.child.on?.('error', () => { this.child = null })
      this.child.on?.('exit', () => { this.child = null })
      this.child.unref?.()
    } catch {
      this.child = null       // 窗口弹不出来不影响安装
    }
  }

  update(s = {}) {
    if (this.closed) return
    const { show, ...rest } = s
    Object.assign(this.state, rest)
    this.write()
    if (show) this.open()
  }

  done() {
    if (this.closed) return
    this.state.state = 'done'
    this.write()
    this.closed = true
    const c = this.child
    setTimeout(() => {
      try { c?.kill?.() } catch { /* 已经关了 */ }
      try { fs.rmSync(this.file, { force: true }) } catch { /* 无所谓 */ }
    }, 3000).unref?.()
  }

  // 出错：窗口开着就把原因显示出来（开着按钮让人关掉）；没开窗口（平常启动时出错）也弹出来说一声
  fail(text, hint = '') {
    if (this.closed) return
    Object.assign(this.state, { state: 'error', text, hint, percent: null })
    this.write()
    this.open()
    this.closed = true
  }

  close() {
    this.closed = true
    try { this.child?.kill?.() } catch { /* 已经关了 */ }
    this.child = null
  }
}
