#!/usr/bin/env node
// 生成 lib/client.js（DeepSeek 设置页里“AI也要刷抖音”那一页，浏览器半边）：
//   src/client/settings.js   设置页本身（手写）
//   web/index.html + web/css/styles.css + web/js/app.js + web/assets/mascot.svg
//                            完整控制面板（和单独的控制面板窗口是同一份），打包进去，在 iframe 里运行
// 用法：node tools/build_client.mjs           生成
//       node tools/build_client.mjs --check   只检查 lib/client.js 是不是最新的（发布前检查用），不是就以 1 退出
// 改了 web/ 或 src/client/ 之后要重新生成一次（npm run build）。
import { createHash } from 'node:crypto'
import fs from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const MARK = '/*@@AIW_PANEL@@*/'

const read = (p) => fs.readFileSync(join(ROOT, p), 'utf8')

function replaceExactly(text, from, to, times, what) {
  const n = text.split(from).length - 1
  if (n !== times) throw new Error(`${what}：应该有 ${times} 处“${from}”，实际 ${n} 处（web/ 改了的话这里也要跟着改）`)
  return text.split(from).join(to)
}

export function buildClient() {
  const settings = read('src/client/settings.js')
  if (settings.split(MARK).length !== 2) throw new Error(`src/client/settings.js 里要有且只有一处 ${MARK}`)
  const html = read('web/index.html')
  const css = read('web/css/styles.css')
  let app = read('web/js/app.js')
  const svg = fs.readFileSync(join(ROOT, 'web/assets/mascot.svg'))

  const body = /<body[^>]*>([\s\S]*?)<\/body>/i.exec(html)
  if (!body) throw new Error('web/index.html 里没找到 <body>')
  const bodyHtml = body[1].replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '').trim()
  const theme = /<html[^>]*data-theme="([^"]*)"/i.exec(html)?.[1] || 'pink'
  // 卡通字体不跟着打包（1.5 MB）：面板打开后插件再单独给（见 settings.js 的 loadPanelFont），没有就用系统字体
  const panelCss = css.replace(/src:\s*local\("ZCOOL KuaiLe"\),\s*url\([^)]*\)\s*format\("truetype"\);/, 'src: local("ZCOOL KuaiLe");')
  if (panelCss === css) throw new Error('web/css/styles.css 里的卡通字体写法变了：改一下 tools/build_client.mjs')
  // 吉祥物图片：iframe 里没有相对路径可用，换成内嵌的图片
  app = replaceExactly(app, 'src="assets/mascot.svg"', 'src="${PANEL_MASCOT}"', 1, 'web/js/app.js（弹窗里的吉祥物）')
  app = replaceExactly(app, '"assets/mascot.svg"', 'PANEL_MASCOT', 1, 'web/js/app.js（默认头像）')
  if (!app.trimStart().startsWith('"use strict";')) throw new Error('web/js/app.js 第一行应该是 "use strict";')

  const doc = `<!doctype html><html lang="zh-CN" data-theme="${theme}" class="aiw-in-dsh"><head><meta charset="utf-8">` +
    `<style>${panelCss}</style></head><body>${bodyHtml}</body></html>`
  const hash = createHash('sha1').update(settings).update(html).update(css).update(app).update(svg).digest('hex').slice(0, 12)
  const generated = [
    `// ↓↓↓ 由 tools/build_client.mjs 从 web/ 生成（${hash}），别直接改这一段：改 web/ 以后运行 npm run build ↓↓↓`,
    `const PANEL_SOURCE_HASH = ${JSON.stringify(hash)};`,
    `const PANEL_MASCOT = ${JSON.stringify('data:image/svg+xml;base64,' + svg.toString('base64'))};`,
    `const PANEL_DOC = ${JSON.stringify(doc)};`,
    '// 完整控制面板的界面代码（web/js/app.js 原样放进来）：在 iframe 的 window / document 上运行，',
    '// 定时器换成能统一停掉的（关掉设置页时停掉所有刷新）',
    'function runPanel(window, document, setTimeout, setInterval, clearTimeout, clearInterval) {',
    app.trim(),
    '}',
    '// ↑↑↑ 生成的部分到这里 ↑↑↑',
  ].join('\n')
  return { text: settings.replace(MARK, () => generated), hash }
}

const isMain = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)
if (isMain) {
  const out = join(ROOT, 'lib', 'client.js')
  const { text, hash } = buildClient()
  if (process.argv.includes('--check')) {
    const cur = fs.existsSync(out) ? fs.readFileSync(out, 'utf8') : ''
    if (cur !== text) {
      process.stdout.write('lib/client.js 不是最新的：运行 npm run build 重新生成\n')
      process.exit(1)
    }
    process.stdout.write(`lib/client.js 是最新的（${hash}）\n`)
  } else {
    fs.mkdirSync(dirname(out), { recursive: true })
    fs.writeFileSync(out, text, 'utf8')
    process.stdout.write(`生成了 lib/client.js（${(text.length / 1024).toFixed(0)} KB，${hash}）\n`)
  }
}
