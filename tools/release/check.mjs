#!/usr/bin/env node
// 发布到 npm 之前的检查。npm publish 会先自动跑它（package.json 的 prepublishOnly），也可以手动：
//   npm run release:check            全部检查（含 Node 测试、npm 上有没有这个版本号）
//   node tools/release/check.mjs --no-test --offline
// 改了 web/（控制面板界面）或 src/client/（设置页）以后先 npm run build 重新生成 lib/client.js。
// 有问题就打印出来并以 1 退出，npm publish 会因此停下，什么都不会发布。
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { buildClient } from '../build_client.mjs'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const args = new Set(process.argv.slice(2))
const problems = []
const warnings = []
const say = (s) => process.stdout.write(`${s}\n`)

const pkg = JSON.parse(fs.readFileSync(join(ROOT, 'package.json'), 'utf8'))
const SEMVER = /^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$/

// 1. package.json
if (!pkg.name) problems.push('package.json 没有 name')
if (!SEMVER.test(pkg.version || '')) problems.push(`版本号 ${pkg.version} 不是 x.y.z 格式`)
if (pkg.private) problems.push('package.json 里有 "private": true，npm 不让发布')
if (pkg.publishConfig?.access !== 'public') warnings.push('publishConfig.access 不是 public：带 scope 的包名默认是私有的')
const patch = pkg.dsh?.bundle?.patch
if (!patch || !fs.existsSync(join(ROOT, patch))) problems.push('dsh.bundle.patch 指的文件不存在：DeepSeek 认不出这是插件')
for (const [k, v] of Object.entries(pkg.exports || {})) {
  if (typeof v === 'string' && !fs.existsSync(join(ROOT, v))) problems.push(`exports["${k}"] 指的 ${v} 不存在`)
}
for (const s of ['preinstall', 'install', 'postinstall', 'prepare']) {
  if (pkg.scripts?.[s]) problems.push(`scripts.${s}：DeepSeek（pnpm 11）默认不运行安装脚本，装的时候会卡住，去掉它`)
}
if (pkg.license !== 'MIT' || !fs.existsSync(join(ROOT, 'LICENSE'))) problems.push('package.json 的 license 不是 MIT，或者根目录没有 LICENSE 文件')
else if (!/MIT License/.test(fs.readFileSync(join(ROOT, 'LICENSE'), 'utf8'))) problems.push('LICENSE 文件里不是 MIT 许可证')
if (!fs.existsSync(join(ROOT, 'LICENSE-ASSETS.md'))) problems.push('没有 LICENSE-ASSETS.md：桌宠形象不适用 MIT 的说明不见了')
if (!Array.isArray(pkg.aiwReleaseNotes) || !pkg.aiwReleaseNotes.length) warnings.push('aiwReleaseNotes 是空的：设置页的“有新版本”下面不会显示这次更新了什么')

