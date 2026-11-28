// 检查新版本（plugin/update.mjs + index.mjs 的 check_update）的测试：不联网，用假的 fetch。
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import * as up from '../../plugin/update.mjs'
import { createHelper } from '../../index.mjs'

const MIRROR = 'https://registry.npmmirror.com/'
const NPM = 'https://registry.npmjs.org/'
const PKG = JSON.parse(fs.readFileSync(new URL('../../package.json', import.meta.url), 'utf8'))

function packument(latest, { time, notes } = {}) {
  return {
    name: 'dsh-douyin-helper',
    'dist-tags': { latest },
    time: { [latest]: time || '2026-11-01T00:00:00.000Z' },
    versions: { [latest]: { name: 'dsh-douyin-helper', version: latest, aiwReleaseNotes: notes || ['新功能'] } },
  }
}

// answers: { [registry]: packument | 404 | 'error' | 'hang' }
function fakeFetch(answers, calls = []) {
  return async (url, opts) => {
    calls.push({ url, opts })
    const reg = Object.keys(answers).find((r) => url.startsWith(r))
    const a = answers[reg]
    if (a === 'error') throw new Error('ECONNRESET')
    if (a === 'hang') {
      return new Promise((_, reject) => opts.signal.addEventListener('abort', () => reject(new Error('aborted'))))
    }
    if (a === 404) return { ok: false, status: 404, json: async () => ({}) }
    return { ok: true, status: 200, json: async () => a }
  }
}

test('比版本号：按 semver 规则，正式版比同号的预发布版新', () => {
  assert.ok(up.compareVersions('1.4.0', '1.3.9') > 0)
  assert.ok(up.compareVersions('1.10.0', '1.9.0') > 0)
  assert.ok(up.compareVersions('2.0.0', '10.0.0') < 0)
  assert.equal(up.compareVersions('1.3.0', '1.3.0'), 0)
  assert.ok(up.compareVersions('1.4.0', '1.4.0-rc.2') > 0)
  assert.ok(up.compareVersions('1.4.0-rc.10', '1.4.0-rc.2') > 0)
  assert.ok(up.compareVersions('1.4.0-rc.1', '1.4.0-beta.9') > 0)
  assert.ok(up.compareVersions('1.4.0-alpha', '1.4.0-alpha.1') < 0)
  assert.equal(up.parseVersion('不是版本'), null)
  assert.equal(up.compareVersions('坏的', '1.0.0'), 0)
})

test('registry 地址：带 scope 的包名把 / 换成 %2f；版本说明只留一点点', () => {
  assert.equal(up.packumentUrl(MIRROR, 'dsh-douyin-helper'), 'https://registry.npmmirror.com/dsh-douyin-helper')
  assert.equal(up.packumentUrl('https://r.example', '@me/pkg'), 'https://r.example/@me%2fpkg')
  const notes = up.releaseNotes({ aiwReleaseNotes: ['  a  ', 1, '', 'x'.repeat(500), ...Array(20).fill('n')] })
  assert.equal(notes[0], 'a')
  assert.ok(notes.length <= 12)
  assert.ok(notes[1].length <= 200 && notes[1].endsWith('…'))
  assert.deepEqual(up.releaseNotes({}), [])
})

test('同时问镜像和 npm 官方源，取最新的（镜像可能还没同步）', async () => {
  const calls = []
  const r = await up.checkLatest('dsh-douyin-helper', '1.3.0', {
    fetchFn: fakeFetch({ [MIRROR]: packument('1.3.0'), [NPM]: packument('1.4.0', { notes: ['一键更新'] }) }, calls),
    now: Date.parse('2026-11-28T00:00:00Z'),
  })
  assert.equal(r.ok, true)
  assert.equal(r.latest, '1.4.0')
  assert.equal(r.registry, NPM)
  assert.equal(r.newer, true)
  assert.deepEqual(r.notes, ['一键更新'])
  assert.equal(r.matureAt, '', '发布很久了')
  assert.equal(calls.length, 2)
  assert.equal(calls[0].opts.headers.accept, 'application/json')
})