// 2. cordis.patch.yml 里那一行的 name 必须就是包名
if (patch && fs.existsSync(join(ROOT, patch))) {
  const yml = fs.readFileSync(join(ROOT, patch), 'utf8')
  const names = [...yml.matchAll(/^\s*name:\s*['"]?([^'"\s#]+)/gm)].map((m) => m[1])
  if (!names.includes(pkg.name)) problems.push(`${patch} 里没有 name: ${pkg.name}（改了包名要一起改这里）`)
}

// 设置页（lib/client.js）登记的模块 id 和它认的包名也得是这个包名
{
  const client = fs.readFileSync(join(ROOT, 'lib', 'client.js'), 'utf8')
  if (!client.startsWith(`window.__ModuleLoader__.load({id:\`${pkg.name}\``)) problems.push(`lib/client.js 开头登记的模块 id 不是 ${pkg.name}`)
  if (!client.includes(`const PKG_NAME = "${pkg.name}"`)) problems.push(`lib/client.js 里的 PKG_NAME 不是 ${pkg.name}`)
  // 设置页里的完整控制面板是从 web/ 生成进 lib/client.js 的：改了 web/ 或 src/client/ 没重新生成，用户看到的就是旧界面
  try {
    if (buildClient().text !== client) problems.push('lib/client.js 不是最新的：改了 web/ 或 src/client/ 以后要运行 npm run build')
  } catch (e) {
    problems.push(`生成设置页（lib/client.js）失败：${e.message}`)
  }
}

// 3. README 的更新记录里写了这个版本
const mm = /^(\d+\.\d+)/.exec(pkg.version || '')?.[1]
if (mm && !fs.readFileSync(join(ROOT, 'README.md'), 'utf8').includes(`dsh-douyin-helper ${mm}`)) {
  warnings.push(`README 的更新记录里没找到“dsh-douyin-helper ${mm}”`)
}

// 4. 语法
const scripts = ['index.mjs', 'lib/client.js', ...fs.readdirSync(join(ROOT, 'plugin')).filter((f) => f.endsWith('.mjs')).map((f) => `plugin/${f}`)]
for (const f of scripts) {
  const r = spawnSync(process.execPath, ['--check', join(ROOT, f)], { encoding: 'utf8' })
  if (r.status !== 0) problems.push(`${f} 有语法错误：${(r.stderr || '').trim().split('\n').slice(0, 4).join(' ')}`)
}

// 5. Node 测试
if (!args.has('--no-test')) {
  const dir = join(ROOT, 'tests', 'node')
  const files = fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith('.test.mjs')).map((f) => join(dir, f)) : []
  if (files.length) {
    say(`运行 ${files.length} 个 Node 测试文件…`)
    const r = spawnSync(process.execPath, ['--test', ...files], { encoding: 'utf8', cwd: ROOT })
    const sum = (r.stdout || '').split('\n').filter((l) => /^# (pass|fail)/.test(l)).join('，')
    if (r.status !== 0) problems.push(`Node 测试没通过（${sum}）：运行 node --test tests/node/*.test.mjs 看详情`)
    else say(`  ${sum}`)
  }
}

// 6. 要发布的文件
function npmPack() {
  const cli = process.env.npm_execpath
  const r = cli && /\.(c?js|mjs)$/.test(cli)
    ? spawnSync(process.execPath, [cli, 'pack', '--dry-run', '--json', '--ignore-scripts'], { encoding: 'utf8', cwd: ROOT })
    : spawnSync('npm', ['pack', '--dry-run', '--json', '--ignore-scripts'], { encoding: 'utf8', cwd: ROOT, shell: process.platform === 'win32' })
  if (r.status !== 0) return null
  try { return JSON.parse(r.stdout.slice(r.stdout.indexOf('[')))[0] } catch { return null }
}
const packed = npmPack()
if (!packed) warnings.push('npm pack --dry-run 没跑起来，没检查要发布的文件')
else {
  const paths = packed.files.map((f) => f.path.replace(/\\/g, '/'))
  const need = ['package.json', 'LICENSE', 'LICENSE-ASSETS.md', 'app/pet/sprites/LICENSE.md', 'index.mjs', 'lib/client.js', 'cordis.patch.yml', 'plugin/runtime.mjs', 'plugin/update.mjs', 'app/main.py', 'requirements.txt', 'run.py', 'web/index.html', 'app/pet/sprites/manifest.json']
  // 桌宠图片：发布压缩包（小视频），不发布原来的大精灵图（装好后插件自己解开，见 app/pet/unpack.py）
  const pack = JSON.parse(fs.readFileSync(join(ROOT, 'app', 'pet', 'sprites', 'packed', 'packed.json'), 'utf8'))
  need.push('app/pet/sprites/packed/packed.json', 'app/pet/unpack.py', ...Object.values(pack.actions).map((a) => `app/pet/sprites/packed/${a.file}`))
  for (const n of need) if (!paths.includes(n)) problems.push(`要发布的文件里少了 ${n}`)
  const sheets = paths.filter((p) => /^app\/pet\/sprites\/[^/]+\.webp$/i.test(p))
  if (sheets.length) problems.push(`原来的大精灵图不该发布（发布 packed/ 里的压缩包就行）：${sheets.join('、')}`)
  const bad = paths.filter((p) => /(^|\/)(__pycache__|\.git|node_modules|data|logs)\/|\.pyc$|(^|\/)\.env|credentials|\.credentials|cookies?\.json$|app\.db$/i.test(p))
  if (bad.length) problems.push(`这些文件不该发布：${bad.slice(0, 8).join('、')}`)
  const mb = (n) => (n / 1024 / 1024).toFixed(1)
  if (packed.size > 60 * 1024 * 1024) problems.push(`包太大了（压缩后 ${mb(packed.size)} MB）`)
  say(`要发布 ${packed.entryCount} 个文件，压缩后 ${mb(packed.size)} MB（解开 ${mb(packed.unpackedSize)} MB）`)
}

// 7. npm 上有没有这个版本号了
if (!args.has('--offline')) {
  try {
    const ctl = new AbortController()
    const timer = setTimeout(() => ctl.abort(), 8000)
    const res = await fetch(`https://registry.npmjs.org/${pkg.name.replace('/', '%2f')}`, { headers: { accept: 'application/json' }, signal: ctl.signal })
    clearTimeout(timer)
    if (res.status === 200) {
      const doc = await res.json()
      if (doc.versions?.[pkg.version]) problems.push(`${pkg.version} 已经发布过了：先改 package.json 的 version（npm version patch / minor）`)
      const latest = doc['dist-tags']?.latest
      if (latest && cmp(pkg.version, latest) <= 0 && !doc.versions?.[pkg.version]) warnings.push(`npm 上最新的是 ${latest}，比 ${pkg.version} 还新：用户的“一键更新”不会把版本往回装`)
    } else if (res.status === 404) {
      say(`npm 上还没有 ${pkg.name}：这是第一次发布`)
    } else {
      warnings.push(`问 npm 有没有这个版本时得到 HTTP ${res.status}`)
    }
  } catch (e) {
    warnings.push(`连不上 npm，没检查版本号有没有发布过（${e.message}）`)
  }
}

function cmp(a, b) {
  const x = SEMVER.exec(a)
  const y = SEMVER.exec(b)
  if (!x || !y) return 0
  for (let i = 1; i <= 3; i += 1) if (Number(x[i]) !== Number(y[i])) return Number(x[i]) - Number(y[i])
  return 0
}

for (const w of warnings) say(`提醒：${w}`)
if (problems.length) {
  for (const p of problems) say(`问题：${p}`)
  say(`\n有 ${problems.length} 个问题，没有发布。`)
  process.exit(1)
}
say(`\n${pkg.name}@${pkg.version} 可以发布了。`)