test('刚发布不满 24 小时：标出什么时候以后才能装；已经是最新的不算新版本', async () => {
  const now = Date.parse('2026-11-28T10:00:00Z')
  const r = await up.checkLatest('dsh-douyin-helper', '1.3.0', {
    fetchFn: fakeFetch({ [MIRROR]: packument('1.4.0', { time: '2026-11-28T08:00:00.000Z' }), [NPM]: 404 }), now,
  })
  assert.equal(r.ok, true)
  assert.equal(r.matureAt, '2026-11-29T08:00:00.000Z')
  const same = await up.checkLatest('dsh-douyin-helper', '1.4.0', { fetchFn: fakeFetch({ [MIRROR]: packument('1.4.0'), [NPM]: packument('1.4.0') }) })
  assert.equal(same.newer, false)
})

test('两边都没有：还没发布；都连不上 / 超时：网络问题', async () => {
  const none = await up.checkLatest('dsh-douyin-helper', '1.3.0', { fetchFn: fakeFetch({ [MIRROR]: 404, [NPM]: 404 }) })
  assert.equal(none.ok, false)
  assert.equal(none.problem, 'not-published')
  const net = await up.checkLatest('dsh-douyin-helper', '1.3.0', { fetchFn: fakeFetch({ [MIRROR]: 'error', [NPM]: 'hang' }), timeoutMs: 30 })
  assert.equal(net.ok, false)
  assert.equal(net.problem, 'network')
  assert.match(net.error, /超时/)
  assert.equal(net.attempts.length, 2)
  const one = await up.checkLatest('dsh-douyin-helper', '1.3.0', { fetchFn: fakeFetch({ [MIRROR]: 'hang', [NPM]: packument('1.3.1') }), timeoutMs: 30 })
  assert.equal(one.ok, true, '一边超时不影响另一边')
  assert.equal(one.latest, '1.3.1')
})

const quietProgress = { update() {}, done() {}, fail() {}, close() {} }

test('设置页“检查更新”：结果放进 snapshot；自动检查按时间跑，可以关掉', async () => {
  const home = fs.mkdtempSync(join(os.tmpdir(), 'aiw-up-'))
  const calls = []
  const helper = createHelper({}, { home }, {
    env: {}, progress: quietProgress,
    ensureRuntime: async () => { throw new Error('这个测试不准备运行环境') },
    fetch: fakeFetch({ [MIRROR]: packument('99.0.0', { notes: ['大更新'] }), [NPM]: 404 }, calls),
    updateDelayMs: 20,
  })
  const before = await helper.snapshot()
  assert.equal(before.name, PKG.name)
  assert.equal(before.version, PKG.version)
  assert.equal(before.update.state, 'idle')
  const r = await helper.invoke('check_update', null)
  assert.equal(r.ok, true)
  assert.equal(r.data.latest, '99.0.0')
  assert.equal(r.data.newer, true)
  const snap = await helper.snapshot()
  assert.equal(snap.update.newer, true)
  assert.deepEqual(snap.update.notes, ['大更新'])
  assert.ok(snap.update.checkedAt > 0)

  const n = calls.length
  await helper.boot()
  await new Promise((ok) => setTimeout(ok, 80))
  assert.ok(calls.length > n, '启动后自己检查了一次')
  await helper.stop()

  const quiet = []
  const off = createHelper({}, { home, checkUpdates: false }, {
    env: {}, progress: quietProgress, ensureRuntime: async () => { throw new Error('不准备') },
    fetch: fakeFetch({ [MIRROR]: packument('99.0.0'), [NPM]: 404 }, quiet), updateDelayMs: 10,
  })
  await off.boot()
  await new Promise((ok) => setTimeout(ok, 60))
  assert.equal(quiet.length, 0, 'checkUpdates: false 不自动检查')
  const manual = await off.invoke('check_update', null)
  assert.equal(manual.data.newer, true, '手动检查还能用')
  await off.stop()
})
