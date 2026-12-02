window.__ModuleLoader__.load({id:`dsh-douyin-helper`,factory:require=>{var module={exports:{}};var exports=module.exports;Object.defineProperty(exports,Symbol.toStringTag,{value:`Module`});
// AI也要刷抖音 —— DeepSeek Harness 设置页里的“AI也要刷抖音”分页（浏览器半边）。
// 手写成 DeepSeek 模块加载器要的“惰性 CJS 工厂”格式：这个文件只登记工厂，第一次用到才运行。
// 数据都经 DeepSeek 自己的连接（ctx.connection）向插件的宿主半边要：douyinHelper/snapshot、douyinHelper/invoke。
"use strict";
const React = require("react");
const h = React.createElement;
const { useState, useEffect, useRef } = React;

const NS = "douyinHelper";
const PKG_NAME = "dsh-douyin-helper";   // 和 package.json 的 name 一样（snapshot 里有就用 snapshot 的）
const SECTION_ID = "douyin-helper";
const TITLE = "AI也要刷抖音";
const POLL_MS = 3000;
const POLL_PANEL_MS = 10000;        // 完整面板开着的时候：它自己会刷新，这边只看软件还在不在
const AUTHOR = "liaozhijin";
const ART = "谢欣雨Rain";            // 桌宠美术设计
const POLL_FAST_MS = 800;           // 搬数据时刷新快一点
const PICK_MS = 10 * 60 * 1000;     // “选择文件夹”窗口最多等 10 分钟
const PICK_POLL_MS = 700;

const CSS = `
.aiwd{max-width:1180px;color:var(--dsw-alias-label-primary);display:flex;flex-direction:column;gap:12px;font-size:13px;line-height:1.5}
.aiwd h2{margin:0;font-size:18px;font-weight:600;line-height:26px}
.aiwd h3{margin:0;font-size:14px;font-weight:500;line-height:20px}
.aiwd-intro{margin:0;color:var(--dsw-alias-label-tertiary)}
.aiwd-tabs-wrap{position:relative;border-bottom:.5px solid var(--dsw-alias-border-l2);margin-top:2px}
.aiwd-tabs{display:flex;flex-wrap:nowrap;column-gap:18px;align-items:flex-end;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;scroll-behavior:smooth;overscroll-behavior-x:contain}
.aiwd-tabs::-webkit-scrollbar{display:none}
.aiwd-tabs-wrap[data-fade-l=true]{--fl:28px}.aiwd-tabs-wrap[data-fade-r=true]{--fr:28px}
.aiwd-tabs{-webkit-mask-image:linear-gradient(90deg,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%);mask-image:linear-gradient(90deg,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%)}
.aiwd-tab-sep{flex:none;align-self:center;width:.5px;height:14px;background:var(--dsw-alias-border-l3);margin:0 -4px}
.aiwd-tab{flex:none;white-space:nowrap;transition:color .15s}
.aiwd-tab:hover{color:var(--dsw-alias-label-secondary,var(--dsw-alias-label-primary))}
.aiwd-badge{display:inline-block;margin-left:4px;min-width:16px;padding:0 5px;border-radius:999px;background:var(--dsw-alias-state-error-primary,#e5484d);color:#fff;font-size:11px;line-height:16px;text-align:center}
.aiwd-tab{color:var(--dsw-alias-label-tertiary);font:inherit;font-size:13px;line-height:20px;cursor:pointer;background:0 0;border:0;padding:7px 1px 9px;position:relative}
.aiwd-tab[data-active=true]{color:var(--dsw-alias-label-primary)}
.aiwd-tab[data-active=true]:after{background:var(--dsw-alias-label-primary);content:"";border-radius:2px 2px 0 0;height:2px;position:absolute;bottom:-1px;left:0;right:0}
.aiwd-panel{display:flex;flex-direction:column;gap:12px;padding-top:2px}
.aiwd-card{border:.5px solid var(--dsw-alias-border-l2);border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:10px}
.aiwd-gray{border-radius:var(--dsw-radius-md,10px);background:var(--dsw-alias-bg-module-platform);padding:0 16px;display:flex;flex-direction:column}
.aiwd-gray>.aiwd-row+.aiwd-row{border-top:.5px solid var(--dsw-alias-border-l2)}
.aiwd-row{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 0}
.aiwd-row-text{display:flex;flex-direction:column;min-width:0}
.aiwd-row-label{font-weight:500}
.aiwd-hint{margin:0;font-size:12px;color:var(--dsw-alias-label-tertiary)}
.aiwd-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.aiwd-who{display:flex;align-items:center;gap:10px;min-width:0}
.aiwd-avatar{width:40px;height:40px;border-radius:50%;object-fit:cover;background:var(--dsw-alias-bg-module-platform);flex:none}
.aiwd-name{font-size:15px;font-weight:600}
.aiwd-sub{color:var(--dsw-alias-label-tertiary);font-size:12px;overflow:hidden;text-overflow:ellipsis}
.aiwd-actions{display:flex;flex-wrap:wrap;gap:8px}
.aiwd-btn{box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;gap:4px;border:none;border-radius:var(--dsw-radius-md,10px);cursor:pointer;font:inherit;font-size:13px;line-height:20px;height:32px;padding:0 12px;color:var(--dsw-alias-label-primary);background:transparent}
.aiwd-btn:disabled{cursor:not-allowed;opacity:.4}
.aiwd-primary{background:var(--dsw-alias-button-primary-fill);color:var(--dsw-alias-label-primary-foreground)}
.aiwd-outline{box-shadow:inset 0 0 0 .5px var(--dsw-alias-border-l3)}
.aiwd-sm{height:28px;font-size:12px;padding:0 10px;border-radius:var(--dsw-radius-sm,8px)}
@media (hover:hover){.aiwd-primary:hover:not(:disabled){background:var(--dsw-alias-button-primary-hover)}.aiwd-outline:hover:not(:disabled){background:var(--dsw-alias-interactive-bg-hover)}.aiwd-tab:hover{color:var(--dsw-alias-label-primary)}}
.aiwd-pill{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:2px 10px;font-size:12px;background:var(--dsw-alias-bg-module-platform);color:var(--dsw-alias-label-primary)}
.aiwd-dot{width:7px;height:7px;border-radius:50%;background:var(--dsw-alias-label-tertiary)}
.aiwd-dot[data-on=true]{background:var(--dsw-alias-brand-primary,#4d6bfe)}
.aiwd-dot[data-err=true]{background:var(--dsw-alias-state-error-primary,#e5484d)}
.aiwd-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.aiwd-stat{border-radius:10px;background:var(--dsw-alias-bg-module-platform);padding:10px 12px;display:flex;flex-direction:column;gap:6px}
.aiwd-stat-num{font-size:16px;font-weight:600}
.aiwd-bar{height:4px;border-radius:2px;background:var(--dsw-alias-border-l2);overflow:hidden}
.aiwd-bar>i{display:block;height:100%;background:var(--dsw-alias-brand-primary,#4d6bfe)}
.aiwd-events{margin:0;padding:0;list-style:none;display:flex;flex-direction:column}
.aiwd-events li{display:flex;gap:10px;padding:7px 0;border-top:.5px solid var(--dsw-alias-border-l2)}
.aiwd-events li:first-child{border-top:0}
.aiwd-time{flex:none;width:40px;color:var(--dsw-alias-label-tertiary);font-variant-numeric:tabular-nums}
.aiwd-ev{min-width:0}
.aiwd-ev-detail{color:var(--dsw-alias-label-tertiary);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.aiwd-note{border-radius:10px;padding:8px 12px;font-size:12px;background:var(--dsw-alias-bg-module-platform)}
.aiwd-note[data-kind=err]{color:var(--dsw-alias-state-error-primary,#e5484d)}
.aiwd-warn{display:flex;align-items:center;justify-content:space-between;gap:12px;color:var(--dsw-alias-state-error-primary,#e5484d);font-size:12px}
.aiwd-switch{box-sizing:border-box;position:relative;flex:0 0 auto;width:36px;height:20px;padding:2px;border:0;border-radius:999px;background:var(--dsw-alias-border-l3);cursor:pointer}
.aiwd-switch[aria-checked=true]{background:var(--dsw-alias-brand-primary,#4d6bfe)}
.aiwd-switch:disabled{cursor:default;opacity:.5}
.aiwd-switch>i{display:block;width:16px;height:16px;border-radius:50%;background:var(--dsw-alias-switch-thumb,#fff);transition:transform 120ms ease}
.aiwd-switch[aria-checked=true]>i{transform:translateX(16px);background:var(--dsw-alias-label-primary-foreground,#fff)}
.aiwd-input{box-sizing:border-box;height:30px;padding:0 8px;border:.5px solid var(--dsw-alias-border-l4);border-radius:var(--dsw-radius-md,10px);background:var(--dsw-alias-bg-layer-1);font:inherit;font-size:13px;color:var(--dsw-alias-label-primary);width:96px}
.aiwd-input:focus{outline:none;border-color:var(--dsw-alias-state-business-primary)}
.aiwd-pair{display:flex;align-items:center;gap:6px}
.aiwd-pre{margin:0;max-height:220px;overflow:auto;white-space:pre-wrap;word-break:break-all;font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--dsw-alias-label-tertiary);background:var(--dsw-alias-bg-module-platform);border-radius:8px;padding:8px 10px}
.aiwd-foot{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.aiwd-path{font-family:ui-monospace,Consolas,monospace;font-size:12px;word-break:break-all;border-radius:8px;padding:6px 10px;background:var(--dsw-alias-bg-module-platform)}
.aiwd-wide{flex:1 1 260px;width:auto;min-width:0}
.aiwd-line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.aiwd-check{display:inline-flex;align-items:center;gap:6px;font-size:12px;cursor:pointer}
.aiwd-notes{margin:0;padding-left:20px;font-size:12px;line-height:1.7;color:var(--dsw-alias-label-tertiary)}
.aiwd-env{max-width:760px;display:flex;flex-direction:column;gap:12px}
.aiwd-frame{display:block;width:100%;height:max(520px,calc(100vh - 240px));border:0;background:transparent;color-scheme:normal}
.aiwd-frame[hidden]{display:none}
.aiwd-author{margin:4px 0 0;font-size:12px;color:var(--dsw-alias-label-tertiary);text-align:center}
`;

function ensureStyle() {
  if (typeof document === "undefined") return;
  if (document.querySelector('style[data-plugin-css="dsh-douyin-helper"]')) return;
  const tag = document.createElement("style");
  tag.dataset.plugin = "dsh-douyin-helper";
  tag.dataset.pluginCss = "dsh-douyin-helper";
  tag.textContent = CSS;
  document.head.appendChild(tag);
}

// ---------- 和宿主半边说话 ----------

function remoteMessage(err) {
  if (!err) return "没做成";
  const code = String(err.code || "");
  if (/definition-unavailable|endpoint|not-found|binding/.test(code)) {
    return "插件的后台部分还没加载好：重启 DeepSeek Harness 再试";
  }
  return String(err.message || code || "没做成");
}

function makeApi(ctx) {
  const connection = () => {
    try { return typeof ctx.get === "function" ? ctx.get("connection") : ctx.connection; } catch (e) { return ctx.connection; }
  };
  const rpc = async (endpoint, args, ms) => {
    const conn = connection();
    if (!conn || !conn.rpc || typeof conn.rpc.call !== "function") throw new Error("和 DeepSeek 的连接还没准备好");
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), ms || 45000);
    try {
      const r = await conn.rpc.call("/api", endpoint, { args }, ctl.signal);
      if (!r || r.ok !== true) throw Object.assign(new Error(remoteMessage(r && r.error)), { remote: true });
      return r.value;
    } finally {
      clearTimeout(timer);
    }
  };
  const call = (method, args, ms) => rpc(NS + "/" + method, args, ms);
  return {
    snapshot: () => call("snapshot", {}),
    // 完整控制面板里的每个按钮：原样转给软件（和单独的控制面板窗口调的是同一套接口）
    call: (method, args, ms) => call("call", { method, args: args || [] }, ms),
    invoke: (action, payload, ms) => call("invoke", { action, payload: payload === undefined ? null : payload }, ms),
    // DeepSeek 自己的插件管理（和插件页的“更新”是同一套）
    pm: (method, args, ms) => rpc("pluginManager/" + method, args || {}, ms),
  };
}

function errText(e) {
  return e && e.message ? e.message : String(e || "出错了");
}

// ---------- 小部件 ----------

function cls() {
  return Array.prototype.filter.call(arguments, Boolean).join(" ");
}

function Button(p) {
  return h("button", {
    type: "button",
    className: cls("aiwd-btn", "aiwd-" + (p.kind || "outline"), p.small && "aiwd-sm"),
    disabled: !!p.disabled,
    title: p.title,
    onClick: p.onClick,
  }, p.children);
}

function Bar(p) {
  const pct = Math.max(0, Math.min(100, Number(p.pct) || 0));
  return h("div", { className: "aiwd-bar" }, h("i", { style: { width: pct + "%" } }));
}

function SetupCard(p) {
  const s = p.setup || {};
  const err = s.state === "error";
  const pct = typeof s.percent === "number" ? s.percent : null;
  return h("div", { className: "aiwd-card" },
    h("div", { className: "aiwd-head" },
      h("h3", null, err ? "运行环境没准备好" : s.state === "ready" ? "运行环境准备好了" : "正在准备运行环境"),
      h("span", { className: "aiwd-pill" }, h("i", { className: "aiwd-dot", "data-on": s.state === "ready", "data-err": err }),
        err ? "出错了" : s.state === "ready" ? "就绪" : "进行中")),
    h("p", { className: "aiwd-hint" }, s.text || ""),
    !err && s.state !== "ready" ? h(Bar, { pct: pct === null ? 100 : pct }) : null,
    !err && s.state !== "ready" ? h("p", { className: "aiwd-hint" }, "第一次用（或插件更新了依赖）需要 5～15 分钟，可以先照常用 DeepSeek，准备好了她会自己出来。") : null,
    err && s.detail && s.detail.length ? h("pre", { className: "aiwd-pre" }, s.detail.join("\n")) : null,
    h("div", { className: "aiwd-actions" },
      err ? h(Button, { kind: "primary", small: true, disabled: p.busy, onClick: () => p.act("retry_setup", null, "开始重试了") }, "重试") : null,
      err && s.code === "DATA_MISSING" && p.goEnv ? h(Button, { small: true, onClick: p.goEnv }, "换数据位置") : null,
      h(Button, { small: true, onClick: () => p.act("open_log") }, "打开日志"),
      h(Button, { small: true, onClick: () => p.act("open_home") }, "打开运行环境文件夹")));
}

// ---------- 运行环境：数据存放位置 ----------

const DATA_SOURCE = { default: "默认位置", custom: "自己选的位置", config: "插件配置 dataDir 指定" };

function DataCard(p) {
  const d = p.snap.data || {};
  const mv = p.snap.move || {};
  const [dir, setDir] = useState("");
  const [chk, setChk] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const [delOld, setDelOld] = useState(true);
  const moving = mv.state === "working";
  const lastAt = useRef(mv.at);
  useEffect(() => {
    // 搬完（或没搬成）：清掉上一次的检查结果
    if (mv.at !== lastAt.current) {
      lastAt.current = mv.at;
      if (mv.state === "done") { setChk(null); setDir(""); }
    }
  }, [mv.at, mv.state]);

  const check = async (v) => {
    const target = v === undefined ? dir : v;
    setErr("");
    setChk(null);
    setBusy("check");
    try {
      const r = await p.api.invoke("check_data_dir", { dir: target });
      if (!r || r.ok === false) throw new Error((r && r.error) || "检查不了");
      setChk(r.data || null);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy("");
    }
  };
  const pick = async () => {
    setErr("");
    setBusy("pick");
    let picked = "";
    try {
      const r = await p.api.invoke("pick_folder", { initial: dir || d.dir || "" });
      if (!r || r.ok === false) throw new Error((r && r.error) || "打不开选择文件夹的窗口");
      let res = r.data || {};
      // 还没选好：等选择窗口关掉（从 snapshot 里看结果）
      const until = Date.now() + PICK_MS;
      while (res.pending && Date.now() < until) {
        await new Promise((ok) => setTimeout(ok, PICK_POLL_MS));
        const s = await p.api.snapshot();
        const pk = (s && s.pick) || {};
        if (pk.seq === res.seq && !pk.open) {
          if (pk.error) throw new Error(pk.error);
          res = { dir: pk.dir, cancelled: pk.cancelled };
        }
      }
      picked = res.pending ? "" : (res.dir || "");
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy("");
    }
    if (picked) { setDir(picked); await check(picked); }
  };
  const go = async (mode) => {
    const ok = await p.act("move_data", { dir: chk.dir, mode, deleteOld: mode === "move" && delOld },
      mode === "move" ? "开始搬了：她会先停下来，搬完自己重新启动" : "正在切换");
    if (ok !== undefined) setChk(null);
  };

  const locked = !!d.locked;
  const off = moving || !!busy || p.busy;
  return h("div", { className: "aiwd-card" },
    h("div", { className: "aiwd-head" },
      h("h3", null, "数据存放位置"),
      h("span", { className: "aiwd-pill" }, DATA_SOURCE[d.source] || DATA_SOURCE.default)),
    h("p", { className: "aiwd-hint" }, "她的记忆（app.db）、抖音登录状态、草稿和日报都放在这里。插件更新、重装都不会动它。"),
    h("div", { className: "aiwd-line" },
      h("div", { className: "aiwd-path", style: { flex: "1 1 auto" } }, d.dir || ""),
      h(Button, { small: true, onClick: () => p.act("open_data") }, "打开")),
    d.missing ? h("div", { className: "aiwd-warn" }, h("span", null, "现在找不到这个文件夹：" + d.missing + "。插上硬盘后在上面点“重试”，或者在下面换一个。")) : null,
    moving ? h(React.Fragment, null, h("p", { className: "aiwd-hint" }, mv.text || "正在搬…"), h(Bar, { pct: typeof mv.percent === "number" ? mv.percent : 100 })) : null,
    !moving && mv.state === "done" && mv.text && Date.now() - (mv.at || 0) < 30 * 60 * 1000 ? h("div", { className: "aiwd-note" }, mv.text) : null,
    !moving && mv.state === "error" && mv.text ? h("div", { className: "aiwd-note", "data-kind": "err" }, mv.text) : null,
    locked
      ? h("p", { className: "aiwd-hint" }, "位置写在插件配置的 dataDir 里了，要改请改 profile 里的 cordis.patch.yml。")
      : h(React.Fragment, null,
        h("div", { className: "aiwd-line" },
          h("input", {
            className: "aiwd-input aiwd-wide", type: "text", value: dir, disabled: off, placeholder: "换到哪个文件夹，比如 D:\\桌宠数据",
            "aria-label": "新的数据文件夹", onChange: (e) => { setDir(e.target.value); setChk(null); setErr(""); },
          }),
          h(Button, { small: true, disabled: off, onClick: pick }, busy === "pick" ? "选择中…" : "浏览…"),
          h(Button, { small: true, disabled: off || !dir.trim(), onClick: () => check() }, busy === "check" ? "检查中…" : "检查")),
        d.source === "custom" ? h("div", { className: "aiwd-line" },
          h(Button, { small: true, disabled: off, onClick: () => { setDir(d.defaultDir || ""); check(d.defaultDir || ""); } }, "改回默认位置"),
          h("span", { className: "aiwd-hint" }, d.defaultDir || "")) : null,
        err ? h("div", { className: "aiwd-note", "data-kind": "err" }, err) : null,
        chk ? h("div", { className: "aiwd-gray", style: { padding: "10px 16px", gap: "8px" } },
          h("div", null, "会放到：", h("span", { className: "aiwd-path", style: { display: "inline-block", padding: "2px 6px" } }, chk.dir)),
          (chk.tips || []).map((t, i) => h("p", { key: "t" + i, className: "aiwd-hint" }, t)),
          (chk.warnings || []).map((t, i) => h("div", { key: "w" + i, className: "aiwd-warn" }, h("span", null, t))),
          chk.canMove ? h("label", { className: "aiwd-check" },
            h("input", { type: "checkbox", checked: delOld, disabled: off, onChange: (e) => setDelOld(!!e.target.checked) }),
            "搬好、核对无误后删掉原来的文件夹（腾出空间）") : null,
          h("div", { className: "aiwd-actions" },
            chk.canMove ? h(Button, { kind: "primary", small: true, disabled: off, onClick: () => go("move") }, "搬过去") : null,
            chk.canSwitch ? h(Button, { kind: chk.canMove ? "outline" : "primary", small: true, disabled: off, onClick: () => go("switch") },
              chk.existing ? "改用那里的数据" : "改用这个新文件夹") : null,
            h(Button, { small: true, disabled: off, onClick: () => setChk(null) }, "算了")),
          chk.canMove ? h("p", { className: "aiwd-hint" }, "搬的时候她会先停下来（关好浏览器、存好登录状态），搬完自动重新启动；数据多的话要几分钟。") : null) : null));
}

// ---------- 运行环境：插件版本和一键更新 ----------

const UPDATE_MARK = "aiw.dsh-douyin-helper.updated";
const LIST_MS = 2 * 60 * 1000;
const UPDATE_MS = 20 * 60 * 1000;

function readMark() {
  try { const v = JSON.parse(window.localStorage.getItem(UPDATE_MARK) || "null"); return v && typeof v === "object" ? v : null; } catch (e) { return null; }
}
function writeMark(v) {
  try { if (v) window.localStorage.setItem(UPDATE_MARK, JSON.stringify(v)); else window.localStorage.removeItem(UPDATE_MARK); } catch (e) { /* 存不了就算了 */ }
}

function fmtTime(iso) {
  const t = Date.parse(iso || "");
  return Number.isFinite(t) ? new Date(t).toLocaleString() : "";
}

// DeepSeek 插件管理里这个插件是怎么装的：registry（npm，能一键更新）/ git / manual（git 分支、本地文件夹……）
async function installKind(api, name) {
  let bundles;
  try {
    bundles = await api.pm("listBundles", {}, 30000);
  } catch (e) {
    return { kind: "unavailable", error: errText(e) };
  }
  const b = (Array.isArray(bundles) ? bundles : []).find((x) => x && x.name === name);
  if (!b) return { kind: "missing" };
  return { kind: b.update === "registry" ? "registry" : b.update === "git" ? "git" : "manual", source: b.source || "", version: b.version || "" };
}

// 更新失败时说人话
function failText(res) {
  const r = (res && res.result) || {};
  const pk = r.packageResult || {};
  const code = r.error && r.error.code;
  let why;
  if (code === "incompatible-version") why = "这个版本要求更新的 DeepSeek，先把 DeepSeek 更新到最新版再来";
  else if (pk.unmet === "unexpected-package") why = "装上的不是这个版本：新版本可能发布还不到一天，DeepSeek 默认要等满 24 小时才装新发布的包，明天再试";
  else if (pk.kind === "network") why = "下载失败：连不上 npm（网络问题），过一会儿再试";
  else if (pk.kind === "no-matching-version" || pk.kind === "not-found") why = "源上还找不到这个版本：镜像可能还没同步，或者新版本发布不到一天（DeepSeek 默认等满 24 小时才装），过一会儿再试";
  else if (pk.kind === "build-blocked") why = "新版本需要批准安装脚本，请到 DeepSeek 的插件页更新";
  else if (pk.kind === "disk-full") why = "磁盘满了";
  else if (pk.kind === "permission") why = "没有权限写入（文件被占用？）";
  else if (pk.kind === "timeout") why = "下载太久没反应，超时了";
  else why = (r.error && (r.error.diagnostic || r.error.code)) || "原因不明";
  let text = "没更新成：" + why + "。";
  if (res && res.restore) {
    text += res.restore.application === "applied" || res.restore.application === "restart-required"
      ? "已经装回原来的版本 " + (res.from || "") + "。"
      : "原来的版本也没装回去：请到 DeepSeek 的插件页重新添加 dsh-douyin-helper（数据不会丢）。";
  } else if (res && res.step === "check") {
    text += "什么都没动。";
  }
  if (pk.logPath) text += "详细日志：" + pk.logPath;
  return text;
}

function UpdateCard(p) {
  const snap = p.snap;
  const u = snap.update || {};
  const name = snap.name || PKG_NAME;
  const [plan, setPlan] = useState(null);
  const [phase, setPhase] = useState("idle");     // idle | checking | listing | updating | done | error
  const [msg, setMsg] = useState("");
  const [kind, setKind] = useState("");           // done 的时候：ok | restart
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    installKind(p.api, name).then((k) => { if (alive.current) setPlan(k); });
    // 上次在这里点了更新，现在已经是新版本了：告诉一声
    const m = readMark();
    if (m && m.to && m.to === snap.version) { setPhase("done"); setKind("ok"); setMsg("已经更新到 " + m.to + " 了"); writeMark(null); }
    else if (m && Date.now() - (m.at || 0) > 24 * 3600 * 1000) writeMark(null);
    return () => { alive.current = false; };
  }, []);
  const set = (ph, text, k) => { if (!alive.current) return; setPhase(ph); setMsg(text || ""); setKind(k || ""); };

  const check = async () => {
    set("checking", "");
    try {
      const r = await p.api.invoke("check_update", null, 60000);
      if (!r || r.ok === false) throw new Error((r && r.error) || "检查不了");
      const d = r.data || {};
      if (d.state === "error") set("error", d.error || "检查不了");
      else set("idle", d.newer ? "" : "已经是最新版本");
      p.refresh && p.refresh();
    } catch (e) {
      set("error", errText(e));
    }
  };

  const update = async () => {
    set("listing", "正在问 DeepSeek 能更新到哪个版本…");
    let list;
    try {
      list = await p.api.pm("listVersions", { name, options: {} }, LIST_MS);
    } catch (e) {
      return set("error", "查不到新版本：" + errText(e));
    }
    if (!list || list.status !== "listed") {
      const why = list && list.problem === "network" ? "连不上 npm" : list && list.problem === "not-updatable" ? "DeepSeek 说这个插件不能自动更新" : (list && list.reason) || "原因不明";
      return set("error", "查不到新版本：" + why);
    }
    const all = list.versions || [];
    const usable = all.filter((v) => v && v.bundle && !v.incompatible && !v.prerelease && !v.deprecated);
    if (!usable.length) {
      if (all.some((v) => v && v.incompatible)) return set("error", "有新版本，但要先把 DeepSeek 更新到最新版才能用");
      return set("done", "已经是最新版本（" + (list.installed || snap.version) + "）", "ok");
    }
    const target = usable[0].version;
    const requestId = "aiw-update-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
    writeMark({ from: list.installed || snap.version, to: target, at: Date.now() });
    set("updating", "正在更新到 " + target + "：她会先停下来，下载新版本、换上去，再重新启动。大概一两分钟，这个页面可能会刷新一下。");
    let res;
    try {
      res = await p.api.pm("updateBundle", { name, version: target, options: { registry: list.registry === undefined ? null : list.registry, requestId } }, UPDATE_MS);
    } catch (e) {
      if (e && e.remote) { writeMark(null); return set("error", "没更新成：" + errText(e)); }
      // 连接断了（多半是插件正在被替换）：问一下这次安装的结果
      try {
        const w = await p.api.pm("waitForInstall", { requestId }, UPDATE_MS);
        if (w && (w.application === "applied" || w.application === "restart-required")) {
          return set("done", w.application === "restart-required" ? "新版本 " + target + " 已经装好，重启 DeepSeek 后生效" : "更新好了：现在是 " + target, w.application === "restart-required" ? "restart" : "ok");
        }
      } catch (e2) { /* 下面统一说 */ }
      return set("error", "不知道有没有更新成（和 DeepSeek 的连接断了）。过一会儿重新打开设置看看版本号，或者去 DeepSeek 的插件页看看");
    }
    const app = res && res.result && res.result.application;
    if (res && res.step === "install" && app === "applied") return set("done", "更新好了：现在是 " + res.to, "ok");
    if (res && res.step === "install" && app === "restart-required") return set("done", "新版本 " + res.to + " 已经装好，重启 DeepSeek 后生效", "restart");
    writeMark(null);
    return set("error", failText(res));
  };

  const working = phase === "checking" || phase === "listing" || phase === "updating";
  const newer = !!u.newer && phase !== "done";
  let status;
  if (u.state === "checking" || phase === "checking") status = "正在检查新版本…";
  else if (newer) status = "有新版本 " + u.latest + (u.publishedAt ? "（" + fmtTime(u.publishedAt) + " 发布）" : "");
  else if (u.state === "done") status = "已经是最新版本" + (u.checkedAt ? "（" + new Date(u.checkedAt).toLocaleTimeString() + " 检查过）" : "");
  else if (u.state === "error") status = "检查不了：" + (u.error || "");
  else status = "还没检查过新版本";

  const canOneClick = plan && plan.kind === "registry";
  let how = null;
  if (plan && plan.kind === "git") how = "现在是从 git 地址（固定提交）装的：到 DeepSeek 的插件页更新，或者删掉后用 npm 包名 " + name + " 重新添加，以后就能在这里一键更新。";
  else if (plan && plan.kind === "manual") how = "现在是从 git 地址或本地文件夹装的" + (plan.source ? "（" + plan.source + "）" : "") + "，DeepSeek 不能自动更新这种装法。到 DeepSeek 的插件页删掉它，再用 npm 包名 " + name + " 重新添加一次，以后就能在这里一键更新。她的数据不会丢。";
  else if (plan && plan.kind === "unavailable") how = "这个版本的 DeepSeek 不支持插件自动更新（" + (plan.error || "") + "），先把 DeepSeek 更新到最新版。";

  return h("div", { className: "aiwd-card" },
    h("div", { className: "aiwd-head" },
      h("h3", null, "插件版本 " + (snap.version || "")),
      newer ? h("span", { className: "aiwd-pill" }, h("i", { className: "aiwd-dot", "data-on": true }), "有新版本") : null),
    h("p", { className: "aiwd-hint" }, status),
    newer && u.matureAt ? h("p", { className: "aiwd-hint" }, "新版本刚发布：DeepSeek 默认要等发布满 24 小时才装新包，可能要到 " + fmtTime(u.matureAt) + " 以后才能更新。") : null,
    newer && u.notes && u.notes.length ? h("ul", { className: "aiwd-notes" }, u.notes.map((t, i) => h("li", { key: i }, t))) : null,
    msg ? h("div", { className: "aiwd-note", "data-kind": phase === "error" ? "err" : "" }, msg) : null,
    phase === "updating" ? h(Bar, { pct: 100 }) : null,
    how && (newer || phase === "error") ? h("p", { className: "aiwd-hint" }, how) : null,
    h("div", { className: "aiwd-actions" },
      canOneClick && newer ? h(Button, { kind: "primary", small: true, disabled: working || p.busy, onClick: update }, phase === "updating" ? "正在更新…" : "一键更新到 " + u.latest) : null,
      canOneClick && !newer && phase !== "done" ? h(Button, { small: true, disabled: working || p.busy, onClick: update }, phase === "listing" ? "正在查…" : "用 DeepSeek 查一下能不能更新") : null,
      h(Button, { small: true, disabled: working, onClick: check }, phase === "checking" ? "检查中…" : "检查更新")));
}

function UpdateBanner(p) {
  const u = (p.snap && p.snap.update) || {};
  if (!u.newer) return null;
  return h("div", { className: "aiwd-card aiwd-gray", style: { padding: "10px 16px" } },
    h("div", { className: "aiwd-head" },
      h("span", null, "插件有新版本 " + u.latest + "（现在是 " + (p.snap.version || "") + "）"),
      h(Button, { kind: "primary", small: true, onClick: p.goEnv }, "去更新")));
}

// ---------- 运行环境 ----------

function Env(p) {
  const snap = p.snap;
  const e = snap.engine || {};
  const since = e.startedAt ? new Date(e.startedAt).toLocaleString() : "";
  return h(React.Fragment, null,
    h(SetupCard, { setup: snap.setup, act: p.act, busy: p.busy }),
    h(UpdateCard, { snap, api: p.api, busy: p.busy, refresh: p.refresh }),
    h("div", { className: "aiwd-card" },
      h("div", { className: "aiwd-head" },
        h("h3", null, "软件"),
        h("span", { className: "aiwd-pill" }, h("i", { className: "aiwd-dot", "data-on": !!e.running }), e.running ? "运行中" : "没在运行")),
      h("p", { className: "aiwd-hint" },
        (e.running ? "启动于 " + since + (e.restarts ? "（自动重启过 " + e.restarts + " 次）" : "") : (e.lastExit ? "上次退出：" + e.lastExit : "还没启动"))),
      h("p", { className: "aiwd-hint" }, "运行环境在：" + (snap.home || "")),
      h("div", { className: "aiwd-actions" },
        h(Button, { small: true, disabled: p.busy || (snap.setup && snap.setup.state !== "ready"), onClick: () => p.act("restart_engine", null, "正在重新启动") }, "重新启动软件"),
        h(Button, { small: true, onClick: () => p.act("open_home") }, "打开文件夹"),
        h(Button, { small: true, onClick: () => p.act("open_log") }, "打开日志"))),
    h(DataCard, { snap, api: p.api, act: p.act, busy: p.busy }));
}

// ---------- 完整控制面板（和单独的控制面板窗口是同一份界面：web/index.html + web/js/app.js） ----------
//
// 放在一个空白的 iframe 里：界面的样式、页面结构都和这边的 DeepSeek 页面隔开。界面代码（PANEL_* 和 runPanel，
// 由 tools/build_client.mjs 从 web/ 生成，见下面）作为这个插件模块的一部分加载，在 iframe 的 window / document 上运行，
// 不需要再加载别的脚本文件；它调 window.pywebview.api.xxx(...) 的地方，经插件的后台转给软件（douyinHelper/call）。

// ↓↓↓ 由 tools/build_client.mjs 从 web/ 生成（3c62f842d02b），别直接改这一段：改 web/ 以后运行 npm run build ↓↓↓
const PANEL_SOURCE_HASH = "3c62f842d02b";
const PANEL_MASCOT = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMDAgMjAwIiByb2xlPSJpbWciIGFyaWEtbGFiZWw9IlHniYjomZrmi5/lpbPlranpm6jpm6giIHhtbG5zOmMycGE9Imh0dHA6Ly9jMnBhLm9yZy9tYW5pZmVzdCI+PG1ldGFkYXRhPjxjMnBhOm1hbmlmZXN0PkFBQVdnbXAxYldJQUFBQWVhblZ0WkdNeWNHRUFFUUFRZ0FBQXFnQTRtM0VEWXpKd1lRQUFBQlpjYW5WdFlnQUFBRWRxZFcxa1l6SnRZUUFSQUJDQUFBQ3FBRGliY1FOMWNtNDZZekp3WVRwbVpqWTJZVEF3TlMwNFpXRTFMVFJoTW1FdFlXUmlNQzB5WldKbFptTTRObVpqTkRFQUFBQURsMnAxYldJQUFBQXBhblZ0WkdNeVlYTUFFUUFRZ0FBQXFnQTRtM0VEWXpKd1lTNWhjM05sY25ScGIyNXpBQUFBQUx4cWRXMWlBQUFBUkdwMWJXUmpZbTl5QUJFQUVJQUFBS29BT0p0eEUyTXljR0V1YVc1bmNtVmthV1Z1ZEM1Mk13QUFBQUFZWXpKemFQZzZpbmxkdDFrY0JoWGVuL1RRcHZJQUFBQndZMkp2Y3FOcFpHTTZabTl5YldGMGJXbHRZV2RsTDNOMlp5dDRiV3hxYVc1emRHRnVZMlZKUkhnc2VHMXdPbWxwWkRvd1l6UTRZVEUyWmkxak1qZzRMVFExTjJVdE9ERXhOeTFqWWprMllXUXdObVF5T1Roc2NtVnNZWFJwYjI1emFHbHdhSEJoY21WdWRFOW1BQUFCNG1wMWJXSUFBQUJCYW5WdFpHTmliM0lBRVFBUWdBQUFxZ0E0bTNFVFl6SndZUzVoWTNScGIyNXpMbll5QUFBQUFCaGpNbk5vUDAxU0F1a0ZJa2wwWVFTMTQxbWRYQUFBQVpsalltOXlvbWRoWTNScGIyNXpncUptWVdOMGFXOXVhMk15Y0dFdWIzQmxibVZrYW5CaGNtRnRaWFJsY25PaGEybHVaM0psWkdsbGJuUnpnYUpqZFhKc2VDMXpaV3htSTJwMWJXSm1QV015Y0dFdVlYTnpaWEowYVc5dWN5OWpNbkJoTG1sdVozSmxaR2xsYm5RdWRqTmthR0Z6YUZnZ2luYWE0L3Q5VjQ1TWtCRFZwU3RaZmJyK3NiWnp4VXVmVmVJWWxyUlBOVWFrWm1GamRHbHZibmdkWTI5dExtRnVkR2h5YjNCcFl5NWpiR0YxWkdVdWNISnZkbWxrWldScWNHRnlZVzFsZEdWeWM2RjRIMk52YlM1aGJuUm9jbTl3YVdNdWIzSnBaMmx1TFdOdmJtWnBaR1Z1WTJWbmRXNXJibTkzYm10a1pYTmpjbWx3ZEdsdmJuaG1RMnhoZFdSbElIQnliM1pwWkdWa0lIUm9hWE1nWm1sc1pTQmhkQ0IwYUdVZ2NtVnhkV1Z6ZENCdlppQmhJSFZ6WlhJZ1lXNWtJRzFoZVNCb1lYWmxJR055WldGMFpXUWdiM0lnYlc5a2FXWnBaV1FnZEdobElHWnBiR1VnWTI5dWRHVnVkSE11YlhOdlpuUjNZWEpsUVdkbGJuU2haRzVoYldWbVEyeGhkV1JsY21Gc2JFRmpkR2x2Ym5OSmJtTnNkV1JsWlBVQUFBRElhblZ0WWdBQUFFQnFkVzFrWTJKdmNnQVJBQkNBQUFDcUFEaWJjUk5qTW5CaExtaGhjMmd1WkdGMFlRQUFBQUFZWXpKemFBZEVnVEVaWERqMHVndjRLOTdJbmFjQUFBQ0FZMkp2Y3FWallXeG5abk5vWVRJMU5tTndZV1JOQUFBQUFBQUFBQUFBQUFBQUFHUm9ZWE5vV0NEa1RhRlVKWmV4WmhOMVN5bE9Zc3hDak9reUFXOU16bmVEZDJkVk1CYmpVbVJ1WVcxbGJtcDFiV0ptSUcxaGJtbG1aWE4wYW1WNFkyeDFjMmx2Ym5PQm9tVnpkR0Z5ZEJpc1pteGxibWQwYUJrZUJBQUFBajVxZFcxaUFBQUFKMnAxYldSak1tTnNBQkVBRUlBQUFLb0FPSnR4QTJNeWNHRXVZMnhoYVcwdWRqSUFBQUFDRDJOaWIzS2xZMkZzWjJaemFHRXlOVFpwYzJsbmJtRjBkWEpsZUUxelpXeG1JMnAxYldKbVBTOWpNbkJoTDNWeWJqcGpNbkJoT21abU5qWmhNREExTFRobFlUVXROR0V5WVMxaFpHSXdMVEpsWW1WbVl6ZzJabU0wTVM5ak1uQmhMbk5wWjI1aGRIVnlaV3BwYm5OMFlXNWpaVWxFZUN4NGJYQTZhV2xrT2pGbFl6SmlNVEU0TFRobU5EY3RORFEzTlMxaU5qWTFMV00yTVRWaU1qQmpZV0ppTUhKamNtVmhkR1ZrWDJGemMyVnlkR2x2Ym5PRG9tTjFjbXg0TFhObGJHWWphblZ0WW1ZOVl6SndZUzVoYzNObGNuUnBiMjV6TDJNeWNHRXVhVzVuY21Wa2FXVnVkQzUyTTJSb1lYTm9XQ0NLZHByaiszMVhqa3lRRU5XbEsxbDl1djZ4dG5QRlM1OVY0aGlXdEU4MVJxSmpkWEpzZUNwelpXeG1JMnAxYldKbVBXTXljR0V1WVhOelpYSjBhVzl1Y3k5ak1uQmhMbUZqZEdsdmJuTXVkakprYUdGemFGZ2dTei9Yang1V1pOZTJMWjRXZDFRdG1zZXZEOFMvbFhNMi9maUpNNmU1S2VLaVkzVnliSGdwYzJWc1ppTnFkVzFpWmoxak1uQmhMbUZ6YzJWeWRHbHZibk12WXpKd1lTNW9ZWE5vTG1SaGRHRmthR0Z6YUZnZ1hwRHpRZ0RFcy9SMEc1TFZWVUFBSUwwdUtUWEVORWZsV3RsR2RmL0Z2NmgwWTJ4aGFXMWZaMlZ1WlhKaGRHOXlYMmx1Wm0ralpHNWhiV1Z2UVc1MGFISnZjR2xqSUVacGJHVnpaM1psY25OcGIyNWxNUzR3TGpCcmMzQmxZMVpsY25OcGIyNWxNaTQwTGpBQUFCQTRhblZ0WWdBQUFDaHFkVzFrWXpKamN3QVJBQkNBQUFDcUFEaWJjUU5qTW5CaExuTnBaMjVoZEhWeVpRQUFBQkFJWTJKdmN0S0VXUUlTb2dFbUdDRlpBZ293Z2dJR01JSUJqYUFEQWdFQ0FoUkE1YUFLN3NJNTBMNjRnL29HUWdVOVoxVVRBREFLQmdncWhrak9QUVFEQXpCSk1SY3dGUVlEVlFRS0V3NUJiblJvY205d2FXTXNJRkJDUXpFdU1Dd0dBMVVFQXhNbFFXNTBhSEp2Y0dsaklFTnZiblJsYm5RZ1EzSmxaR1Z1ZEdsaGJITWdVbTl2ZENCRFFUQWVGdzB5TmpBNE1EY3hPRFF6TlRaYUZ3MHlPREE0TURZeE9UUXpOVFphTUVReEZ6QVZCZ05WQkFvVERrRnVkR2h5YjNCcFl5d2dVRUpETVNrd0p3WURWUVFERXlCQmJuUm9jbTl3YVdNZ1EyeGhkV1JsSUVOdmJuUmxiblFnVTJsbmJtbHVaekJaTUJNR0J5cUdTTTQ5QWdFR0NDcUdTTTQ5QXdFSEEwSUFCSmg2Q212TFVCZ0ZGTlUwdlVLbE9WdEU2ZGpkMTdMNVN1d1gwTGVtRmlzQk0zZGtkLzNjeWp4RkEzUW81UzQ2ZlgwL2loWTBWWjdtZmI5S0Y3MDN0NU9qV0RCV01BNEdBMVVkRHdFQi93UUVBd0lIZ0RBVkJnTlZIU1VFRGpBTUJnb3JCZ0VFQVlQb1hnSUJNQXdHQTFVZEV3RUIvd1FDTUFBd0h3WURWUjBqQkJnd0ZvQVV6bEhpQklGT1pGc2orT1BFejVvK25NSFhYTUl3Q2dZSUtvWkl6ajBFQXdNRFp3QXdaQUl3TVhNZEZKNEJldExMVlk3T1J1RTlub3FiYkFaT1puL2FBclh5VHdGQVpmS3JQenhGMnZQb0pOZjErVUNkZzFYR0FqQndYMXpkOVdHcVlrcW1MNVNGcXcxUXlTanIxekpmcEpNOSsxcmREd1NQTE1PUE9qS3VpWGpvVS9wVVVlRzlSd21oWTNCaFpGa05uZ0FBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQVBaWVFEcXgrazFhbzZqYzVwUC93eXpyNStjZGV4TENoZW5lWjVVeERUUzBYbUNhVlE3QndkMW90T2ZCaFBTbHFUcVhoOWhtRFBYbWQxOFc3TjdIdUx4bVk4UT08L2MycGE6bWFuaWZlc3Q+PC9tZXRhZGF0YT4KPGVsbGlwc2UgY3g9IjEwMCIgY3k9IjEwMCIgcng9IjcyIiByeT0iNjYiIGZpbGw9IiM4QjVBM0MiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSI0Ii8+CjxjaXJjbGUgY3g9IjQ0IiBjeT0iNDQiIHI9IjIzIiBmaWxsPSIjOEI1QTNDIiBzdHJva2U9IiM0QTFGMzUiIHN0cm9rZS13aWR0aD0iNCIvPgo8Y2lyY2xlIGN4PSIxNTYiIGN5PSI0NCIgcj0iMjMiIGZpbGw9IiM4QjVBM0MiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSI0Ii8+CjxwYXRoIGQ9Ik01MCAyMDAgQzUwIDE2NiA3MCAxNTAgMTAwIDE1MCBDMTMwIDE1MCAxNTAgMTY2IDE1MCAyMDAgWiIgZmlsbD0iI0ZGOUVDMCIgc3Ryb2tlPSIjNEExRjM1IiBzdHJva2Utd2lkdGg9IjQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPHBhdGggZD0iTTkyIDE2MCBMOTIgMTc4IE0xMDggMTYwIEwxMDggMTc4IiBzdHJva2U9IiM0QTFGMzUiIHN0cm9rZS13aWR0aD0iMyIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIi8+CjxwYXRoIGQ9Ik0xMDAgMTkyIEMxMDAgMTkyIDkwIDE4NiA5MCAxODAgQzkwIDE3NiA5NSAxNzQgMTAwIDE3OCBDMTA1IDE3NCAxMTAgMTc2IDExMCAxODAgQzExMCAxODYgMTAwIDE5MiAxMDAgMTkyIFoiIGZpbGw9IiNGRkZGRkYiLz4KPGVsbGlwc2UgY3g9IjEwMCIgY3k9IjEwNiIgcng9IjYwIiByeT0iNTQiIGZpbGw9IiNGRkU5REMiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSI0Ii8+CjxwYXRoIGQ9Ik00MCAxMDAgQzQwIDYwIDY2IDQyIDEwMCA0MiBDMTM0IDQyIDE2MCA2MCAxNjAgMTAwIEMxNTAgODQgMTM2IDc2IDEyMiA3NCBDMTI0IDg0IDExOCA5MCAxMTAgOTIgQzEwOCA4MiAxMDAgNzQgODggNzQgQzgwIDg0IDY0IDkyIDQwIDEwMCBaIiBmaWxsPSIjOEI1QTNDIiBzdHJva2U9IiM0QTFGMzUiIHN0cm9rZS13aWR0aD0iNCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8ZWxsaXBzZSBjeD0iNzgiIGN5PSIxMTQiIHJ4PSIxMSIgcnk9IjE0IiBmaWxsPSIjNEExRjM1Ii8+CjxlbGxpcHNlIGN4PSIxMjIiIGN5PSIxMTQiIHJ4PSIxMSIgcnk9IjE0IiBmaWxsPSIjNEExRjM1Ii8+CjxjaXJjbGUgY3g9IjgyIiBjeT0iMTA4IiByPSI0LjUiIGZpbGw9IiNGRkZGRkYiLz4KPGNpcmNsZSBjeD0iMTI2IiBjeT0iMTA4IiByPSI0LjUiIGZpbGw9IiNGRkZGRkYiLz4KPGNpcmNsZSBjeD0iNzUiIGN5PSIxMTkiIHI9IjIiIGZpbGw9IiNGRkZGRkYiLz4KPGNpcmNsZSBjeD0iMTE5IiBjeT0iMTE5IiByPSIyIiBmaWxsPSIjRkZGRkZGIi8+CjxlbGxpcHNlIGN4PSI2MiIgY3k9IjEzMiIgcng9IjEwIiByeT0iNiIgZmlsbD0iI0ZGOEZCMSIgb3BhY2l0eT0iMC43Ii8+CjxlbGxpcHNlIGN4PSIxMzgiIGN5PSIxMzIiIHJ4PSIxMCIgcnk9IjYiIGZpbGw9IiNGRjhGQjEiIG9wYWNpdHk9IjAuNyIvPgo8cGF0aCBkPSJNOTIgMTMyIFExMDAgMTQwIDEwOCAxMzIiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSIzLjUiIGZpbGw9Im5vbmUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIvPgo8cGF0aCBkPSJNMjggMzAgTDQ0IDQwIEwyOCA1MCBaIE02MCAzMCBMNDQgNDAgTDYwIDUwIFoiIGZpbGw9IiNGRjZGOUYiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSIzIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+CjxjaXJjbGUgY3g9IjQ0IiBjeT0iNDAiIHI9IjQiIGZpbGw9IiNGRjZGOUYiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSIzIi8+CjxwYXRoIGQ9Ik0xNDAgMzAgTDE1NiA0MCBMMTQwIDUwIFogTTE3MiAzMCBMMTU2IDQwIEwxNzIgNTAgWiIgZmlsbD0iI0ZGNkY5RiIgc3Ryb2tlPSIjNEExRjM1IiBzdHJva2Utd2lkdGg9IjMiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPGNpcmNsZSBjeD0iMTU2IiBjeT0iNDAiIHI9IjQiIGZpbGw9IiNGRjZGOUYiIHN0cm9rZT0iIzRBMUYzNSIgc3Ryb2tlLXdpZHRoPSIzIi8+Cjwvc3ZnPgo=";
const PANEL_DOC = "<!doctype html><html lang=\"zh-CN\" data-theme=\"dsh\" class=\"aiw-in-dsh\"><head><meta charset=\"utf-8\"><style>/* ========== 字体 ========== */\n@font-face {\n  font-family: \"ZCOOL KuaiLe\";\n  src: local(\"ZCOOL KuaiLe\");\n  font-display: swap;\n}\n\n/* ========== 主题变量 ========== */\n/* 默认：粉色 Q 版卡通 */\n:root, [data-theme=\"pink\"] {\n  --bg: #FFF5F8;\n  --side: #FFE4EE;\n  --side-title: #CF2E68;\n  --side-text: #7A3558;\n  --side-muted: #A1416C;\n  --side-active-bg: #FFFFFF;\n  --side-active-text: #CF2E68;\n  --side-active-border: #F5B8CE;\n  --side-card: #FFFFFF;\n  --side-card-text: #4A1F35;\n  --side-btn-bg: #FFF5F8;\n  --side-btn-text: #A3214F;\n  --brand: #CF2E68;\n  --brand-dark: #A3214F;\n  --on-brand: #FFFFFF;\n  --tint: #FFE8F0;\n  --tint-border: #F5B8CE;\n  --card: #FFFFFF;\n  --card-border: #F8C9DA;\n  --text: #4A1F35;\n  --sub: #6B3550;\n  --muted: #8A4A6B;\n  --divider: #FBD3E1;\n  --track: #FDE1EB;\n  --bar: #F06292;\n  --bar-cost: #F5A35C;\n  --input-bg: #FFFBFD;\n  --placeholder: #FFE1EC;\n  --bubble-them: #FFF0F5;\n  --bubble-me: #FFD6E5;\n  --bubble-me-text: #4A1F35;\n  --ok-bg: #E3F8EE; --ok-text: #1E7A4A;\n  --warn-bg: #FFF0E0; --warn-text: #9A4A12;\n  --bad-bg: #FFE4E6; --bad-text: #A11D3A;\n  --neutral-bg: #FFF0F5; --neutral-text: #6B3550;\n  --r-card: 24px;\n  --r-btn: 999px;\n  --r-input: 14px;\n  --bw: 2px;\n  --shadow-card: 0 5px 0 #F8C9DA;\n  --shadow-btn: 0 4px 0 #A3214F;\n  --shadow-side: 0 3px 0 #F5B8CE;\n  --divider-style: dashed;\n  --font-title: \"ZCOOL KuaiLe\", \"Microsoft YaHei UI\", \"PingFang SC\", sans-serif;\n  --title-color: #CF2E68;\n  --title-weight: 400;\n}\n\n/* 第一版：蓝白 */\n[data-theme=\"blue\"] {\n  --bg: #F4F5F7;\n  --side: #15171C;\n  --side-title: #E6E8EC;\n  --side-text: #C9CED6;\n  --side-muted: #9AA1AD;\n  --side-active-bg: #262A33;\n  --side-active-text: #FFFFFF;\n  --side-active-border: transparent;\n  --side-card: #1E2128;\n  --side-card-text: #E6E8EC;\n  --side-btn-bg: transparent;\n  --side-btn-text: #E6E8EC;\n  --brand: #2F5BEA;\n  --brand-dark: #1E40AF;\n  --on-brand: #FFFFFF;\n  --tint: #EEF2FF;\n  --tint-border: #C7D2FE;\n  --card: #FFFFFF;\n  --card-border: #E3E5E8;\n  --text: #16181D;\n  --sub: #3F4652;\n  --muted: #5B6270;\n  --divider: #EEF0F2;\n  --track: #EDEFF2;\n  --bar: #2F5BEA;\n  --bar-cost: #B45309;\n  --input-bg: #FFFFFF;\n  --placeholder: #E7E9ED;\n  --bubble-them: #F1F2F4;\n  --bubble-me: #2F5BEA;\n  --bubble-me-text: #FFFFFF;\n  --ok-bg: #DCFCE7; --ok-text: #166534;\n  --warn-bg: #FEF3C7; --warn-text: #92400E;\n  --bad-bg: #FEE2E2; --bad-text: #991B1B;\n  --neutral-bg: #F1F2F4; --neutral-text: #3F4652;\n  --r-card: 12px;\n  --r-btn: 8px;\n  --r-input: 8px;\n  --bw: 1px;\n  --shadow-card: none;\n  --shadow-btn: none;\n  --shadow-side: none;\n  --divider-style: solid;\n  --font-title: \"Microsoft YaHei UI\", \"PingFang SC\", sans-serif;\n  --title-color: #16181D;\n  --title-weight: 700;\n}\n/* DeepSeek Harness 插件版：跟着 DeepSeek 自己的配色（--dsw-* 由插件从 DeepSeek 的页面上抄过来，深色模式也跟着变）；\n   没抄到时用和 DeepSeek 浅色界面一样的中性色 */\n[data-theme=\"dsh\"] {\n  color-scheme: var(--dsh-scheme, light);\n  --bg: var(--dsw-alias-bg-layer-1, #FFFFFF);\n  --side: var(--dsw-alias-bg-module-platform, #F5F6F7);\n  --side-title: var(--dsw-alias-label-primary, #1F2329);\n  --side-text: var(--dsw-alias-label-primary, #1F2329);\n  --side-muted: var(--dsw-alias-label-tertiary, #8A8F99);\n  --side-active-bg: var(--dsw-alias-interactive-bg-hover, #ECEEF1);\n  --side-active-text: var(--dsw-alias-label-primary, #1F2329);\n  --side-active-border: transparent;\n  --side-card: var(--dsw-alias-bg-layer-1, #FFFFFF);\n  --side-card-text: var(--dsw-alias-label-primary, #1F2329);\n  --side-btn-bg: transparent;\n  --side-btn-text: var(--dsw-alias-label-primary, #1F2329);\n  --brand: var(--dsw-alias-button-primary-fill, #1F2329);\n  --brand-dark: var(--dsw-alias-button-primary-hover, #3A3F47);\n  --on-brand: var(--dsw-alias-label-primary-foreground, #FFFFFF);\n  --tint: var(--dsw-alias-bg-module-platform, #F5F6F7);\n  --tint-border: var(--dsw-alias-border-l2, #E3E5E8);\n  --card: var(--dsw-alias-bg-layer-1, #FFFFFF);\n  --card-border: var(--dsw-alias-border-l2, #E3E5E8);\n  --text: var(--dsw-alias-label-primary, #1F2329);\n  --sub: var(--dsw-alias-label-secondary, #4E5563);\n  --muted: var(--dsw-alias-label-tertiary, #8A8F99);\n  --divider: var(--dsw-alias-border-l2, #E3E5E8);\n  --track: var(--dsw-alias-bg-module-platform, #F0F1F3);\n  --bar: var(--dsw-alias-brand-primary, #4D6BFE);\n  --bar-cost: var(--dsw-alias-state-warning-primary, #D97706);\n  --input-bg: var(--dsw-alias-bg-layer-1, #FFFFFF);\n  --placeholder: var(--dsw-alias-bg-module-platform, #F0F1F3);\n  --bubble-them: var(--dsw-alias-bg-module-platform, #F5F6F7);\n  --bubble-me: var(--dsw-alias-interactive-bg-hover, #E8EAEE);\n  --bubble-me-text: var(--dsw-alias-label-primary, #1F2329);\n  --ok-bg: var(--dsh-ok-bg, #E7F6EC); --ok-text: var(--dsw-alias-state-success-primary, #1A7F37);\n  --warn-bg: var(--dsh-warn-bg, #FDF3E1); --warn-text: var(--dsw-alias-state-warning-primary, #9A5B00);\n  --bad-bg: var(--dsh-bad-bg, #FDECEC); --bad-text: var(--dsw-alias-state-error-primary, #E5484D);\n  --neutral-bg: var(--dsw-alias-bg-module-platform, #F5F6F7); --neutral-text: var(--dsw-alias-label-secondary, #4E5563);\n  --r-card: var(--dsw-radius-lg, 12px);\n  --r-btn: var(--dsw-radius-sm, 8px);\n  --r-input: var(--dsw-radius-sm, 8px);\n  --bw: 1px;\n  --shadow-card: none;\n  --shadow-btn: none;\n  --shadow-side: none;\n  --divider-style: solid;\n  --font-title: var(--dsh-font, \"Microsoft YaHei UI\", \"PingFang SC\", sans-serif);\n  --title-color: var(--dsw-alias-label-primary, #1F2329);\n  --title-weight: 600;\n}\n[data-theme=\"dsh\"] body { font-family: var(--dsh-font, \"Microsoft YaHei UI\", \"PingFang SC\", \"Noto Sans SC\", system-ui, sans-serif); font-size: 13px; }\n[data-theme=\"dsh\"] .page-head h1 { font-size: 20px; }\n[data-theme=\"blue\"] .heart, [data-theme=\"blue\"] .cute-only { display: none !important; }\n[data-theme=\"dsh\"] .heart, [data-theme=\"dsh\"] .cute-only { display: none !important; }\n[data-theme=\"pink\"] .blue-only { display: none !important; }\n\n/* ========== 基础 ========== */\n* { box-sizing: border-box; }\nhtml, body { margin: 0; height: 100%; overflow: hidden; }\n:root { --stage-h: 860px; }\nbody {\n  /* 窗口比设计稿更宽时，舞台两边留白：左边接侧边栏的颜色，右边接内容区的颜色，看起来是一整块 */\n  background: linear-gradient(to right, var(--side) 50%, var(--bg) 50%);\n  color: var(--text);\n  font-family: \"Microsoft YaHei UI\", \"PingFang SC\", \"Noto Sans SC\", system-ui, sans-serif;\n  font-size: 14px;\n}\na { color: var(--brand); }\na:hover { color: var(--brand-dark); }\nbutton, input, select, textarea { font-family: inherit; font-size: 14px; color: var(--text); }\n.loading { padding: 40px; color: var(--muted); }\n.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }\n\n/* 固定设计尺寸的“舞台”：宽度永远是 1360，由 app.js 整体等比缩放到窗口大小，内容区自己滚动 */\n.app { display: flex; width: 1360px; height: var(--stage-h); margin: 0 auto; overflow: hidden; }\n.side {\n  flex: 0 0 240px; background: var(--side); color: var(--side-text);\n  display: flex; flex-direction: column; gap: 22px; padding: 22px 14px; height: 100%; overflow: hidden;\n}\n.main {\n  flex: 1; min-width: 0; height: 100%; overflow-y: auto; overflow-x: hidden; background: var(--bg);\n  padding: 26px 30px 40px; display: flex; flex-direction: column; gap: 20px;\n}\n.main > * { flex-shrink: 0; }\n\n/* ========== 侧边栏 ========== */\n.brand { display: flex; align-items: center; gap: 10px; padding: 4px 8px; }\n.brand-logo {\n  width: 40px; height: 40px; border-radius: 50%; background: var(--brand);\n  display: flex; align-items: center; justify-content: center; flex-shrink: 0;\n}\n[data-theme=\"blue\"] .brand-logo { border-radius: 9px; }\n.logo-word {\n  color: var(--on-brand); font-family: var(--font-title); font-weight: 800; font-size: 13px;\n  letter-spacing: 0.2px; line-height: 1; user-select: none;\n}\n.brand-name { font-family: var(--font-title); font-size: 19px; color: var(--side-title); font-weight: var(--title-weight); }\n.brand-sub { font-size: 12px; color: var(--side-muted); }\n.nav { display: flex; flex-direction: column; gap: 6px; }\n.nav button {\n  display: flex; align-items: center; gap: 10px; min-height: 46px; padding: 0 14px; width: 100%;\n  border-radius: var(--r-btn); border: var(--bw) solid transparent; background: transparent;\n  color: var(--side-text); cursor: pointer; text-align: left;\n}\n.nav button:hover { background: rgba(255,255,255,0.35); }\n[data-theme=\"blue\"] .nav button:hover { background: #1E2128; }\n.nav button[aria-current=\"page\"] {\n  background: var(--side-active-bg); color: var(--side-active-text); font-weight: 700;\n  border-color: var(--side-active-border); box-shadow: var(--shadow-side);\n}\n.nav .badge { margin-left: auto; background: var(--brand); color: var(--on-brand); font-size: 12px; padding: 1px 8px; border-radius: 999px; }\n.side-card {\n  margin-top: auto; background: var(--side-card); color: var(--side-card-text); border-radius: 20px; padding: 14px;\n  display: flex; flex-direction: column; gap: 10px; border: var(--bw) solid var(--card-border); box-shadow: var(--shadow-side);\n}\n[data-theme=\"blue\"] .side-card { border-color: transparent; border-radius: 12px; }\n.side-card .who { display: flex; align-items: center; gap: 10px; min-width: 0; }\n.side-card .name { font-weight: 700; }\n.side-card .sig { font-size: 12px; color: var(--muted); line-height: 1.5; word-break: break-all; }\n[data-theme=\"blue\"] .side-card .sig { color: var(--side-muted); }\n.side-card .login-ok { font-size: 12px; color: var(--ok-text); }\n[data-theme=\"blue\"] .side-card .login-ok { color: #7EE2A8; }\n.side-card .login-no { font-size: 12px; color: var(--warn-text); }\n[data-theme=\"blue\"] .side-card .login-no { color: #FCD34D; }\n.side-card button {\n  min-height: 42px; border-radius: var(--r-btn); border: var(--bw) solid var(--tint-border);\n  background: var(--side-btn-bg); color: var(--side-btn-text); cursor: pointer;\n}\n[data-theme=\"blue\"] .side-card button { border-color: #3A4150; }\n.side-card .login-row { display: flex; gap: 8px; }\n.side-card .login-row button { flex: 1 1 0; min-width: 0; padding: 0 6px; font-size: 13px; white-space: nowrap; }\n.side-card button:disabled { opacity: 0.5; cursor: not-allowed; }\n\n/* ========== 头像 ========== */\n.avatar {\n  border-radius: 50%; overflow: hidden; flex-shrink: 0; background: var(--tint);\n  border: var(--bw) solid var(--tint-border); display: flex; align-items: flex-end; justify-content: center;\n}\n.avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.avatar.lg { border-width: 3px; }\n\n/* ========== 通用组件 ========== */\n.page-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; }\n.page-head h1 { margin: 0; font-family: var(--font-title); font-size: 30px; font-weight: var(--title-weight); color: var(--title-color); }\n[data-theme=\"blue\"] .page-head h1 { font-size: 24px; }\n.page-head p { margin: 4px 0 0; color: var(--muted); }\n.row { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start; }\n.col { display: flex; flex-direction: column; gap: 20px; min-width: 0; }\n.grow-3 { flex: 3 1 480px; } .grow-2 { flex: 2 1 340px; } .grow-1 { flex: 1 1 420px; }\n.card {\n  background: var(--card); border: var(--bw) solid var(--card-border); border-radius: var(--r-card);\n  padding: 22px; box-shadow: var(--shadow-card); display: flex; flex-direction: column; gap: 14px; min-width: 0;\n}\n.card h2 { margin: 0; font-size: 17px; display: flex; align-items: center; gap: 6px; }\n.sub-h { margin: 8px 0 0; font-size: 14px; color: var(--brand-dark); font-weight: 700; }\n.sub-h:first-of-type { margin-top: 0; }\n.card .hint { margin: -6px 0 0; font-size: 13px; color: var(--muted); }\n.heart { width: 16px; height: 16px; fill: #F06292; flex-shrink: 0; }\n\n.btn {\n  min-height: 44px; padding: 0 18px; border-radius: var(--r-btn); border: var(--bw) solid var(--tint-border);\n  background: var(--card); color: var(--brand-dark); cursor: pointer; white-space: nowrap;\n}\n[data-theme=\"blue\"] .btn { border-color: #D5D8DD; color: var(--text); }\n.btn:hover { background: var(--tint); }\n.btn-primary { background: var(--brand); color: var(--on-brand); border-color: var(--brand); font-weight: 700; box-shadow: var(--shadow-btn); }\n.btn-primary:hover { background: var(--brand-dark); }\n.btn-primary:active { transform: translateY(2px); box-shadow: none; }\n.btn-danger { color: var(--bad-text); }\n.btn-sm { min-height: 36px; padding: 0 14px; font-size: 13px; }\n.btn:disabled { opacity: .55; cursor: not-allowed; }\n.actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }\n\n.pill { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 999px; white-space: nowrap; }\n[data-theme=\"blue\"] .pill { border-radius: 6px; }\n.pill.ok { background: var(--ok-bg); color: var(--ok-text); }\n.pill.warn { background: var(--warn-bg); color: var(--warn-text); }\n.pill.bad { background: var(--bad-bg); color: var(--bad-text); }\n.pill.neutral { background: var(--neutral-bg); color: var(--neutral-text); }\n.pill.brand { background: var(--tint); color: var(--brand-dark); }\n.pill.big { font-size: 13px; padding: 7px 14px; }\n\n.alert {\n  display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 18px;\n  border-radius: var(--r-card); background: var(--warn-bg); color: var(--warn-text); border: var(--bw) solid var(--warn-text);\n}\n\n/* 表单 */\n.field { display: flex; flex-direction: column; gap: 6px; min-width: 0; }\n.field label, .field .label { font-size: 13px; color: var(--sub); }\n.field small { font-size: 12px; color: var(--muted); }\n.input, select.input, textarea.input {\n  min-height: 44px; padding: 0 14px; border: var(--bw) solid var(--tint-border); border-radius: var(--r-input);\n  background: var(--input-bg); width: 100%;\n}\n[data-theme=\"blue\"] .input { border-color: #D5D8DD; }\ntextarea.input { padding: 10px 14px; line-height: 1.7; resize: vertical; min-height: 84px; }\n.input:focus { outline: 2px solid var(--brand); outline-offset: 1px; }\n.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }\n.grid-sm { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 14px; }\ninput[type=\"range\"] { width: 100%; accent-color: var(--brand); }\ninput[type=\"checkbox\"], input[type=\"radio\"] { width: 20px; height: 20px; accent-color: var(--brand); }\n.range-ends { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); }\n.toggle-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 48px; border-top: var(--bw) var(--divider-style) var(--divider); }\n.toggle-row:first-of-type { border-top: 0; }\n\n.chips { display: flex; flex-wrap: wrap; gap: 8px; }\n.chip {\n  min-height: 38px; padding: 0 16px; border-radius: 999px; border: var(--bw) solid var(--divider);\n  background: var(--card); color: var(--sub); cursor: pointer; display: inline-flex; align-items: center; gap: 4px;\n}\n.chip[aria-pressed=\"true\"] { background: var(--tint); border-color: var(--tint-border); color: var(--brand-dark); font-weight: 700; }\n.chip.add { border-style: dashed; border-color: var(--side-muted); }\n.chip.on { background: var(--tint); border-color: var(--tint-border); color: var(--brand-dark); font-weight: 700; }\n.chip small { font-size: 11px; color: var(--muted); margin-left: 2px; }\n\n/* 翻页 */\n.pager-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;\n  margin-top: 12px; padding-top: 12px; border-top: 1px var(--divider-style) var(--divider); }\n.pager { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }\n.pager-info { font-size: 13px; color: var(--muted); padding: 0 6px; }\n.btn-link { border-color: transparent; background: transparent; color: var(--brand); box-shadow: none; }\n.btn-link:hover { text-decoration: underline; }\n\n/* 历史记录 */\n.hist-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }\n.hist-date { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }\n.hist-date input[type=\"date\"] { width: 170px; min-height: 36px; }\n.hist-kind { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--sub); }\n.hist-kind select { min-height: 36px; width: auto; }\n.feed .t { white-space: nowrap; }\n.chip .x { border: 0; background: transparent; color: var(--muted); font-size: 16px; cursor: pointer; width: 28px; height: 28px; }\n\n/* ========== 仪表盘 ========== */\n.hello {\n  display: flex; flex-wrap: wrap; align-items: center; gap: 20px; background: var(--tint);\n  border: var(--bw) solid var(--card-border); border-radius: 28px; padding: 18px 26px; box-shadow: var(--shadow-card);\n}\n.hello .bubble-box {\n  flex: 1 1 320px; background: var(--card); border: var(--bw) solid var(--tint-border); border-radius: 22px; padding: 16px 20px;\n  display: flex; flex-direction: column; gap: 6px;\n}\n.hello .hi { font-family: var(--font-title); font-size: 20px; color: var(--brand); }\n.tiles { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; }\n.tile { background: var(--card); border: var(--bw) solid var(--card-border); border-radius: 20px; padding: 13px 14px; box-shadow: var(--shadow-card); display: flex; flex-direction: column; gap: 8px; min-width: 0; }\n[data-theme=\"blue\"] .tile { border-radius: 12px; }\n.tile .k { font-size: 13px; color: var(--muted); }\n.tile .v { display: flex; align-items: baseline; gap: 4px; }\n.tile .v b { font-size: 24px; }\n.tile .v span { color: var(--muted); }\n.bar { height: 8px; background: var(--track); border-radius: 999px; overflow: hidden; }\n.bar > i { display: block; height: 100%; background: var(--bar); border-radius: 999px; }\n.bar.cost > i { background: var(--bar-cost); }\n\n.feed { list-style: none; margin: 0; padding: 0; }\n.feed li { display: flex; align-items: flex-start; gap: 14px; padding: 13px 0; border-top: 1px var(--divider-style) var(--divider); }\n.feed li:first-child { border-top: 0; }\n.feed .t { font-size: 13px; color: var(--muted); min-width: 42px; flex-shrink: 0; padding-top: 3px; }\n.feed .body { display: flex; flex-direction: column; gap: 4px; min-width: 0; }\n.feed .body span:last-child { font-size: 13px; color: var(--muted); word-break: break-all; }\n.empty { color: var(--muted); padding: 18px 0; text-align: center; }\n.frames { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }\n.frames div { aspect-ratio: 3 / 4; background: var(--placeholder); border-radius: 14px; display: flex; align-items: flex-end; justify-content: center; padding-bottom: 6px; font-size: 12px; color: var(--sub); }\n.frames div { text-align: center; }\n.frames .shot { padding: 0; overflow: hidden; background: #000; align-items: center; }\n.frames .shot img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.todo-item { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 14px; background: var(--warn-bg); border-radius: 16px; }\n\n/* ========== 消息中心 ========== */\n.tabs { display: flex; flex-wrap: wrap; gap: 8px; }\n.tabs button { min-height: 40px; padding: 0 18px; border-radius: 999px; border: var(--bw) solid var(--tint-border); background: var(--card); color: var(--sub); cursor: pointer; }\n[data-theme=\"blue\"] .tabs button { border-color: #D5D8DD; }\n.tabs button[aria-selected=\"true\"] { background: var(--brand); border-color: var(--brand); color: var(--on-brand); font-weight: 700; }\n.msg-list { padding: 8px; gap: 4px; }\n.msg-item { display: flex; gap: 12px; padding: 14px; border-radius: 18px; cursor: pointer; border: 0; background: transparent; text-align: left; width: 100%; }\n[data-theme=\"blue\"] .msg-item { border-radius: 8px; }\n.msg-item:hover { background: var(--bubble-them); }\n.msg-item[aria-current=\"true\"] { background: var(--tint); }\n.msg-item .who { display: flex; justify-content: space-between; gap: 8px; }\n.msg-item .who b { font-size: 14px; }\n.msg-item .who span { font-size: 12px; color: var(--muted); white-space: nowrap; }\n.msg-item .txt { font-size: 13px; color: var(--sub); word-break: break-all; }\n.letter { width: 42px; height: 42px; border-radius: 50%; background: var(--tint-border); display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-weight: 700; color: var(--text); }\n.chat { display: flex; flex-direction: column; gap: 12px; }\n.u-avatar { position: relative; border-radius: 50%; overflow: hidden; flex-shrink: 0; background: var(--tint);\n  display: inline-flex; align-items: center; justify-content: center; border: 2px solid var(--tint-border); }\n.u-avatar img { width: 100%; height: 100%; object-fit: cover; position: relative; z-index: 1; }\n.u-avatar b { position: absolute; font-weight: 700; color: var(--brand-dark); }\n.u-card { display: flex; align-items: center; gap: 14px; padding: 12px 14px; border-radius: 16px; background: var(--bubble-them); }\n[data-theme=\"blue\"] .u-card { border-radius: 10px; }\n.u-info { display: flex; flex-direction: column; gap: 3px; min-width: 0; flex: 1; font-size: 13px; color: var(--sub); }\n.u-info b { font-size: 15px; color: var(--text); }\n.chat .them, .chat .me { display: flex; gap: 10px; align-items: flex-start; }\n.chat .me { flex-direction: row-reverse; }\n.chat .bubble { padding: 10px 16px; font-size: 14px; line-height: 1.7; max-width: 80%; word-break: break-all; }\n.chat .them .bubble { background: var(--bubble-them); border-radius: 6px 18px 18px 18px; }\n.chat .me .bubble { background: var(--bubble-me); color: var(--bubble-me-text); border-radius: 18px 6px 18px 18px; }\n[data-theme=\"blue\"] .chat .them .bubble { border-radius: 4px 12px 12px 12px; }\n[data-theme=\"blue\"] .chat .me .bubble { border-radius: 12px 4px 12px 12px; }\n.meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 12px; padding: 14px 16px; background: var(--bubble-them); border-radius: 18px; margin: 0; }\n.meta dt { font-size: 12px; color: var(--muted); }\n\n/* ========== 提示框 ========== */\n.modal-backdrop {\n  position: fixed; inset: 0; z-index: 100; background: rgba(74, 31, 53, 0.35);\n  display: flex; align-items: center; justify-content: center; padding: 24px;\n}\n[data-theme=\"blue\"] .modal-backdrop { background: rgba(22, 24, 29, 0.45); }\n.modal {\n  width: min(460px, 100%); background: var(--card); color: var(--text); border: var(--bw) solid var(--card-border);\n  border-radius: var(--r-card); box-shadow: var(--shadow-card); padding: 26px 26px 22px;\n  display: flex; flex-direction: column; gap: 14px; text-align: left;\n}\n.modal h2 { margin: 0; font-family: var(--font-title); font-weight: var(--title-weight); font-size: 22px; color: var(--title-color); }\n.modal p { margin: 0; line-height: 1.8; font-size: 15px; }\n.modal.urgent { border: 3px solid var(--warn-text); box-shadow: 0 10px 40px rgba(0, 0, 0, 0.25); }\n.modal.urgent h2 { color: var(--warn-text); font-size: 24px; }\n.modal.urgent p { font-size: 16px; }\n.urgent-tag { align-self: flex-start; font-size: 12px; font-weight: 700; padding: 3px 10px; border-radius: 999px;\n  background: var(--warn-text); color: #fff; }\n.modal.wide { width: min(640px, 100%); max-height: calc(var(--stage-h) * 0.86); overflow: hidden; }\n.feed .body .more { color: var(--brand); font-size: 12px; }\n.modal-body { overflow-y: auto; display: flex; flex-direction: column; gap: 14px; min-height: 0; }\n.modal.wide .actions { flex-shrink: 0; }\n.dt { display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 18px; background: var(--bg-soft, var(--tint)); }\n[data-theme=\"blue\"] .dt { border-radius: 10px; background: #F7F8FA; }\n.dt + .dt { margin-top: 2px; }\n.dt-video { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 13px; color: var(--sub); }\n.dt-video span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }\n.dt-col { display: flex; flex-direction: column; gap: 4px; min-width: 0; }\n.chat .me .dt-col { align-items: flex-end; }\n.dt-who { font-size: 12px; color: var(--muted); }\n.dt-note { margin: 0; font-size: 13px; color: var(--sub); line-height: 1.7; }\n.dt-time { font-size: 12px; color: var(--muted); text-align: right; }\n.tile-btn { font: inherit; color: inherit; text-align: left; cursor: pointer; }\n.tile-btn:hover { border-color: var(--brand); }\n.tile .k { display: flex; justify-content: space-between; gap: 6px; white-space: nowrap; }\n.more { font-size: 12px; color: var(--brand); margin-left: 8px; white-space: nowrap; }\n.body-btn { font: inherit; color: inherit; background: none; border: 0; padding: 0; text-align: left; cursor: pointer; }\n.body-btn:hover > span:first-child { color: var(--brand-dark); }\n.modal-mascot { width: 84px; height: 84px; align-self: center; border-radius: 50%; background: var(--tint); border: 3px solid var(--tint-border); }\n.meta dd { margin: 4px 0 0; }\n\n/* ========== 人设 ========== */\n.avatar-box { display: flex; align-items: center; gap: 16px; padding: 14px; background: var(--tint); border-radius: 20px; }\n.try-box { display: flex; flex-direction: column; gap: 12px; padding: 14px; background: var(--bubble-them); border: var(--bw) dashed var(--card-border); border-radius: 20px; min-height: 220px; max-height: 380px; overflow: auto; }\n\n/* ========== 模型 ========== */\n.prov { display: flex; align-items: center; gap: 12px; min-height: 52px; padding: 0 14px; border-radius: 18px; border: var(--bw) solid transparent; cursor: pointer; }\n.prov.sel { background: var(--tint); border-color: var(--tint-border); font-weight: 700; }\n[data-theme=\"blue\"] .prov { border-radius: 8px; }\n.task-row { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 0; border-top: var(--bw) var(--divider-style) var(--divider); }\n.task-row .what { flex: 1 1 220px; display: flex; flex-direction: column; gap: 2px; }\n.task-row .what small { font-size: 12px; color: var(--muted); }\n.task-row select { flex: 1 1 180px; }\n\n/* ========== 提示 ========== */\n.toast {\n  position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%) translateY(20px); opacity: 0; pointer-events: none;\n  background: var(--text); color: #fff; padding: 12px 20px; border-radius: 999px; transition: all .25s; max-width: 900px; z-index: 99;\n}\n.toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }\n.toast.err { background: var(--bad-text); }\n\n/* 不再按窗口宽度重新排版：整个界面由 app.js 等比缩放，任何窗口大小下布局都一样 */\n\n/* ========== 心情 ========== */\n.mood-card {\n  flex: 0 0 300px; background: var(--card); border: 2px solid var(--mc); border-radius: 22px; padding: 14px 16px;\n  display: flex; flex-direction: column; gap: 7px; box-shadow: 0 6px 18px color-mix(in srgb, var(--mc) 18%, transparent);\n}\n[data-theme=\"blue\"] .mood-card { border-radius: 12px; }\n.mood-top { display: flex; align-items: center; gap: 12px; }\n.mood-emoji { font-size: 38px; line-height: 1; animation: moodbob 2.4s ease-in-out infinite; }\n@keyframes moodbob { 50% { transform: translateY(-3px) rotate(-4deg); } }\n.mood-k { font-size: 12px; color: var(--muted); }\n.mood-name { font-family: var(--font-title); font-size: 22px; color: var(--mc); font-weight: 800; }\n.mood-bar { height: 7px; border-radius: 999px; background: var(--track); overflow: hidden; }\n.mood-bar i { display: block; height: 100%; background: var(--mc); border-radius: 999px; }\n.mood-line { font-size: 14px; color: var(--text); }\n.mood-why { font-size: 12px; color: var(--muted); }\n.mood-hist { display: flex; flex-wrap: wrap; gap: 6px; }\n.mood-hist span { font-size: 11px; color: var(--sub); background: var(--bubble-them); border-radius: 999px; padding: 2px 8px; }\n.wish-alert { background: var(--tint); border-color: var(--tint-border); color: var(--brand-dark); }\n.modal p { white-space: pre-line; }\n\n/* ========== 好友下拉框 ========== */\n.fr-select { position: relative; }\n.fr-toggle { width: 100%; justify-content: space-between; }\n.fr-panel { margin-top: 6px; max-height: 260px; overflow-y: auto; border: var(--bw) solid var(--card-border); border-radius: 14px; background: var(--card); padding: 6px; display: flex; flex-direction: column; gap: 2px; }\n.fr-opt { display: flex; align-items: center; gap: 10px; padding: 7px 8px; border-radius: 10px; cursor: pointer; }\n.fr-opt:hover { background: var(--bubble-them); }\n.fr-opt img, .fr-opt .letter { width: 32px; height: 32px; border-radius: 50%; object-fit: cover; flex-shrink: 0; }\n.fr-opt span { display: flex; flex-direction: column; }\n.fr-opt small { color: var(--muted); font-size: 12px; }\n.fr-tags-box { display: flex; flex-direction: column; gap: 8px; }\n.fr-tag { display: flex; align-items: center; gap: 10px; }\n.fr-tag b { width: 110px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }\n\n/* ========== 作品 ========== */\n.draft-item .d-cover { width: 54px; height: 72px; border-radius: 10px; overflow: hidden; background: var(--placeholder); display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: 22px; }\n.draft-item .d-cover img { width: 100%; height: 100%; object-fit: cover; }\n.d-editor .me { display: flex; gap: 10px; align-items: flex-start; }\n.d-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }\n.d-media { position: relative; border-radius: 12px; overflow: hidden; background: var(--placeholder); aspect-ratio: 3 / 4; }\n.d-media img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.d-video { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; font-size: 28px; padding: 8px; text-align: center; }\n.d-video span { font-size: 11px; word-break: break-all; color: var(--sub); }\n.d-src { position: absolute; left: 6px; top: 6px; font-size: 11px; background: rgba(255,255,255,.88); color: var(--brand-dark); border-radius: 999px; padding: 2px 7px; }\n.d-ops { position: absolute; left: 0; right: 0; bottom: 0; display: flex; justify-content: center; gap: 4px; padding: 6px; background: linear-gradient(transparent, rgba(0,0,0,.35)); }\n.d-ops .btn { min-height: 26px; padding: 0 8px; }\n.d-cards-edit summary { cursor: pointer; color: var(--brand-dark); font-weight: 700; }\n.d-cards-edit { display: flex; flex-direction: column; gap: 8px; }\n.decl { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--sub); }\n\n/* ========== 桌宠 ========== */\n.pet-grid { width: 100%; border-radius: 16px; border: var(--bw) solid var(--card-border); background: #fff5fa; }\n.calib-wrap { display: flex; gap: 16px; align-items: flex-start; }\n.calib { position: relative; width: 340px; flex-shrink: 0; background: repeating-conic-gradient(#f3eef1 0 25%, #fff 0 50%) 50% / 20px 20px; border-radius: 14px; overflow: hidden; user-select: none; touch-action: none; }\n.calib img { width: 100%; display: block; pointer-events: none; }\n.calib-svg { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }\n.calib-svg g line { stroke: rgba(240, 98, 146, 0.28); stroke-linecap: round; }\n.calib-svg .neckline { stroke: #2f5bea; stroke-width: 0.4; stroke-dasharray: 1.5 1; }\n.calib-svg .hipline { stroke: #e07a1f; stroke-width: 0.4; stroke-dasharray: 1.5 1; }\n.joint { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border-radius: 50%; border: 3px solid #fff; cursor: grab; padding: 0; box-shadow: 0 1px 4px rgba(0,0,0,.35); }\n.joint:active { cursor: grabbing; transform: scale(1.2); }\n.j-l { background: #f06292; } .j-r { background: #4f8df5; } .j-c { background: #f5b031; }\n.jlegend { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--sub); }\n.jl { display: flex; align-items: center; gap: 6px; }\n.jl i { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }\n\n.rig-pick { display: flex; flex-wrap: wrap; gap: 8px; }\n.bubble-colors { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; }\n.bubble-colors label { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--sub); }\n.bubble-colors input[type=\"color\"] { width: 40px; height: 30px; padding: 0; border: 1px solid var(--card-border); border-radius: 8px; background: none; cursor: pointer; }\n.bubble-preview { align-self: flex-start; padding: 10px 18px; border: 4px solid; border-radius: 20px; font-family: var(--font-title); font-size: 17px; box-shadow: 0 0 0 2px #fff inset; }\n\n/* 文字卡片背景 */\n.bg-tiles { display: flex; flex-wrap: wrap; gap: 10px; }\n.bg-wrap { position: relative; }\n.bg-tile { width: 72px; height: 96px; border-radius: 12px; border: 2px solid var(--divider); background: var(--card);\n  padding: 0; overflow: hidden; cursor: pointer; display: flex; align-items: center; justify-content: center;\n  font-size: 12px; color: var(--sub); line-height: 1.3; text-align: center; }\n.bg-tile img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.bg-tile.builtin { background: linear-gradient(180deg, #FFE4EE, #FFF6FA); color: var(--brand-dark); }\n.bg-tile.add { border-style: dashed; color: var(--brand); padding: 6px; }\n.bg-tile.on { border-color: var(--brand); box-shadow: 0 0 0 3px var(--tint); }\n.bg-tile:focus-visible { outline: 3px solid var(--brand); outline-offset: 2px; }\n.bg-x { position: absolute; top: -8px; right: -8px; width: 24px; height: 24px; border-radius: 50%; border: 0;\n  background: var(--card); color: var(--muted); box-shadow: 0 1px 4px rgba(0,0,0,.18); cursor: pointer; font-size: 12px; }\n.bg-x:hover { color: var(--bad, #d33); }\n\n/* 时间选择：时 : 分 两个数字块，点开直接点数字 */\n.tp { position: relative; display: inline-flex; align-items: center; gap: 6px; }\n.tp-part { min-width: 56px; height: 44px; padding: 0 10px; border: var(--bw) solid var(--card-border); border-radius: var(--r-input);\n  background: var(--input-bg); color: var(--text); font-size: 20px; font-weight: 700; letter-spacing: 1px; cursor: pointer;\n  font-variant-numeric: tabular-nums; }\n.tp-part:hover, .tp-part[aria-expanded=\"true\"] { border-color: var(--brand); color: var(--brand); }\n.tp-part:focus-visible, .tp-num:focus-visible { outline: 3px solid var(--brand); outline-offset: 2px; }\n.tp-colon { font-size: 22px; font-weight: 700; color: var(--muted); }\n.tp-unit { font-size: 12px; color: var(--muted); margin-left: 2px; }\n.tp-pop { position: absolute; top: calc(100% + 8px); left: 0; z-index: 50; background: var(--card);\n  border: var(--bw) solid var(--card-border); border-radius: 16px; padding: 10px 12px 12px;\n  box-shadow: 0 10px 28px rgba(0, 0, 0, .12); }\n.tp-title { font-size: 12px; color: var(--muted); margin: 0 2px 8px; }\n.tp-grid { display: grid; gap: 4px; }\n.tp-hours .tp-grid { grid-template-columns: repeat(6, 40px); }\n.tp-mins .tp-grid { grid-template-columns: repeat(10, 34px); }\n.tp-num { height: 32px; border: 0; border-radius: 8px; background: transparent; color: var(--text); cursor: pointer;\n  font-size: 14px; font-variant-numeric: tabular-nums; }\n.tp-num:hover { background: var(--tint); color: var(--brand-dark); }\n.tp-num.on { background: var(--brand); color: var(--on-brand); font-weight: 700; }\n\n/* 滚动条：跟着主题换颜色（细一点、圆头，不再是系统的灰色粗条） */\n/* 注意：不写标准的 scrollbar-color / scrollbar-width——新版内核里写了它们，下面这些圆角、悬停效果就不生效了 */\n::-webkit-scrollbar { width: 10px; height: 10px; }\n::-webkit-scrollbar-track { background: transparent; }\n::-webkit-scrollbar-thumb { background: var(--scroll-thumb, var(--tint-border)); border-radius: 999px;\n  border: 3px solid transparent; background-clip: padding-box; }\n::-webkit-scrollbar-thumb:hover { background: var(--scroll-thumb-hover, var(--bar)); border: 2px solid transparent;\n  background-clip: padding-box; }\n::-webkit-scrollbar-corner { background: transparent; }\n.main::-webkit-scrollbar-track { background: var(--bg); }\n.side ::-webkit-scrollbar-thumb, .side::-webkit-scrollbar-thumb { background: var(--side-active-border, var(--tint-border));\n  background-clip: padding-box; }\n\n/* 设置 → 关于：开源组件表 */\n.oss-title { margin: 14px 0 4px; font-size: 15px; }\n.oss-table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }\n.oss-table th, .oss-table td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--tint-border, rgba(0,0,0,.08)); vertical-align: top; }\n.oss-table th { color: var(--muted); font-weight: 600; }\n.oss-table td:first-child { white-space: nowrap; font-weight: 600; }\n\n/* 消息中心：和同一个人的最近对话 */\n.chat.talk { max-height: 420px; overflow-y: auto; padding: 4px 6px 4px 2px; gap: 16px; }\n.talk-turn { display: flex; flex-direction: column; gap: 8px; padding: 10px; border-radius: 16px; border: var(--bw) solid transparent; }\n.talk-turn.sel { background: var(--tint); border-color: var(--divider); }\n.talk-meta { align-self: center; border: 0; background: transparent; color: var(--muted); font-size: 12px; cursor: pointer; padding: 4px 10px; min-height: 28px; border-radius: 999px; font-family: inherit; }\n.talk-meta:hover { background: var(--bubble-them); color: var(--text); }\n.talk-meta:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }\n/* 规则页里一条条可以增删的设置（关键字自动回复、主人） */\n.list-row { display: flex; flex-direction: column; gap: 10px; padding: 14px; border: var(--bw) solid var(--divider); border-radius: 16px; }\n[data-theme=\"blue\"] .list-row, [data-theme=\"blue\"] .talk-turn { border-radius: 8px; }\n.table-wrap { overflow-x: auto; }\n.mem-table td { vertical-align: top; }\n\n/* 她的声音：读回来的音色列表 */\n.voice-list { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 4px; max-height: 220px; overflow: auto; }\n\n/* 主人：从互关好友里选 */\n.own-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }\n.own-avatar { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; flex-shrink: 0; background: var(--tint); }\n.own-avatar.letter { display: inline-flex; align-items: center; justify-content: center; font-weight: 700; color: var(--brand-dark); }\n.own-who { display: flex; flex-direction: column; min-width: 0; margin-right: auto; }\n.own-who b { font-size: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }\n.own-who small { color: var(--muted); font-size: 12px; }\n\n/* 作品里的图片 / 视频：点开预览 */\n.d-open { all: unset; box-sizing: border-box; display: block; width: 100%; height: 100%; cursor: zoom-in; position: relative; }\n.d-open.d-video { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; padding: 8px; text-align: center; cursor: pointer; }\n.d-open.d-video span { font-size: 11px; word-break: break-all; color: var(--sub); }\n.d-open:focus-visible { outline: 3px solid var(--brand); outline-offset: -3px; }\n.d-open img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.d-zoom { position: absolute; right: 6px; top: 6px; font-size: 11px; background: rgba(0,0,0,.55); color: #fff; border-radius: 999px; padding: 2px 7px; opacity: 0; transition: opacity .15s; }\n.d-open:hover .d-zoom, .d-open:focus-visible .d-zoom { opacity: 1; }\n.d-open.d-video .d-play { width: 54px; height: 54px; border-radius: 50%; background: var(--brand); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 22px; padding-left: 4px; box-sizing: border-box; box-shadow: 0 4px 14px rgba(0,0,0,.18); transition: transform .15s; }\n.d-open.d-video:hover .d-play { transform: scale(1.06); }\n\n.lightbox { position: fixed; inset: 0; z-index: 1200; background: rgba(20, 12, 18, .95); display: flex; flex-direction: column; color: #fff; }\n.lb-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 18px; font-size: 15px; flex-shrink: 0; }\n.lb-top .actions { gap: 8px; }\n.lb-stage { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; gap: 10px; padding: 0 12px 18px; }\n.lb-body { flex: 1; min-width: 0; height: 100%; display: flex; align-items: center; justify-content: center; }\n.lb-body img, .lb-body video { max-width: 100%; max-height: 100%; border-radius: 12px; background: #000; box-shadow: 0 10px 40px rgba(0,0,0,.45); }\n.lb-body img { background: #fff; }\n.lb-audio { display: flex; flex-direction: column; align-items: center; gap: 18px; width: min(520px, 100%); background: rgba(255,255,255,.08); border-radius: 18px; padding: 28px 22px; }\n.lb-audio audio { width: 100%; }\n.lb-note { font-size: 54px; line-height: 1; }\n.lb-msg { display: flex; flex-direction: column; align-items: center; gap: 14px; font-size: 16px; text-align: center; }\n.lb-nav { flex-shrink: 0; width: 48px; height: 72px; border-radius: 14px; border: 0; background: rgba(255,255,255,.14); color: #fff; font-size: 34px; line-height: 1; cursor: pointer; }\n.lb-nav:hover:not(:disabled) { background: rgba(255,255,255,.28); }\n.lb-nav:disabled { opacity: .25; cursor: default; }\n.lb-nav:focus-visible { outline: 3px solid #fff; }\n\n/* 作品形式：三选一 */\n.seg { display: flex; gap: 8px; flex-wrap: wrap; }\n\n/* 其他功能：任务列表 */\n.job-list { list-style: none; margin: 4px 0 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }\n.job { border: var(--bw) solid var(--divider); border-radius: var(--r-input); padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; }\n.job-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }\n.job-title { flex: 1 1 200px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }\n/* 分成几大步的任务（剪视频）：一步步列出来，做完打勾，正在做的那步标出来、写清楚在做什么、做了多久 */\n.job-steps { list-style: none; margin: 2px 0 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }\n.job-step { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); flex-wrap: wrap; }\n.job-step.done, .job-step.active { color: var(--text); }\n.job-step.active { font-weight: 700; }\n.job-step.failed { color: var(--bad-text); font-weight: 700; }\n.job-step-dot { display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%;\n  font-size: 11px; border: 1.5px solid var(--divider); flex: none; background: var(--card); }\n.job-step.done .job-step-dot { background: var(--ok-bg); color: var(--ok-text); border-color: transparent; }\n.job-step.active .job-step-dot { background: var(--brand); color: var(--on-brand); border-color: var(--brand); }\n.job-step.failed .job-step-dot { background: var(--bad-bg); color: var(--bad-text); border-color: transparent; }\n.job-step small { font-weight: 400; color: var(--muted); flex: 1 1 100%; padding-left: 28px; }\n.job .actions { margin: 0; flex-wrap: wrap; }\n.job .actions .btn { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }\n\n/* v0.4：自检卡、日报、成长、存储空间 */\n.hello-links { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 4px; }\n.growth-chip { border: 0; cursor: pointer; }\n.doctor .doc-card { border: var(--bw) solid var(--tint-border); border-radius: var(--r-input); padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; background: var(--tint); }\n.doctor .doc-title { font-weight: 700; }\n.doctor .doc-ev { margin: 0; font: inherit; font-size: 12px; color: var(--muted); white-space: pre-wrap; word-break: break-all; max-height: 96px; overflow: auto; }\n.doctor .actions { margin: 0; }\n.md { line-height: 1.75; max-height: 60vh; overflow: auto; padding-right: 6px; }\n.md h2 { font-size: 18px; margin: 4px 0 8px; }\n.md h3 { margin: 14px 0 4px; }\n.md p { margin: 4px 0; }\n.md-list { margin: 4px 0; padding-left: 20px; }\n.md-list li.sub { list-style: circle; margin-left: 18px; color: var(--muted); font-size: 13px; }\n.link-btn { border: 0; background: none; padding: 0; color: var(--brand-dark); text-decoration: underline; cursor: pointer; font: inherit; word-break: break-all; text-align: left; }\n.growth-head { display: flex; gap: 14px; align-items: center; }\n.growth-lv { font-size: 26px; font-weight: 800; color: var(--brand); white-space: nowrap; }\n.xp-bar { height: 10px; border-radius: 999px; background: var(--tint); border: var(--bw) solid var(--tint-border); overflow: hidden; margin: 6px 0 2px; }\n.xp-bar span { display: block; height: 100%; background: var(--brand); border-radius: 999px; }\n.stage-list { display: flex; gap: 6px; list-style: none; margin: 0; padding: 0; flex-wrap: wrap; }\n.stage-list li { flex: 1 1 100px; border: var(--bw) dashed var(--tint-border); border-radius: var(--r-input); padding: 6px 8px; display: flex; flex-direction: column; font-size: 12px; color: var(--muted); }\n.stage-list li b { font-size: 13px; }\n.stage-list li.done { background: var(--tint); border-style: solid; }\n.stage-list li.now { border: 2px solid var(--brand); color: var(--brand-dark); background: var(--tint); }\n.stat-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 8px; }\n.stat-grid .stat { border: var(--bw) solid var(--divider); border-radius: var(--r-input); padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; }\n.stat-grid .stat b { font-size: 18px; }\n.stat-grid .stat small { color: var(--muted); font-size: 12px; }\n\n/* =====================================================================\n   DeepSeek Harness 插件版：设计层\n   每个页面是 DeepSeek 设置里的一个标签页（没有左边菜单栏）。样式按 DeepSeek Harness 自己的规范来：\n   - 颜色全用 DeepSeek 的语义变量 --dsw-alias-*（插件从 DeepSeek 页面上抄进来，浅色 / 深色跟着变）；\n   - 细边框、分隔线一律 0.5px；圆角 8（控件）/ 12（卡片）/ 16（弹窗）；\n   - 字号成对给行高：页面说明 13/20，分组标题 14/22 半粗，正文 13/20，次要说明 12/18，标签 11/18；\n   - 控件高 32，输入框高 34；开关代替勾选框；浮层不加边框、只用阴影。\n   ===================================================================== */\n.aiw-in-dsh {\n  --h: 0.5px solid var(--dsw-alias-border-l2, #E3E5E8);\n  --h-strong: 0.5px solid var(--dsw-alias-border-l4, #C9CDD4);\n  --r-s: var(--dsw-radius-sm, 8px);\n  --r-m: var(--dsw-radius-md, 12px);\n  --r-l: var(--dsw-radius-lg, 16px);\n  --accent: var(--dsw-alias-brand-primary, #4D6BFE);\n  --surface: var(--dsw-alias-bg-layer-1, #FFFFFF);\n  --sunk: var(--dsw-alias-bg-module-platform, #F5F6F7);\n  --hover: var(--dsw-alias-interactive-bg-hover, #EEF0F2);\n  --fg: var(--dsw-alias-label-primary, #1F2329);\n  --fg2: var(--dsw-alias-label-secondary, #4E5563);\n  --fg3: var(--dsw-alias-label-tertiary, #8A8F99);\n  --elev: var(--dsw-elevation-panel, 0 0 0 0.5px rgba(0,0,0,.08), 0 8px 24px rgba(0,0,0,.10));\n  --elev-hi: var(--dsw-elevation-prominent, 0 0 0 0.5px rgba(0,0,0,.08), 0 16px 48px rgba(0,0,0,.16));\n  --ease: cubic-bezier(.2, .7, .2, 1);\n}\n/* 页面融进 DeepSeek 的设置面板：不画自己的底色，内容区自己滚动 */\n.aiw-in-dsh, .aiw-in-dsh body, .aiw-in-dsh .app, .aiw-in-dsh .main { background: transparent; }\n.aiw-in-dsh body { color: var(--fg); font-size: 13px; line-height: 20px; -webkit-font-smoothing: antialiased; }\n.aiw-in-dsh .app { width: var(--stage-w, 1120px); }\n.aiw-in-dsh .side { display: none; }\n.aiw-in-dsh .main { padding: 4px 2px 32px; gap: 16px; scrollbar-width: thin; scrollbar-color: var(--dsw-alias-border-l3, #D5D8DD) transparent; }\n.aiw-in-dsh .main::-webkit-scrollbar { width: 8px; }\n.aiw-in-dsh .main::-webkit-scrollbar-thumb { background: var(--dsw-alias-border-l3, #D5D8DD); border-radius: 999px; corner-shape: round; }\n\n/* 页面头：标签页已经写了页面名字，这里只留一句说明和这一页的操作按钮 */\n[data-theme=\"dsh\"] .page-head { align-items: flex-start; gap: 12px; padding: 2px 0 4px; }\n[data-theme=\"dsh\"] .page-head h1 { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }\n[data-theme=\"dsh\"] .page-head p { margin: 0; font-size: 13px; line-height: 20px; color: var(--fg3); max-width: 640px; }\n[data-theme=\"dsh\"] .page-head > div:first-child { flex: 1 1 280px; min-width: 0; }\n[data-theme=\"dsh\"] .row, [data-theme=\"dsh\"] .col { gap: 16px; }\n\n/* 卡片 = 一个分组：标题 14/22 半粗，说明 12/18，里面的设置项一行一个、细线分开 */\n[data-theme=\"dsh\"] .card {\n  background: var(--surface); border: var(--h); border-radius: var(--r-m); box-shadow: none;\n  padding: 16px 20px; gap: 12px; transition: border-color .15s var(--ease);\n}\n[data-theme=\"dsh\"] .card h2 { font-size: 14px; line-height: 22px; font-weight: 600; color: var(--fg); gap: 8px; }\n[data-theme=\"dsh\"] .card h3, [data-theme=\"dsh\"] .sub-h { font-size: 13px; line-height: 20px; font-weight: 600; color: var(--fg); margin: 4px 0 0; }\n[data-theme=\"dsh\"] .card .hint, [data-theme=\"dsh\"] .hint { font-size: 12px; line-height: 18px; color: var(--fg3); margin: -4px 0 0; }\n[data-theme=\"dsh\"] .card p { line-height: 20px; }\n[data-theme=\"dsh\"] .empty { color: var(--fg3); font-size: 13px; padding: 20px 0; }\n\n/* 设置项：左边名字 / 说明，右边控件；行与行之间 0.5px 细线 */\n[data-theme=\"dsh\"] .toggle-row { min-height: 44px; padding: 6px 0; border-top: var(--h); gap: 16px; font-size: 13px; line-height: 20px; color: var(--fg); }\n[data-theme=\"dsh\"] .toggle-row:first-of-type { border-top: 0; }\n[data-theme=\"dsh\"] .toggle-row > span, [data-theme=\"dsh\"] .toggle-row > label { flex: 1 1 auto; min-width: 0; }\n[data-theme=\"dsh\"] .field label, [data-theme=\"dsh\"] .field .label { font-size: 12px; line-height: 18px; color: var(--fg2); font-weight: 500; }\n[data-theme=\"dsh\"] .field small { font-size: 12px; line-height: 18px; color: var(--fg3); }\n\n/* 开关：设置项里的勾选框画成 DeepSeek 的开关 */\n[data-theme=\"dsh\"] .toggle-row input[type=\"checkbox\"] {\n  appearance: none; -webkit-appearance: none; flex: none; width: 36px; height: 20px; margin: 0; border-radius: 999px; corner-shape: round;\n  background: var(--dsw-alias-border-l3, #D5D8DD); position: relative; cursor: pointer; transition: background .18s var(--ease);\n}\n[data-theme=\"dsh\"] .toggle-row input[type=\"checkbox\"]::after {\n  content: \"\"; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%; corner-shape: round;\n  background: var(--dsw-alias-switch-thumb, #fff); box-shadow: 0 1px 2px rgba(0,0,0,.2); transition: transform .18s var(--ease);\n}\n[data-theme=\"dsh\"] .toggle-row input[type=\"checkbox\"]:checked { background: var(--accent); }\n[data-theme=\"dsh\"] .toggle-row input[type=\"checkbox\"]:checked::after { transform: translateX(16px); }\n[data-theme=\"dsh\"] .toggle-row input[type=\"checkbox\"]:disabled { opacity: .45; cursor: not-allowed; }\n[data-theme=\"dsh\"] input[type=\"checkbox\"], [data-theme=\"dsh\"] input[type=\"radio\"] { width: 16px; height: 16px; accent-color: var(--accent); }\n[data-theme=\"dsh\"] input[type=\"range\"] { accent-color: var(--accent); }\n\n/* 按钮：高 32、圆角 8；普通按钮细边框，主按钮实心，链接按钮没有边框 */\n[data-theme=\"dsh\"] .btn {\n  min-height: 32px; padding: 0 14px; border-radius: var(--r-s); border: var(--h-strong); background: var(--surface);\n  color: var(--fg); font-size: 13px; line-height: 20px; font-weight: 500; box-shadow: none;\n  transition: background .15s var(--ease), border-color .15s var(--ease), transform .1s var(--ease);\n}\n[data-theme=\"dsh\"] .btn:hover { background: var(--hover); }\n[data-theme=\"dsh\"] .btn:active { transform: scale(.98); }\n[data-theme=\"dsh\"] .btn-primary { background: var(--brand); border-color: transparent; color: var(--on-brand); font-weight: 500; }\n[data-theme=\"dsh\"] .btn-primary:hover { background: var(--brand-dark); }\n[data-theme=\"dsh\"] .btn-primary:active { transform: scale(.98); box-shadow: none; }\n[data-theme=\"dsh\"] .btn-danger { color: var(--bad-text); }\n[data-theme=\"dsh\"] .btn-sm { min-height: 28px; padding: 0 10px; font-size: 12px; line-height: 18px; }\n[data-theme=\"dsh\"] .btn-link { border-color: transparent; background: transparent; color: var(--fg2); padding: 0 6px; }\n[data-theme=\"dsh\"] .btn-link:hover { color: var(--fg); background: var(--hover); text-decoration: none; }\n[data-theme=\"dsh\"] .actions { gap: 8px; }\n\n/* 输入框：高 34、0.5px 边框、圆角 8；聚焦时一圈品牌色光环 */\n[data-theme=\"dsh\"] .input, [data-theme=\"dsh\"] select.input, [data-theme=\"dsh\"] textarea.input {\n  min-height: 34px; padding: 0 10px; border: var(--h-strong); border-radius: var(--r-s); background: var(--surface);\n  color: var(--fg); font-size: 13px; line-height: 20px; transition: border-color .15s var(--ease), box-shadow .15s var(--ease);\n}\n[data-theme=\"dsh\"] textarea.input { padding: 8px 10px; line-height: 20px; min-height: 76px; }\n[data-theme=\"dsh\"] .input::placeholder { color: var(--fg3); }\n[data-theme=\"dsh\"] .input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 18%, transparent); }\n[data-theme=\"dsh\"] :focus-visible { outline: 2px solid color-mix(in srgb, var(--accent) 60%, transparent); outline-offset: 1px; }\n[data-theme=\"dsh\"] .input:focus-visible { outline: none; }\n\n/* 状态小标签：11/18、圆角 6 */\n[data-theme=\"dsh\"] .pill { font-size: 11px; line-height: 18px; font-weight: 500; padding: 1px 8px; border-radius: 6px; gap: 4px; }\n[data-theme=\"dsh\"] .pill.big { font-size: 12px; line-height: 18px; padding: 6px 10px; border-radius: var(--r-s); }\n[data-theme=\"dsh\"] .pill.brand { background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--accent); }\n[data-theme=\"dsh\"] .pill.neutral { background: var(--sunk); color: var(--fg2); }\n\n/* 页面里的小分类（消息中心的“全部 / 私信……”、记忆的分类）：DeepSeek 的分段选择器 */\n[data-theme=\"dsh\"] .tabs { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 3px; background: var(--sunk); border-radius: 10px; align-self: flex-start; max-width: 100%; }\n[data-theme=\"dsh\"] .tabs button {\n  min-height: 28px; padding: 0 12px; border: 0; border-radius: 7px; background: transparent; color: var(--fg2);\n  font-size: 13px; line-height: 20px; font-weight: 500; transition: background .15s var(--ease), color .15s var(--ease);\n}\n[data-theme=\"dsh\"] .tabs button:hover { color: var(--fg); }\n[data-theme=\"dsh\"] .tabs button[aria-selected=\"true\"] { background: var(--surface); color: var(--fg); font-weight: 600; box-shadow: 0 0 0 0.5px var(--dsw-alias-border-l2, rgba(0,0,0,.08)), 0 1px 3px rgba(0,0,0,.08); }\n\n/* 小选项块（兴趣标签、话题……） */\n[data-theme=\"dsh\"] .chips { gap: 6px; }\n[data-theme=\"dsh\"] .chip { min-height: 28px; padding: 0 10px; border-radius: var(--r-s); border: var(--h-strong); background: var(--surface); color: var(--fg2); font-size: 12px; line-height: 18px; }\n[data-theme=\"dsh\"] .chip[aria-pressed=\"true\"], [data-theme=\"dsh\"] .chip.on { background: color-mix(in srgb, var(--accent) 10%, var(--surface)); border-color: color-mix(in srgb, var(--accent) 45%, transparent); color: var(--accent); font-weight: 500; }\n[data-theme=\"dsh\"] .chip.add { border-style: dashed; border-width: 1px; border-color: var(--dsw-alias-border-l4, #C9CDD4); }\n\n/* 提示条：状态色的边框保留 1px（DeepSeek 规范） */\n[data-theme=\"dsh\"] .alert { border-radius: var(--r-m); padding: 10px 14px; font-size: 13px; line-height: 20px; border-width: 1px; border-color: color-mix(in srgb, var(--warn-text) 35%, transparent); }\n\n/* ---------- 仪表盘 ---------- */\n[data-theme=\"dsh\"] .hello {\n  position: relative; overflow: hidden; border: var(--h); border-radius: var(--r-l); padding: 18px 20px; gap: 16px; box-shadow: none;\n  background:\n    radial-gradient(90% 140% at 0% 0%, color-mix(in srgb, var(--accent) 14%, transparent), transparent 62%),\n    radial-gradient(70% 120% at 100% 100%, color-mix(in srgb, var(--accent) 8%, transparent), transparent 60%),\n    var(--sunk);\n}\n[data-theme=\"dsh\"] .hello .avatar.lg { border-width: 0; box-shadow: 0 0 0 3px var(--surface), 0 0 0 4px color-mix(in srgb, var(--accent) 35%, transparent); }\n[data-theme=\"dsh\"] .hello .bubble-box { background: color-mix(in srgb, var(--surface) 86%, transparent); border: var(--h); border-radius: var(--r-m); padding: 14px 16px; backdrop-filter: blur(6px); }\n[data-theme=\"dsh\"] .hello .hi { font-family: inherit; font-size: 16px; line-height: 24px; font-weight: 600; color: var(--fg); }\n[data-theme=\"dsh\"] .mood-card { flex: 0 0 260px; background: color-mix(in srgb, var(--surface) 86%, transparent); border: var(--h); border-radius: var(--r-m); box-shadow: none; padding: 12px 14px; gap: 6px; backdrop-filter: blur(6px); }\n[data-theme=\"dsh\"] .mood-emoji { font-size: 30px; }\n[data-theme=\"dsh\"] .mood-name { font-family: inherit; color: var(--fg); font-size: 16px; line-height: 24px; font-weight: 600; }\n[data-theme=\"dsh\"] .mood-bar { height: 4px; }\n[data-theme=\"dsh\"] .mood-bar i { background: var(--accent); }\n[data-theme=\"dsh\"] .mood-line { font-size: 13px; line-height: 20px; }\n\n/* 今日用量：一格一个数，数字等宽、细进度条，鼠标移上去轻轻浮起 */\n[data-theme=\"dsh\"] .tiles { grid-template-columns: repeat(auto-fill, minmax(128px, 1fr)); gap: 8px; }\n[data-theme=\"dsh\"] .tile {\n  background: var(--sunk); border: 0.5px solid transparent; border-radius: var(--r-m); box-shadow: none; padding: 12px 14px 12px; gap: 6px;\n  transition: background .15s var(--ease), border-color .15s var(--ease), transform .15s var(--ease);\n}\n[data-theme=\"dsh\"] .tile .k { font-size: 12px; line-height: 18px; color: var(--fg3); }\n[data-theme=\"dsh\"] .tile .v b { font-size: 22px; line-height: 28px; font-weight: 600; font-variant-numeric: tabular-nums; letter-spacing: -.2px; }\n[data-theme=\"dsh\"] .tile .v span { font-size: 12px; color: var(--fg3); font-variant-numeric: tabular-nums; }\n[data-theme=\"dsh\"] .tile-btn:hover { background: var(--hover); border-color: var(--dsw-alias-border-l2, #E3E5E8); transform: translateY(-1px); }\n[data-theme=\"dsh\"] .more { color: var(--fg3); }\n[data-theme=\"dsh\"] .tile-btn:hover .more { color: var(--accent); }\n[data-theme=\"dsh\"] .bar { height: 4px; background: color-mix(in srgb, var(--fg) 8%, transparent); }\n[data-theme=\"dsh\"] .bar > i { background: var(--accent); transition: width .4s var(--ease); }\n[data-theme=\"dsh\"] .bar.cost > i { background: var(--bar-cost); }\n\n/* 她刚刚在做什么 / 历史记录：时间、类型标签、内容三列，细线分开 */\n[data-theme=\"dsh\"] .feed li { gap: 12px; padding: 10px 0; border-top: var(--h); }\n[data-theme=\"dsh\"] .feed li:first-child { border-top: 0; }\n[data-theme=\"dsh\"] .feed .t { font-size: 12px; line-height: 20px; color: var(--fg3); padding-top: 0; font-variant-numeric: tabular-nums; }\n[data-theme=\"dsh\"] .feed .body { gap: 2px; font-size: 13px; line-height: 20px; }\n[data-theme=\"dsh\"] .feed .body span:last-child { font-size: 12px; line-height: 18px; color: var(--fg3); }\n[data-theme=\"dsh\"] .body-btn:hover > span:first-child { color: var(--accent); }\n[data-theme=\"dsh\"] .frames { gap: 6px; }\n[data-theme=\"dsh\"] .frames div { border-radius: var(--r-s); }\n[data-theme=\"dsh\"] .todo-item { border-radius: var(--r-s); padding: 8px 12px; }\n[data-theme=\"dsh\"] .pager-row { border-top: var(--h); }\n\n/* ---------- 消息中心 ---------- */\n[data-theme=\"dsh\"] .msg-list { padding: 6px; gap: 2px; }\n[data-theme=\"dsh\"] .msg-item { border-radius: var(--r-s); padding: 10px 12px; gap: 10px; transition: background .12s var(--ease); }\n[data-theme=\"dsh\"] .msg-item:hover { background: var(--hover); }\n[data-theme=\"dsh\"] .msg-item[aria-current=\"true\"] { background: var(--sunk); box-shadow: inset 2px 0 0 var(--accent); }\n[data-theme=\"dsh\"] .msg-item .who b { font-size: 13px; line-height: 20px; font-weight: 600; }\n[data-theme=\"dsh\"] .msg-item .txt { font-size: 12px; line-height: 18px; color: var(--fg2); }\n[data-theme=\"dsh\"] .letter { width: 34px; height: 34px; font-size: 13px; background: var(--sunk); color: var(--fg2); font-weight: 600; }\n[data-theme=\"dsh\"] .u-avatar { border: 0; box-shadow: 0 0 0 0.5px var(--dsw-alias-border-l2, #E3E5E8); background: var(--sunk); }\n[data-theme=\"dsh\"] .u-avatar b { color: var(--fg2); }\n[data-theme=\"dsh\"] .u-card { background: var(--sunk); border-radius: var(--r-m); padding: 10px 12px; }\n[data-theme=\"dsh\"] .u-info { font-size: 12px; line-height: 18px; color: var(--fg3); }\n[data-theme=\"dsh\"] .u-info b { font-size: 14px; line-height: 22px; font-weight: 600; }\n[data-theme=\"dsh\"] .chat { gap: 10px; }\n[data-theme=\"dsh\"] .chat .bubble { font-size: 13px; line-height: 20px; padding: 8px 12px; }\n[data-theme=\"dsh\"] .chat .them .bubble { background: var(--sunk); border-radius: 4px 12px 12px 12px; }\n[data-theme=\"dsh\"] .chat .me .bubble { background: color-mix(in srgb, var(--accent) 12%, var(--surface)); color: var(--fg); border-radius: 12px 4px 12px 12px; }\n[data-theme=\"dsh\"] .meta { background: var(--sunk); border-radius: var(--r-m); padding: 10px 12px; gap: 10px; }\n[data-theme=\"dsh\"] .meta dt { font-size: 11px; line-height: 18px; color: var(--fg3); }\n[data-theme=\"dsh\"] .meta dd { font-size: 13px; line-height: 20px; }\n[data-theme=\"dsh\"] .dt { border-radius: var(--r-m); background: var(--sunk); padding: 12px; }\n\n/* ---------- 人设 / 模型 / 其他页面里的小块 ---------- */\n[data-theme=\"dsh\"] .avatar { border: 0; box-shadow: 0 0 0 0.5px var(--dsw-alias-border-l2, #E3E5E8); background: var(--sunk); }\n[data-theme=\"dsh\"] .avatar-box { background: var(--sunk); border-radius: var(--r-m); padding: 12px; }\n[data-theme=\"dsh\"] .try-box { background: var(--sunk); border: 1px dashed var(--dsw-alias-border-l3, #D5D8DD); border-radius: var(--r-m); }\n[data-theme=\"dsh\"] .prov { min-height: 40px; border-radius: var(--r-s); padding: 0 10px; border: 0; transition: background .12s var(--ease); }\n[data-theme=\"dsh\"] .prov:hover { background: var(--hover); }\n[data-theme=\"dsh\"] .prov.sel { background: var(--sunk); box-shadow: inset 2px 0 0 var(--accent); font-weight: 600; }\n[data-theme=\"dsh\"] .task-row { border-top: var(--h); padding: 10px 0; }\n[data-theme=\"dsh\"] .task-row .what small { color: var(--fg3); }\n[data-theme=\"dsh\"] .list-row, [data-theme=\"dsh\"] .talk-turn { border-radius: var(--r-s); }\n[data-theme=\"dsh\"] .pet-grid { background: var(--sunk); border: var(--h); border-radius: var(--r-m); }\n[data-theme=\"dsh\"] .growth-lv { color: var(--accent); font-size: 22px; }\n[data-theme=\"dsh\"] .xp-bar { height: 6px; background: color-mix(in srgb, var(--fg) 8%, transparent); border: 0; }\n[data-theme=\"dsh\"] .xp-bar span { background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 70%, #9b7bff), var(--accent)); }\n[data-theme=\"dsh\"] .stage-list li { border: var(--h); border-radius: var(--r-s); }\n[data-theme=\"dsh\"] .stage-list li.done { background: var(--sunk); border-style: solid; }\n[data-theme=\"dsh\"] .stage-list li.now { border: 1px solid var(--accent); color: var(--accent); background: color-mix(in srgb, var(--accent) 8%, var(--surface)); }\n[data-theme=\"dsh\"] .stat-grid .stat { border: var(--h); border-radius: var(--r-s); }\n[data-theme=\"dsh\"] .job-steps { border-radius: var(--r-m); }\n\n/* ---------- 弹窗、浮层：不加边框，只用 DeepSeek 的浮层阴影 ---------- */\n[data-theme=\"dsh\"] .modal-backdrop { background: rgba(0, 0, 0, .32); backdrop-filter: none; animation: aiwFade .16s var(--ease); }\n[data-theme=\"dsh\"] .modal {\n  border: 0; border-radius: var(--r-l); box-shadow: var(--elev-hi); padding: 20px 22px 18px; gap: 12px; background: var(--surface);\n  animation: aiwPop .2s var(--ease);\n}\n[data-theme=\"dsh\"] .modal h2 { font-family: inherit; font-size: 16px; line-height: 24px; font-weight: 600; color: var(--fg); }\n[data-theme=\"dsh\"] .modal p { font-size: 13px; line-height: 20px; }\n[data-theme=\"dsh\"] .modal.urgent { border: 1px solid var(--warn-text); box-shadow: var(--elev-hi); }\n[data-theme=\"dsh\"] .modal.urgent h2 { color: var(--warn-text); font-size: 16px; }\n[data-theme=\"dsh\"] .modal-mascot { width: 56px; height: 56px; border: 0; align-self: flex-start; box-shadow: 0 0 0 0.5px var(--dsw-alias-border-l2, #E3E5E8); }\n[data-theme=\"dsh\"] .toast { background: var(--fg); color: var(--surface); border-radius: var(--r-s); padding: 8px 14px; font-size: 13px; line-height: 20px; box-shadow: var(--elev); }\n[data-theme=\"dsh\"] .toast.err { background: var(--bad-text); color: #fff; }\n@keyframes aiwFade { from { opacity: 0; } to { opacity: 1; } }\n@keyframes aiwPop { from { opacity: 0; transform: translateY(6px) scale(.98); } to { opacity: 1; transform: none; } }\n\n/* 切换页面时内容轻轻淡入（只在换页时，定时刷新不闪） */\n[data-theme=\"dsh\"] .main.aiw-enter > * { animation: aiwRise .22s var(--ease) both; }\n@keyframes aiwRise { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }\n\n@media (prefers-reduced-motion: reduce) {\n  [data-theme=\"dsh\"] *, [data-theme=\"dsh\"] *::before, [data-theme=\"dsh\"] *::after { animation: none !important; transition: none !important; }\n}\n\n/* 页面头吸顶：页面很长时（规则与预算、作品……），说明和“保存”按钮一直在最上面够得着 */\n[data-theme=\"dsh\"] .page-head {\n  position: sticky; top: -4px; z-index: 6; margin: -4px -2px 0; padding: 8px 2px 10px;\n  background: color-mix(in srgb, var(--surface) 88%, transparent); backdrop-filter: saturate(1.4) blur(10px);\n  border-bottom: 0.5px solid transparent; transition: border-color .15s var(--ease);\n}\n[data-theme=\"dsh\"] .main.aiw-scrolled .page-head { border-bottom-color: var(--dsw-alias-border-l2, #E3E5E8); }\n/* 今日用量：一行最多 6 格，“详情”收成一个小箭头（整格都能点） */\n[data-theme=\"dsh\"] .tiles { grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); }\n[data-theme=\"dsh\"] .tile .more { font-size: 0; margin-left: 4px; }\n[data-theme=\"dsh\"] .tile .more::after { content: \"›\"; font-size: 15px; line-height: 18px; }\n</style></head><body><div id=\"app\" class=\"app\">\n  <nav id=\"side\" class=\"side\" aria-label=\"主导航\"></nav>\n  <main id=\"main\" class=\"main\"><p class=\"loading\">雨雨正在醒来…</p></main>\n</div>\n<div id=\"toast\" class=\"toast\" role=\"status\" aria-live=\"polite\"></div></body></html>";
// 完整控制面板的界面代码（web/js/app.js 原样放进来）：在 iframe 的 window / document 上运行，
// 定时器换成能统一停掉的（关掉设置页时停掉所有刷新）
function runPanel(window, document, setTimeout, setInterval, clearTimeout, clearInterval) {
"use strict";
/* AI也要刷抖音（aiWannaTikTok）—— 界面逻辑。所有数据通过 window.pywebview.api 和 Python 交互。 */

/* ---------- 整体等比缩放 ----------
   界面按固定的设计尺寸（1360 × 860）排版，窗口变大变小时整体按比例放大缩小，
   不会因为窗口变窄而重新排版、换行或错位。窗口比例和设计稿不同时，多出来的部分留白居中。 */
const DESIGN_W = 1360;
const DESIGN_H = 860;
/* DeepSeek Harness 插件版：每个页面是 DeepSeek 设置里的一个标签页（没有左边的菜单栏），
   页面宽度跟着设置页走（最窄按 720 排版再等比缩小），高度不限、自己滚动 */
const IN_DSH = document.documentElement.classList.contains("aiw-in-dsh");
const DSH_MIN_W = 720;
const DSH_MAX_W = 1120;

function fitStage() {
  const w = window.innerWidth || DESIGN_W;
  const h = window.innerHeight || DESIGN_H;
  const root = document.documentElement;
  if (IN_DSH) {
    const stageW = Math.max(DSH_MIN_W, Math.min(DSH_MAX_W, w));
    const scale = Math.min(1, w / stageW);
    root.style.zoom = String(scale);
    root.style.setProperty("--stage-w", `${stageW}px`);
    root.style.setProperty("--stage-h", `${Math.floor(h / scale)}px`);
    return;
  }
  const scale = Math.min(w / DESIGN_W, h / DESIGN_H);
  root.style.zoom = String(scale);
  // 缩放后，可用高度（按设计尺寸算）= 窗口高度 / 比例；宽度固定为设计宽度
  root.style.setProperty("--stage-h", `${Math.max(DESIGN_H, Math.floor(h / scale))}px`);
}
fitStage();
window.addEventListener("resize", fitStage);

const S = {
  page: "dashboard",
  evPage: 1,                 // 仪表盘“她刚刚在做什么”的第几页
  hist: { day: "", group: "", page: 1, data: null },  // 历史记录页
  st: null,
  msgFilter: "all",
  mem: { tab: "events", q: "", person: "", data: null },   // 记忆页
  tools: null,               // 其他功能页：{settings, status, asr, jobs}
  about: null,
  msgs: [],
  counts: {},
  selMsg: null,
  providers: null,
  tasks: null,
  selProv: "anthropic",
  rules: null,
  persona: null,
  tryLog: [],
  busy: false,
  drafts: null,
  selDraft: null,
  draft: null,
  pet: null,

  friends: null,
  uiSeq: null,
};

/* ---------- 小工具 ---------- */
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));
const HEART = '<svg class="heart" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>';
const ICON = {
  dashboard: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="9" rx="2.5"/><rect x="14" y="3" width="7" height="5" rx="2.5"/><rect x="14" y="12" width="7" height="9" rx="2.5"/><rect x="3" y="16" width="7" height="5" rx="2.5"/></svg>',
  inbox: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4z"/></svg>',
  persona: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>',
  models: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3"/></svg>',
  rules: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/></svg>',
  settings: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
  drafts: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/></svg>',
  pet: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="9" r="5"/><path d="M8 14l-2 7M16 14l2 7M9 21h6"/><circle cx="10.2" cy="8.5" r=".6" fill="currentColor"/><circle cx="13.8" cy="8.5" r=".6" fill="currentColor"/></svg>',
  history: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 7v5l3 2"/></svg>',
  logo: '<span class="logo-word">Rain</span>',
  tools: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>',
  memory: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4z"/><path d="M5 17a3 3 0 0 1 3-3h11"/><path d="M9 8h6"/></svg>',
  check: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>',
};
const PAGES = [
  ["dashboard", "仪表盘"], ["history", "历史记录"], ["inbox", "消息中心"], ["memory", "记忆"], ["drafts", "作品"], ["persona", "人设"], ["pet", "桌宠"],
  ["models", "模型与 API Key"], ["rules", "规则与预算"], ["tools", "其他功能"], ["settings", "设置"],
];

/* 提示框：返回 Promise，点确认为 true，点取消、按 Esc 或点遮罩为 false */
function dialog({ title, body, html, ok = "知道了", cancel = "取消", wide = false, urgent = false }) {
  let closeFn = null;
  const p = new Promise((resolve) => {
    const wrap = document.createElement("div");
    wrap.className = "modal-backdrop";
    wrap.innerHTML = `
      <div class="modal${wide ? " wide" : ""}${urgent ? " urgent" : ""}" role="${urgent ? "alertdialog" : "dialog"}" aria-modal="true" aria-labelledby="modal-title">
        ${urgent ? `<div class="urgent-tag">需要你亲自处理</div>` : ""}
        ${html ? "" : `<img src="${PANEL_MASCOT}" alt="" class="modal-mascot cute-only">`}
        <h2 id="modal-title">${esc(title)}</h2>
        ${html ? `<div class="modal-body">${html}</div>` : `<p>${esc(body)}</p>`}
        <div class="actions" style="justify-content:flex-end">
          ${cancel ? `<button type="button" class="btn" data-modal="0">${esc(cancel)}</button>` : ""}
          <button type="button" class="btn btn-primary" data-modal="1">${esc(ok)}</button>
        </div>
      </div>`;
    const close = (v) => { document.removeEventListener("keydown", onKey); wrap.remove(); resolve(v); };
    closeFn = () => close(false);
    const onKey = (e) => { if (e.key === "Escape") close(false); };
    wrap.addEventListener("click", (e) => {
      const b = e.target.closest("[data-modal]");
      if (b) close(b.dataset.modal === "1");
      else if (e.target === wrap) close(false);
    });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    wrap.querySelector('[data-modal="1"]').focus();
  });
  p.close = () => closeFn && closeFn();  // 让程序可以主动关掉弹窗（比如验证已经完成）
  return p;
}

/* ---------- 需要你亲自处理的事：手机验证码 / 滑块验证 —— 弹窗提醒，完成后自动关闭 ---------- */
let shownAttention = 0;
let attentionDialog = null;

function handleAttention(att) {
  if (att && att.id !== shownAttention) {
    shownAttention = att.id;
    if (attentionDialog) attentionDialog.close();
    const d = dialog({ title: att.title, body: att.body, ok: "去浏览器里处理", cancel: "知道了", urgent: true });
    attentionDialog = d;
    d.then((go) => {
      if (attentionDialog === d) attentionDialog = null;
      if (go) call("browser_window", true);
    });
  } else if (!att && attentionDialog) {
    attentionDialog.close();
    attentionDialog = null;
    toast("验证完成啦，她继续干活～");
  }
}

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (isErr ? " err" : "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.className = "toast"), isErr ? 4500 : 2200);
}

async function call(name, ...args) {
  const r = await window.pywebview.api[name](...args);
  if (!r || !r.ok) {
    const msg = (r && r.error) || "出错了";
    toast(msg, true);
    throw new Error(msg);
  }
  return r.data;
}

function avatar(size) {
  const url = S.st && S.st.persona && S.st.persona.avatar_url;
  const src = url || PANEL_MASCOT;
  return `<div class="avatar${size >= 80 ? " lg" : ""}" style="width:${size}px;height:${size}px"><img src="${esc(src)}" alt=""></div>`;
}

function greet() {
  const h = new Date().getHours();
  if (h < 6) return "夜深啦～";
  if (h < 11) return "早上好呀～";
  if (h < 14) return "中午好呀～";
  if (h < 18) return "下午好呀～";
  return "晚上好呀～";
}

const hhmm = (ts) => (ts || "").slice(11, 16);

/* ---------- 侧边栏 ---------- */
function renderSide() {
  const st = S.st;
  if (!st) return;
  const p = st.persona;
  const pending = (st.counts && st.counts.pending_count) || 0;
  const nav = PAGES.map(([k, label]) => `
    <button type="button" data-act="nav" data-page="${k}" ${S.page === k ? 'aria-current="page"' : ""}>
      ${ICON[k]}${label}${k === "inbox" && pending ? `<span class="badge">${pending}</span>` : ""}${k === "drafts" && (st.wishes || []).length ? `<span class="badge">${st.wishes.length}</span>` : ""}
    </button>`).join("");
  const logged = st.agent.logged_in;
  if (IN_DSH && typeof window.__aiwOnBadges === "function") {
    try { window.__aiwOnBadges({ inbox: pending, drafts: (st.wishes || []).length }); } catch (e) { /* 设置页已经关了 */ }
  }
  $("#side").innerHTML = `
    <div class="brand">
      <div class="brand-logo" aria-hidden="true">${ICON.logo}</div>
      <div><div class="brand-name">${esc(st.app.name)}</div><div class="brand-sub">v${esc(st.app.version)} · 本地运行<span class="cute-only"> ♡</span></div></div>
    </div>
    <div class="nav">${nav}</div>
    <div class="side-card">
      <div class="who">${avatar(46)}
        <div style="min-width:0"><div class="name">${esc(p.name)}</div>
        <div class="${logged ? "login-ok" : "login-no"}">● ${logged ? "抖音已登录" : "抖音未登录"}</div></div>
      </div>
      ${p.signature ? `<div class="sig">${esc(p.signature)}</div>` : ""}
      <div class="login-row">
        <button type="button" data-act="login">${logged ? "已登录 ✓" : "扫码登录"}</button>
        <button type="button" data-act="logout" ${logged ? "" : "disabled"}>退出登录</button>
      </div>
    </div>`;
}

/* ---------- 仪表盘 ---------- */
const EVENT_PILL = {
  like: ["brand", "点赞"], collect: ["brand", "收藏"], comment: ["brand", "点赞 + 评论"], reply_at: ["ok", "回复 @"], reply_dm: ["ok", "回复私信"],
  comment_like: ["brand", "赞评论"], comment_reply: ["ok", "回复评论"], thread_reply: ["ok", "接着聊"],
  at_friend: ["brand", "@好友"], sticker: ["brand", "表情包"], owner_chat: ["ok", "找主人聊天"], owner_share: ["ok", "分享给主人"], owner_cmd: ["brand", "主人的命令"], taste: ["brand", "她的口味"], publish_wish: ["warn", "想发作品"], published: ["ok", "发布作品"],
  skip: ["neutral", "划走"], pause: ["bad", "暂停"], info: ["neutral", "提示"], error: ["bad", "出错"],
};

function eventPill(e) {
  let [cls, label] = EVENT_PILL[e.kind] || ["neutral", e.kind];
  if (["like", "collect", "comment"].includes(e.kind)) {
    const m = /^((?:点赞|收藏|评论)(?: \+ (?:点赞|收藏|评论))*) @/.exec(e.title || "");
    if (m) label = m[1];
  }
  if (e.kind === "skip" && e.title.startsWith("放进")) { cls = "warn"; label = "待你处理"; }
  else if (e.kind === "skip" && e.title.startsWith("没有回复")) { label = "跳过"; }
  else if (e.kind === "skip" && e.title.startsWith("看完")) { label = "看完"; }
  return `<span class="pill ${cls}">${label}</span>`;
}

/* “她正在看”的 4 个画面格：截到的显示真实画面，没截的说明原因 */
function frameTiles(frames) {
  const shots = (frames || []).filter((u) => typeof u === "string" && u.startsWith("data:image/"));
  return [0, 1, 2, 3].map((i) => shots[i]
    ? `<div class="shot"><img src="${esc(shots[i])}" alt="视频画面 ${i + 1}"></div>`
    : `<div>${i === 0 ? "截图中…" : "感兴趣才截"}</div>`).join("");
}

/* ---------- 详情：她评论了什么 / 别人说了什么、她回了什么 ---------- */
const DETAIL_KINDS = {
  comments: "她今天发的评论", comment_replies: "她今天回复别人的评论", comment_likes: "她今天赞过的评论",
  replies_at: "她今天回复的 @", replies_dm: "她今天回复的私信", likes: "她今天点赞的视频", collects: "她今天收藏的视频",
  thread_replies: "她今天接着聊的评论", publishes: "她今天发布的作品",
};

function detailHTML(d) {
  const v = d.video && (d.video.title || d.video.url) ? `
    <div class="dt-video"><span>视频：${esc(d.video.title || "（无文案）")}${d.video.author ? ` · @${esc(d.video.author)}` : ""}</span>
      ${d.video.url ? `<button type="button" class="btn btn-sm" data-act="open-video" data-url="${esc(d.video.url)}">打开视频</button>` : ""}</div>` : "";
  const parts = (d.parts || []).map((p) => {
    if (p.note) return `<p class="dt-note"><b>${esc(p.who)}：</b>${esc(p.text)}</p>`;
    if (p.me) return `<div class="me">${avatar(36)}<div class="dt-col"><span class="dt-who">${esc(p.who)}</span>
      ${p.text ? `<div class="bubble">${esc(p.text)}</div>` : ""}</div></div>`;
    return `<div class="them"><span class="letter" aria-hidden="true">${esc((p.who || "?").slice(0, 1))}</span>
      <div class="dt-col"><span class="dt-who">${esc(p.who)}</span><div class="bubble">${esc(p.text)}</div></div></div>`;
  }).join("");
  return `<div class="dt">${v}<div class="chat">${parts}</div><div class="dt-time">${esc(d.time || "")}</div></div>`;
}

async function showEventDetail(ref, title) {
  if (ref.startsWith("draft:")) { S.selDraft = Number(ref.slice(6)); await showPage("drafts"); return; }
  const d = await call("get_detail", ref);
  if (d) await dialog({ title, html: detailHTML(d), ok: "关闭", cancel: "", wide: true });
}

async function showActivity(kind) {
  const list = await call("list_activity", kind);
  if (!list) return;
  const html = list.length ? list.map(detailHTML).join("") : `<p class="empty">今天还没有哦</p>`;
  await dialog({ title: `${DETAIL_KINDS[kind] || "详情"} · ${list.length}`, html, ok: "关闭", cancel: "", wide: true });
}

function renderDashboard() {
  const st = S.st;
  const a = st.agent;
  const u = Object.fromEntries(st.usage.map((x) => [x.key, x]));
  const replies = (u.replies_at?.used || 0) + (u.replies_dm?.used || 0);
  const tiles = st.usage.map((x) => {
    const inner = `
      <span class="k">${esc(x.label)}${DETAIL_KINDS[x.key] ? `<span class="more">详情 ›</span>` : ""}</span>
      <div class="v"><b>${x.key === "cost" ? "¥" + Number(x.used).toFixed(2) : x.used}</b><span>/ ${x.unlimited ? "不限" : x.key === "cost" ? "¥" + x.limit : x.limit}</span></div>
      <div class="bar${x.key === "cost" ? " cost" : ""}"><i style="width:${x.pct}%"></i></div>`;
    return DETAIL_KINDS[x.key]
      ? `<button type="button" class="tile tile-btn" data-act="activity" data-k="${x.key}" title="点开看今天的详情">${inner}</button>`
      : `<div class="tile">${inner}</div>`;
  }).join("");
  const ev = st.events || { items: [], page: 1, pages: 1, total: 0 };
  S.evPage = ev.page;
  const feed = ev.items.length ? ev.items.map((e) => eventItem(e)).join("")
    : `<li class="empty">还没有动态，点右上角“开始刷视频”让她开始刷视频吧</li>`;
  const feedPager = pager(ev.page, ev.pages, "ev-page") +
    `<button type="button" class="btn btn-sm btn-link" data-act="nav" data-page="history">${ev.total > ev.shown ? `更早的 ${ev.total - ev.shown} 条在历史记录里` : "按日期查看历史记录"} ›</button>`;
  const todo = st.todo.length ? st.todo.map((m) => `
    <div class="todo-item"><span>${{ at: "@", reply: "评论", work: "作品评论", group: "群聊" }[m.kind] || "私信"} ${esc(m.user_name)}：${esc((m.reason || "").slice(0, 30))}</span>
    <button type="button" class="btn btn-sm" data-act="goto-msg" data-id="${m.id}">去看看</button></div>`).join("")
    : `<p class="empty">暂时没有需要你处理的事</p>`;
  const cur = a.current || {};
  const stateCls = { running: "ok", resting: "neutral", captcha: "bad", paused: "warn", error: "bad", login: "warn" }[a.state] || "neutral";
  const nc = a.notice_checked || {};
  const nextInbox = !a.running ? ""
    : a.draining ? " · 正在先把攒下的评论和私信回完，回完就开始刷视频"
    : ` · 有人找她就回（私信、@ 她、回复她的评论、评论她的作品）`
      + (nc.at ? `（上次 ${esc(String(nc.at).slice(11, 16))} 看互动消息：要回的 @ ${nc.new_at} 条、回复 ${nc.new_reply} 条、作品评论 ${nc.new_work || 0} 条）` : "");

  $("#main").innerHTML = `
    <header class="page-head">
      <div><h1>仪表盘</h1><p>活跃时段 ${esc(st.rules_brief.active_start)}–${esc(st.rules_brief.active_end)}${nextInbox}</p></div>
      <div class="actions">
        <span class="pill big ${stateCls}">● ${esc(a.label)}</span>
        ${IN_DSH ? `<span class="pill big ${a.logged_in ? "ok" : "warn"}">${a.logged_in ? "抖音已登录" : "抖音未登录"}</span>
          ${a.logged_in ? `<button type="button" class="btn" data-act="logout">退出登录</button>` : `<button type="button" class="btn" data-act="login">扫码登录</button>`}` : ""}
        <button type="button" class="btn" data-act="check-inbox">立即检查 @ 和私信</button>
        ${a.running ? `<button type="button" class="btn btn-primary" data-act="pause">让她休息一下</button>`
                    : `<button type="button" class="btn btn-primary" data-act="start">开始刷视频</button>`}
      </div>
    </header>
    ${a.alert ? `<div class="alert" role="alert"><span>${esc(a.alert)}</span><button type="button" class="btn btn-sm" data-act="dismiss">知道了</button></div>` : ""}
    ${!st.models_ready ? `<div class="alert"><span>还没有配置模型：先去“模型与 API Key”填好 API Key 并分配模型，她才能开始思考哦</span><button type="button" class="btn btn-sm" data-act="nav" data-page="models">去配置</button></div>` : ""}
    <section class="hello" aria-label="问候和心情">
      ${avatar(112)}
      <div class="bubble-box">
        <span class="hi">${greet()}</span>
        <span>今天我已经刷了 ${u.videos?.used || 0} 个视频、点了 ${u.likes?.used || 0} 个赞、回复了 ${replies} 条消息！${st.todo.length ? `有 ${st.todo.length} 件事想请你帮忙看看哦` : "今天也要元气满满"}<span class="cute-only"> ♡</span></span>
        ${a.detail ? `<span style="font-size:13px;color:var(--muted)">${esc(a.detail)}</span>` : ""}
        <span class="hello-links">${st.growth && st.growth.level ? `<button type="button" class="pill ok growth-chip" data-act="nav" data-page="pet" title="经验 ${st.growth.xp}，下一级 ${st.growth.next_xp}">Lv.${st.growth.level} ${esc(st.growth.stage_name)}</button>` : ""}
          <button type="button" class="btn btn-sm btn-link" data-act="report-view" data-day="${esc(yesterday())}">昨天的刷视频日报 ›</button></span>
      </div>
      ${moodCard(st.mood)}
    </section>
    ${doctorCards(st.doctor || [])}
    ${(st.wishes || []).length ? `<div class="alert wish-alert"><span>💌 您的小可爱想发作品：《${esc(st.wishes[0].title || "未命名")}》${st.wishes.length > 1 ? ` 等 ${st.wishes.length} 个` : ""}</span><button type="button" class="btn btn-sm btn-primary" data-act="goto-draft" data-id="${st.wishes[0].id}">去看看</button></div>` : ""}
    <section class="tiles" aria-label="今日用量">${tiles}</section>
    <div class="row">
      <section class="card grow-3"><h2>${HEART}她刚刚在做什么</h2><ul class="feed">${feed}</ul>
        <div class="pager-row">${feedPager}</div></section>
      <div class="col grow-2">
        <section class="card"><h2>${HEART}她正在看</h2>
          ${cur.title ? `<div class="frames">${frameTiles(cur.frames)}</div>
            <div><b>${esc(cur.title)}</b><div style="color:var(--muted);font-size:13px">@${esc(cur.author)}</div></div>
            <div style="color:var(--brand-dark);font-size:13px">${esc(cur.step || "")}</div>` : `<p class="empty">还没开始看视频</p>`}
        </section>
        <section class="card"><h2>${HEART}需要你帮忙 · ${st.todo.length}</h2>${todo}</section>
      </div>
    </div>`;
}

function yesterday() {
  return new Date(Date.now() - 86400000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/* 她的自检提醒卡：规则发现的问题 + 证据 + 建议，你可以说有用 / 没用 / 知道了 */
function doctorCards(cards) {
  if (!cards.length) return "";
  return `<section class="card doctor" aria-label="她的自检"><h2>${HEART}她的自检 · ${cards.length}</h2>
    ${cards.map((c) => `<div class="doc-card">
      <div class="doc-title">${esc(c.title)}</div>
      ${c.evidence ? `<pre class="doc-ev">${esc(c.evidence)}</pre>` : ""}
      <p class="hint" style="margin:0">${esc(c.suggestion)}</p>
      <div class="actions"><button type="button" class="btn btn-sm" data-act="doc-fb" data-id="${c.id}" data-s="helpful">有用</button>
        <button type="button" class="btn btn-sm" data-act="doc-fb" data-id="${c.id}" data-s="useless">没用</button>
        <button type="button" class="btn btn-sm btn-link" data-act="doc-fb" data-id="${c.id}" data-s="dismissed">知道了</button></div>
    </div>`).join("")}
    <p class="hint" style="margin:0"><button type="button" class="btn btn-sm btn-link" data-act="doc-history">看看最近的自检效果 ›</button></p>
  </section>`;
}

/* 很简单的 Markdown 显示（日报用）：标题、加粗、列表、链接 */
function mdToHtml(md) {
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/(https?:\/\/[^\s<]+)/g, (u) => `<button type="button" class="btn-link link-btn" data-act="open-video" data-url="${u}">${u}</button>`);
  const out = [];
  let list = null;
  for (const raw of (md || "").split("\n")) {
    const line = raw.replace(/\s+$/, "");
    const li = line.match(/^(\s*)(?:[-*]|\d+\.)\s+(.*)$/);
    if (li) {
      if (!list) { out.push("<ul class=\"md-list\">"); list = true; }
      out.push(`<li class="${li[1].length ? "sub" : ""}">${inline(li[2])}</li>`);
      continue;
    }
    if (list) { out.push("</ul>"); list = null; }
    if (/^#\s/.test(line)) out.push(`<h2>${inline(line.slice(2))}</h2>`);
    else if (/^##\s/.test(line)) out.push(`<h3 class="sub-h">${inline(line.slice(3))}</h3>`);
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  if (list) out.push("</ul>");
  return `<div class="md">${out.join("")}</div>`;
}

async function showReport(day) {
  const r = await call("report_get", day);
  if (!r) return;
  const html = r.md ? mdToHtml(r.md.replace(/^# .*\n+/, "")) : `<p class="empty">${esc(day)} 这天没有刷视频，也没有人找她，所以没有日报</p>`;
  const ok = await dialog({ title: `刷视频日报 · ${day}`, html, ok: r.md ? "在文件夹里看" : "关闭", cancel: r.md ? "关闭" : "", wide: true });
  if (ok && r.md) await call("report_open", day);
}

/* 一条操作记录（仪表盘和历史记录共用）；withDate 时时间前面带日期 */
function eventItem(e, withDate = false) {
  const when = withDate ? `${esc((e.ts || "").slice(5, 10))} ${esc(hhmm(e.ts))}` : esc(hhmm(e.ts));
  return `
    <li><span class="t">${when}</span>${eventPill(e)}
      ${e.ref
        ? `<button type="button" class="body body-btn" data-act="event-detail" data-ref="${esc(e.ref)}" data-title="${esc(e.title)}">
             <span>${esc(e.title)}<span class="more">详情 ›</span></span>${e.detail ? `<span>${esc(e.detail)}</span>` : ""}</button>`
        : `<div class="body"><span>${esc(e.title)}</span>${e.detail ? `<span>${esc(e.detail)}</span>` : ""}</div>`}</li>`;
}

/* 翻页条：‹ 上一页  第 2 / 10 页  下一页 › */
function pager(page, pages, act) {
  if (pages <= 1) return `<span class="pager-info">共 1 页</span>`;
  return `<div class="pager" role="navigation" aria-label="翻页">
    <button type="button" class="btn btn-sm" data-act="${act}" data-p="1" ${page <= 1 ? "disabled" : ""} aria-label="第一页">«</button>
    <button type="button" class="btn btn-sm" data-act="${act}" data-p="${page - 1}" ${page <= 1 ? "disabled" : ""}>‹ 上一页</button>
    <span class="pager-info">第 ${page} / ${pages} 页</span>
    <button type="button" class="btn btn-sm" data-act="${act}" data-p="${page + 1}" ${page >= pages ? "disabled" : ""}>下一页 ›</button>
    <button type="button" class="btn btn-sm" data-act="${act}" data-p="${pages}" ${page >= pages ? "disabled" : ""} aria-label="最后一页">»</button>
  </div>`;
}

/* ---------- 时间选择：时、分各是一个数字块，点开后直接点某个数字 ---------- */
function timeField(id, value) {
  const [h, m] = String(value || "00:00").split(":").map((x) => String(Number(x) || 0).padStart(2, "0"));
  return `<div class="tp" data-tp="${id}" role="group" aria-labelledby="${id}-lab">
    <input type="hidden" id="${id}" value="${h}:${m}">
    <button type="button" class="tp-part" data-act="tp-open" data-id="${id}" data-part="h" aria-haspopup="true" aria-expanded="false" aria-label="小时：${h}">${h}</button>
    <span class="tp-colon" aria-hidden="true">:</span>
    <button type="button" class="tp-part" data-act="tp-open" data-id="${id}" data-part="m" aria-haspopup="true" aria-expanded="false" aria-label="分钟：${m}">${m}</button>
    <span class="tp-unit">${Number(h) < 12 ? "上午" : "下午"}</span>
  </div>`;
}

function closeTimePops(except) {
  document.querySelectorAll(".tp-pop").forEach((p) => { if (p !== except) p.remove(); });
  document.querySelectorAll(".tp-part[aria-expanded='true']").forEach((b) => b.setAttribute("aria-expanded", "false"));
}

function openTimePop(btn) {
  const wrap = btn.closest(".tp");
  const part = btn.dataset.part;
  const had = wrap.querySelector(`.tp-pop[data-part="${part}"]`);
  closeTimePops();
  if (had) return;                     // 再点一次就是收起
  const input = wrap.querySelector("input[type=hidden]");
  const [h, m] = input.value.split(":");
  const cur = part === "h" ? h : m;
  const max = part === "h" ? 24 : 60;
  const nums = Array.from({ length: max }, (_, i) => String(i).padStart(2, "0"));
  const pop = document.createElement("div");
  pop.className = `tp-pop ${part === "h" ? "tp-hours" : "tp-mins"}`;
  pop.dataset.part = part;
  pop.setAttribute("role", "listbox");
  pop.setAttribute("aria-label", part === "h" ? "选择小时" : "选择分钟");
  pop.innerHTML = `<div class="tp-title">${part === "h" ? "选小时" : "选分钟"}</div><div class="tp-grid">${nums.map((n) =>
    `<button type="button" class="tp-num${n === cur ? " on" : ""}" role="option" aria-selected="${n === cur}" data-act="tp-pick" data-v="${n}">${n}</button>`).join("")}</div>`;
  wrap.appendChild(pop);
  btn.setAttribute("aria-expanded", "true");
  (pop.querySelector(".tp-num.on") || pop.querySelector(".tp-num")).focus();
}

function pickTime(numBtn) {
  const pop = numBtn.closest(".tp-pop");
  const wrap = numBtn.closest(".tp");
  const input = wrap.querySelector("input[type=hidden]");
  let [h, m] = input.value.split(":");
  if (pop.dataset.part === "h") h = numBtn.dataset.v; else m = numBtn.dataset.v;
  input.value = `${h}:${m}`;
  const [bh, bm] = wrap.querySelectorAll(".tp-part");
  bh.textContent = h; bh.setAttribute("aria-label", `小时：${h}`);
  bm.textContent = m; bm.setAttribute("aria-label", `分钟：${m}`);
  wrap.querySelector(".tp-unit").textContent = Number(h) < 12 ? "上午" : "下午";
  const back = pop.dataset.part === "h" ? bh : bm;
  closeTimePops();
  back.focus();
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

document.addEventListener("mousedown", (e) => { if (!e.target.closest(".tp")) closeTimePops(); });
document.addEventListener("keydown", (e) => {
  const pop = e.target.closest && e.target.closest(".tp-pop");
  if (e.key === "Escape" && document.querySelector(".tp-pop")) {
    const btn = document.querySelector(".tp-part[aria-expanded='true']");
    closeTimePops(); if (btn) btn.focus(); return;
  }
  if (!pop || !e.target.classList.contains("tp-num")) return;
  const all = [...pop.querySelectorAll(".tp-num")];
  const i = all.indexOf(e.target);
  const cols = pop.classList.contains("tp-hours") ? 6 : 10;
  const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols }[e.key];
  if (step) { e.preventDefault(); const j = Math.min(all.length - 1, Math.max(0, i + step)); all[j].focus(); }
});

/* ---------- 历史记录：按日期、按类型查看她做过的所有操作 ---------- */
const HIST_GROUPS = [["", "全部"], ["interact", "点赞 / 收藏 / 评论"], ["reply", "回复 @ / 私信"], ["watch", "看完 / 跳过"],
  ["publish", "作品"], ["system", "提示和出错"]];

async function loadHistory() {
  const h = S.hist;
  h.data = await call("get_history", h.day, h.group, h.page);
  h.page = h.data.page;
}

function shiftDay(day, n) {
  const d = new Date(day + "T12:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

function renderHistory() {
  const h = S.hist, d = h.data || { items: [], page: 1, pages: 1, total: 0, days: [] };
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const days = d.days || [];
  const chips = days.slice(0, 14).map((x) => `<button type="button" class="chip${h.day === x.day ? " on" : ""}" data-act="h-day" data-day="${esc(x.day)}">${esc(x.day.slice(5))}<small>${x.n}</small></button>`).join("");
  const list = d.items.length ? d.items.map((e) => eventItem(e, !h.day)).join("")
    : `<li class="empty">${h.day ? `${esc(h.day)} 这天没有${h.group ? "这类" : ""}记录` : "还没有记录"}</li>`;
  $("#main").innerHTML = `
    <header class="page-head">
      <div><h1>历史记录</h1><p>她做过的所有操作都在这里，可以按日期和类型查看。一共 ${days.reduce((s, x) => s + x.n, 0)} 条，最早从 ${esc(days.length ? days[days.length - 1].day : today)} 开始。</p></div>
    </header>
    <section class="card">
      <div class="hist-bar">
        <div class="hist-date">
          <button type="button" class="btn btn-sm" data-act="h-shift" data-n="-1" ${h.day ? "" : "disabled"} aria-label="前一天">‹ 前一天</button>
          <input type="date" id="h-date" class="input" value="${esc(h.day)}" max="${today}" aria-label="选择日期">
          <button type="button" class="btn btn-sm" data-act="h-shift" data-n="1" ${h.day && h.day < today ? "" : "disabled"} aria-label="后一天">后一天 ›</button>
          <button type="button" class="btn btn-sm${h.day === today ? " btn-primary" : ""}" data-act="h-day" data-day="${today}">今天</button>
          <button type="button" class="btn btn-sm${!h.day ? " btn-primary" : ""}" data-act="h-day" data-day="">全部日期</button>
          ${h.day ? `<button type="button" class="btn btn-sm" data-act="report-view" data-day="${esc(h.day)}">看这天的日报</button>` : ""}
        </div>
        <label class="hist-kind"><span>类型</span>
          <select id="h-group" class="input">${HIST_GROUPS.map(([k, v]) => `<option value="${k}" ${h.group === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      </div>
      ${chips ? `<div class="chips" aria-label="最近有记录的日期">${chips}</div>` : ""}
      <p class="hint" style="margin:6px 0 0">${h.day ? esc(h.day) : "全部日期"} · ${HIST_GROUPS.find((g) => g[0] === h.group)[1]} · 共 ${d.total} 条${d.archived ? "（这天的记录已经压缩归档，是解压出来给你看的）" : ""}${!h.day ? "；更早的记录压缩归档了，选一个日期就能看" : ""}</p>
      <ul class="feed">${list}</ul>
      <div class="pager-row">${pager(d.page, d.pages, "h-page")}</div>
    </section>`;
  $("#h-date").addEventListener("change", async (e) => { h.day = e.target.value || ""; h.page = 1; await loadHistory(); renderHistory(); });
  $("#h-group").addEventListener("change", async (e) => { h.group = e.target.value; h.page = 1; await loadHistory(); renderHistory(); });
}

/* 她现在的心情：表情、名字、强度、原因、她心里的一句话 */
function moodCard(m) {
  if (!m) return "";
  const hist = (m.history || []).slice(0, 4).map((h) => `<span>${esc(h.t)} ${esc(MOOD_LABEL[h.mood] || h.mood)}</span>`).join("");
  return `<div class="mood-card" style="--mc:${esc(m.color)}" title="愉快度 ${m.valence} · 精力 ${m.energy}">
    <div class="mood-top"><span class="mood-emoji" aria-hidden="true">${m.emoji}</span>
      <div><div class="mood-k">她现在的心情</div><div class="mood-name">${esc(m.label)}</div></div></div>
    <div class="mood-bar" aria-label="心情强度 ${m.intensity}%"><i style="width:${m.intensity}%"></i></div>
    <div class="mood-line">“${esc(m.line || "")}”</div>
    <div class="mood-why">${esc(m.reason || "")}</div>
    ${hist ? `<div class="mood-hist">${hist}</div>` : ""}
  </div>`;
}
const MOOD_LABEL = { happy: "开心", excited: "兴奋", clingy: "想撒娇", grumpy: "小脾气", sulky: "委屈", sleepy: "犯困", bored: "无聊", calm: "平静" };

/* ---------- 消息中心 ---------- */
const MSG_STATUS = {
  replied: ["ok", "已自动回复"], manual: ["ok", "已手动处理"], pending: ["warn", "待你处理"],
  skipped_sensitive: ["neutral", "跳过 · 敏感"], skipped_limit: ["neutral", "跳过 · 额度用完"], skipped_gone: ["neutral", "跳过 · 视频已删除"], skipped_old: ["neutral", "以前的版本没回"], merged: ["ok", "已一起回复"], uncertain: ["warn", "可能已发出"],
  failed: ["bad", "发送失败"], blocked: ["neutral", "不回复此人"], skipped_scope: ["neutral", "跳过 · 没关注她"],
};

/* 私信对象的头像：读到了抖音头像就显示，读不到（或图片加载失败）显示名字首字 */
function userAvatar(m, size = 44) {
  const letter = esc((m.user_name || "?").slice(0, 1));
  const src = m.user && m.user.avatar;
  if (!src) return `<span class="letter" aria-hidden="true">${letter}</span>`;
  return `<span class="u-avatar" style="width:${size}px;height:${size}px" aria-hidden="true">
    <img src="${esc(src)}" alt="" referrerpolicy="no-referrer"><b>${letter}</b></span>`;
}
/* 头像图片加载失败：换成名字首字（不用写在标签里的 onerror，放进 DeepSeek 设置页里也能用） */
document.addEventListener("error", (e) => {
  const img = e.target;
  if (!img || img.tagName !== "IMG" || !img.parentNode || !img.parentNode.classList || !img.parentNode.classList.contains("u-avatar")) return;
  img.parentNode.classList.add("broken");
  img.remove();
}, true);

function displayName(m) {
  return (m.user && m.user.nickname) || m.user_name || "";
}

function followText(u) {
  if (!u || u.follows_me === undefined || u.follows_me === null || u.follows_me < 0) return "还不确定有没有关注她";
  return u.follows_me ? "关注了她" : "没有关注她";
}

async function loadMessages() {
  const d = await call("get_messages", S.msgFilter);
  S.msgs = d.items;
  S.counts = d.counts;
  S.keepDays = d.comment_keep_days || 5;
  if (S.selMsg && !S.msgs.find((m) => m.id === S.selMsg)) S.selMsg = null;
  if (!S.selMsg && S.msgs.length) S.selMsg = S.msgs[0].id;
}

const KIND_TEXT = { at: "评论里 @ 了她", reply: "回复了她的评论", work: "评论了她的作品", dm: "私信", group: "群聊里 @ 了她" };

/* 同一个人的私信和评论区合成一组：左边每人只有一个框（显示最新的一条），右边按时间显示和 TA 的来回。
   群聊单独放：每个群一个框（不和群里那个人的私信混在一起），右边是群里 @ 她的消息和她的回复 */
function msgGroups() {
  const groups = new Map();
  for (const m of S.msgs) {          // S.msgs 是新的在前
    const isGroup = m.kind === "group";
    const key = isGroup ? `group:${m.group || "群聊"}` : `user:${m.user_name || ""}`;
    if (!groups.has(key)) groups.set(key, { key, group: isGroup ? (m.group || "群聊") : "", dm: false, cmt: false, owner: null, who: null, items: [] });
    const g = groups.get(key);
    g.items.push(m);
    if (isGroup) continue;
    if (m.kind === "dm") g.dm = true; else g.cmt = true;
    if (m.owner !== null && m.owner !== undefined && g.owner === null) g.owner = m.owner;
    if (!g.who && m.user) g.who = m;   // 读到过 TA 的头像、昵称的那一条
  }
  return Array.from(groups.values());
}
const groupWhere = (g) => (g.group ? "群聊" : g.dm && g.cmt ? "私信 + 评论区" : g.dm ? "私信" : "评论区");
const groupAvatar = (name, size = 44) => `<span class="letter" aria-hidden="true" style="width:${size}px;height:${size}px">群</span>`;

function renderInbox() {
  const c = S.counts || {};
  const tabs = [["all", "全部", c.all_count], ["dm", "私信", c.dm_count], ["group", "群聊", c.group_count],
    ["at", "评论区", c.at_count], ["pending", "待你处理", c.pending_count], ["skipped", "已跳过", c.skipped_count]]
    .map(([k, l, n]) => `<button type="button" role="tab" aria-selected="${S.msgFilter === k}" data-act="msg-filter" data-f="${k}">${l} · ${n || 0}</button>`).join("");
  const groups = msgGroups();
  const m = S.msgs.find((x) => x.id === S.selMsg);
  const cur = m ? groups.find((g) => g.items.includes(m)) : null;
  const list = groups.length ? groups.map((g) => {
    const top = g.items[0];
    const pend = g.items.filter((x) => x.status === "pending").length;
    const [cls, label] = MSG_STATUS[top.status] || ["neutral", top.status];
    return `<button type="button" class="msg-item" data-act="msg-sel" data-id="${top.id}" ${cur === g ? 'aria-current="true"' : ""}>
      ${g.group ? groupAvatar(g.group) : userAvatar(g.who || top)}
      <span style="display:flex;flex-direction:column;gap:4px;min-width:0;flex:1">
        <span class="who"><b>${g.group ? `群聊「${esc(g.group)}」` : `@${esc(displayName(g.who || top))}${g.owner !== null ? " · 主人" : ""} · ${groupWhere(g)}`}</b><span>${esc(hhmm(top.created_at))}</span></span>
        <span class="txt">${g.group ? `${esc(top.user_name || "群友")}：` : top.kind === "dm" ? "" : "［评论区］"}“${esc((top.content || "").slice(0, 60))}”</span>
        <span style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          <span class="pill ${cls}">${label}</span>
          ${g.items.length > 1 ? `<span class="pill neutral">共 ${g.items.length} 条</span>` : ""}
          ${pend ? `<span class="pill warn">${pend} 条待处理</span>` : ""}
        </span>
      </span></button>`;
  }).join("") : `<p class="empty">还没有消息</p>`;

  let detail = `<p class="empty">选一个人看看</p>`;
  if (m && cur) {
    const [cls, label] = MSG_STATUS[m.status] || ["neutral", m.status];
    // 最近的来回，旧的在上、新的在下；点一条可以对那一条做操作
    const SHOWN = 100;
    const who = cur.who || m;
    const talk = cur.items.slice(0, SHOWN).reverse().map((x) => {
      const [c2, l2] = MSG_STATUS[x.status] || ["neutral", x.status];
      return `
        <div class="talk-turn ${x.id === m.id ? "sel" : ""}">
          <button type="button" class="talk-meta" data-act="msg-sel" data-id="${x.id}">${esc(x.created_at.slice(5, 16))} · ${cur.group ? `${esc(x.user_name || "群友")} @ 了她` : KIND_TEXT[x.kind] || "私信"}${x.video_title && !cur.group ? ` · 视频：${esc(x.video_title.slice(0, 24))}` : ""} <span class="pill ${c2}">${l2}</span></button>
          <div class="them">${userAvatar(x.user ? x : cur.group ? x : who, 36)}<div class="bubble">${cur.group ? `<b>${esc(x.user_name || "群友")}：</b>` : ""}${esc(x.content)}</div></div>
          ${x.reply ? `<div class="me">${avatar(36)}<div class="bubble">${esc(x.reply)}</div></div>` : ""}
        </div>`;
    }).join("");
    const head = cur.group ? `群聊「${esc(cur.group)}」里 @ 她的消息`
      : `和 @${esc(displayName(who))} 的${cur.dm && cur.cmt ? "私信和评论区对话" : cur.dm ? "私信" : "评论区对话"}`;
    const card = cur.group ? `
      <div class="u-card">
        ${groupAvatar(cur.group, 56)}
        <div class="u-info">
          <b>群聊「${esc(cur.group)}」</b>
          <span>这里只放群里 @ 她的消息和她的回复（群里每一句话她都看、都记，没 @ 她不说话）；和群友的私信在各自的私信框里。</span>
          <span>选中的这条是 ${esc(m.user_name || "群友")} 发的</span>
        </div>
        <button type="button" class="btn btn-sm" data-act="mem-person" data-name="${esc(m.user_name)}">她对 ${esc(m.user_name || "TA")} 的记忆</button>
      </div>` : "";
    detail = `
      <div class="actions" style="justify-content:space-between"><h2>${HEART}${head}</h2><span class="pill neutral">${cur.items.length > SHOWN ? `最近 ${SHOWN} 条（共 ${cur.items.length} 条）` : `共 ${cur.items.length} 条`}</span></div>
      ${card}
      ${cur.group ? "" : `<div class="u-card">
        ${userAvatar(who, 56)}
        <div class="u-info">
          <b>${esc(displayName(who))}${cur.owner !== null ? `（主人${cur.owner ? "，她叫 TA “" + esc(cur.owner) + "”" : ""}）` : ""}</b>
          ${cur.dm ? `<span>抖音号：${esc((who.user && who.user.douyin_id) || "还没读到")}</span>
          <span>私信列表里的名字：${esc(m.user_name)} · ${followText(who.user)}</span>` : `<span>只在评论区聊过，还没有私信</span>`}
        </div>
        ${who.user && who.user.url ? `<button type="button" class="btn btn-sm" data-act="open-video" data-url="${esc(who.user.url)}">打开主页</button>` : ""}
        <button type="button" class="btn btn-sm" data-act="mem-person" data-name="${esc(m.user_name)}">她对 TA 的记忆</button>
      </div>`}
      <div class="chat talk" id="talk-box">${talk}</div>
      <p class="hint" style="margin:0">下面的操作针对选中的这一条（${esc(m.created_at.slice(5, 16))}，<span class="pill ${cls}">${label}</span>）；点上面某一条的时间可以换一条。</p>
      ${m.reason ? `<p style="margin:0;color:var(--warn-text)">${m.status === "replied" ? "" : "没有自动发出："}${esc(m.reason)}</p>` : ""}
      <dl class="meta">
        <div><dt>类型</dt><dd>${{ at: "评论 @", reply: "回复她的评论", work: "评论她的作品", group: "群聊里 @ 她" }[m.kind] || "私信"}</dd></div>
        <div><dt>收到时间</dt><dd>${esc(m.created_at)}</dd></div>
        <div><dt>花费</dt><dd>¥${Number(m.cost || 0).toFixed(3)} · ${m.tokens || 0} token</dd></div>
      </dl>
      <div class="field"><label for="manual-text">我来手动回复（会用她的账号发出去）</label>
        <textarea id="manual-text" class="input" rows="2" placeholder="输入你想回复的内容…">${esc(m.status === "pending" ? (m.reply || "") : "")}</textarea></div>
      <div class="actions">
        <button type="button" class="btn btn-primary" data-act="msg-do" data-do="manual">发送手动回复</button>
        ${m.video_url ? `<button type="button" class="btn" data-act="msg-do" data-do="open">在抖音中打开</button>` : ""}
        <button type="button" class="btn" data-act="msg-do" data-do="done">标记为已处理</button>
        <button type="button" class="btn btn-danger" data-act="msg-do" data-do="block">以后不回复此人</button>
      </div>`;
  }
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>消息中心</h1><p>谁 @ 了她、谁给她发了私信，她是怎么回的，都在这里。同一个人的私信和评论区消息合在一个框里；群聊单独放，每个群一个框，不和私信混在一起。私信、群聊记录一直保留；评论区的记录，和这个人 ${S.keepDays || 5} 天没有新一轮对话就自动删除</p></div>
      <button type="button" class="btn" data-act="check-inbox">立即检查新消息</button></header>
    <div class="tabs" role="tablist" aria-label="筛选">${tabs}</div>
    <div class="row">
      <section class="card msg-list grow-2" aria-label="消息列表（每人一条）">${list}</section>
      <section class="card grow-3">${detail}</section>
    </div>`;
  const box = $("#talk-box"); if (box) box.scrollTop = box.scrollHeight;
}

/* ---------- 记忆 ---------- */
const MEM_KIND = { video: "看过的视频", dm: "私信", thread: "评论区", at: "被 @", post: "发作品", note: "你告诉她的", self: "她自己", group: "群聊" };
const IMPORTANCE = [[1, "1 · 小事"], [2, "2"], [3, "3 · 一般"], [4, "4"], [5, "5 · 重要（永远不忘）"]];

async function loadMemory() {
  S.mem.data = await call("get_memory", S.mem.tab, S.mem.q, S.mem.person);
}

function renderMemory() {
  const d = S.mem.data || {};
  const tabs = [["events", "具体的事"], ["people", "私信好友"], ["mytaste", "她的口味"], ["learned", "她学到的"], ["taste", "主人的口味"], ["faded", "淡忘的"], ["diary", "日记"]]
    .map(([k, l]) => `<button type="button" role="tab" aria-selected="${S.mem.tab === k}" data-act="mem-tab" data-t="${k}">${l}</button>`).join("");
  let body = "";
  if (S.mem.tab === "events") {
    const rows = (d.events || []).map((r) => `
      <tr>
        <td style="white-space:nowrap;color:var(--muted)">${esc(r.day.slice(5))}<br>${esc(MEM_KIND[r.kind] || r.kind)}</td>
        <td>${esc(r.summary)}${r.person ? `<br><small style="color:var(--muted)">和 ${esc(r.person)} 有关</small>` : ""}</td>
        <td style="white-space:nowrap">${r.kept ? `<span class="pill ok">不会忘</span>` : `<span class="pill ${r.now < 0.5 ? "warn" : "neutral"}">强度 ${r.now}</span>`}<br><small style="color:var(--muted)">想起 ${r.recalls} 次 · 半衰期 ${Math.round(r.half_life)} 天</small></td>
        <td><label class="sr-only" for="imp-${r.id}">重要程度</label><select id="imp-${r.id}" class="input mem-imp" data-id="${r.id}" style="min-width:150px">${IMPORTANCE.map(([v, l]) => `<option value="${v}" ${r.importance === v ? "selected" : ""}>${l}</option>`).join("")}</select></td>
        <td><button type="button" class="btn btn-sm btn-danger" data-act="mem-del" data-id="${r.id}">删除</button></td>
      </tr>`).join("");
    body = `
      <section class="card"><h2>${HEART}她记得的事${S.mem.person ? `（和 ${esc(S.mem.person)} 有关的）` : ""}</h2>
        <p class="hint" style="margin:0">一共 ${d.total || 0} 条。每条记忆的强度每 ${d.half_life || 30} 天减半；被想起一次，强度回升、半衰期变长。强度低于 ${d.forget_below || 0.25} 就会忘掉（细节删除，只留在当天的日记里）。重要程度设成 5 的、和主人有关的永远不忘。</p>
        <div class="actions">
          <label class="sr-only" for="mem-q">搜索记忆</label><input id="mem-q" class="input" style="max-width:260px" placeholder="搜一搜，比如 橘猫" value="${esc(S.mem.q)}">
          <button type="button" class="btn btn-sm" data-act="mem-search">搜索</button>
          ${S.mem.person || S.mem.q ? `<button type="button" class="btn btn-sm" data-act="mem-clear">看全部</button>` : ""}
        </div>
        <div class="actions"><label class="sr-only" for="mem-note">告诉她一件要记住的事</label><input id="mem-note" class="input" placeholder="告诉她一件要一直记住的事，比如：我喜欢橘猫，不吃香菜">
          <button type="button" class="btn btn-sm" data-act="mem-note">让她记住</button></div>
        ${rows ? `<div class="table-wrap"><table class="oss-table mem-table"><thead><tr><th>哪天</th><th>内容</th><th>记得多牢</th><th>重要程度</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="empty">还没有记忆。她刷视频、回私信之后，这里会慢慢多起来</p>`}
      </section>`;
  } else if (S.mem.tab === "people") {
    const cards = (d.people || []).map((p) => `
      <section class="card">
        <div class="actions" style="justify-content:space-between"><h2>${HEART}${esc(p.name)}${p.owner ? ` <span class="pill ok">主人</span>` : ""}</h2><span style="color:var(--muted)">聊过 ${p.chats} 次 · ${p.n} 条记忆 · 上次 ${esc((p.last_at || "").slice(5, 16))}</span></div>
        ${p.card ? `<p style="margin:0">${esc(p.card)}</p>` : `<p style="margin:0;color:var(--muted)">还没整理出印象（再聊几次会自动整理，也可以点“现在整理”）</p>`}
        <dl class="meta">
          <div><dt>说话风格</dt><dd>${esc(p.style || "—")}</dd></div>
          <div><dt>常聊的话题</dt><dd>${esc(p.topics || "—")}</dd></div>
          <div><dt>要记住的事</dt><dd>${esc(p.facts || "—")}</dd></div>
        </dl>
        <div class="actions">
          <button type="button" class="btn btn-sm" data-act="mem-person" data-name="${esc(p.name)}">看和 TA 有关的记忆</button>
          <button type="button" class="btn btn-sm" data-act="mem-card" data-name="${esc(p.name)}">现在整理印象</button>
          <button type="button" class="btn btn-sm btn-danger" data-act="mem-forget" data-name="${esc(p.name)}">忘掉这个人</button>
        </div>
      </section>`).join("");
    body = `<p class="hint" style="margin:0">只有和她私信聊过的人才有印象卡。评论区里的人不建卡：她只记那一串评论和那个视频的上下文，过几天就淡了。</p>
      ${cards || `<section class="card"><p class="empty">还没有私信好友</p></section>`}`;
  } else if (S.mem.tab === "learned") {
    const SRC = { video: "刷到的视频", comment: "评论区", dm: "私信" };
    const rows = (d.knowledge || []).map((k) => `
      <tr>
        <td style="white-space:nowrap;color:var(--muted)">${esc((k.updated_at || "").slice(5, 10))}<br>${esc(k.topic || "")}</td>
        <td>${esc(k.fact)}<br><small style="color:var(--muted)">从${esc(SRC[k.source] || k.source)}${k.ref && k.source !== "dm" ? `《${esc(k.ref)}》` : ""}学到的${k.uses ? ` · 用上过 ${k.uses} 次` : ""}</small></td>
        <td style="white-space:nowrap">${k.status === "candidate"
          ? `<span class="pill warn" title="又在别处见到 ${3 - Math.min(3, k.hits || 1)} 次（而且在两天以上见到）就算确认">候选 · 见到 ${k.hits || 1} 次</span>`
          : `<span class="pill ${k.confidence >= 0.8 ? "ok" : "neutral"}">${k.confidence >= 0.8 ? "确认 · 很确定" : "确认 · 比较确定"}</span>`}</td>
        <td style="white-space:nowrap">${k.status === "candidate" ? `<button type="button" class="btn btn-sm" data-act="know-ok" data-id="${k.id}">确认</button> ` : ""}<button type="button" class="btn btn-sm btn-danger" data-act="know-del" data-id="${k.id}">删除</button></td>
      </tr>`).join("");
    body = `
      <section class="card"><h2>${HEART}她自己学到的东西</h2>
        <p class="hint" style="margin:0">她每天刷视频、看评论区、和别人私信聊天的时候，会把觉得新鲜的东西记下来；攒够一批（或者隔一天）自己整理一次：
          新东西记下，和以前学到的说的是一回事就合并，发现以前理解错了就改掉。刚学到的先当“候选”，在两天以上又见到同样的说法（一共 3 次）才算确认，你也可以直接确认或删掉；候选 30 天没再见到就忘掉。
          聊天、评论的时候用得上就会自然地用（候选会说得保守一点）。不记具体某个人的隐私。
          现在一共 ${d.total || 0} 条（其中候选 ${d.candidates || 0} 条），还有 ${d.waiting || 0} 条见闻等着整理。</p>
        <div class="actions">
          <label class="sr-only" for="mem-q">搜索学到的东西</label><input id="mem-q" class="input" style="max-width:260px" placeholder="搜一搜，比如 梗" value="${esc(S.mem.q)}">
          <button type="button" class="btn btn-sm" data-act="mem-search">搜索</button>
          ${S.mem.q ? `<button type="button" class="btn btn-sm" data-act="mem-clear">看全部</button>` : ""}
          <button type="button" class="btn btn-sm" data-act="learn-now" ${d.waiting ? "" : "disabled"}>现在整理一次</button>
        </div>
        ${rows ? `<div class="table-wrap"><table class="oss-table mem-table"><thead><tr><th>哪天</th><th>学到的</th><th>把握</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="empty">还没有学到的东西。她刷一阵视频、聊几次天以后，这里会慢慢多起来</p>`}
      </section>`;
  } else if (S.mem.tab === "faded") {
    const rows = (d.faded || []).map((m) => `
      <tr>
        <td style="white-space:nowrap;color:var(--muted)">${esc((m.day || "").slice(5))}<br>${esc(MEM_KIND[m.kind] || m.kind || "")}</td>
        <td>${esc(m.summary || "")}${m.person ? `<br><small style="color:var(--muted)">和 ${esc(m.person)} 有关</small>` : ""}</td>
        <td style="white-space:nowrap;color:var(--muted)">${esc((m.archived_at || "").slice(5, 10))} 淡忘</td>
        <td style="white-space:nowrap"><button type="button" class="btn btn-sm" data-act="faded-back" data-id="${m.id}">想起来</button>
          <button type="button" class="btn btn-sm btn-danger" data-act="faded-del" data-id="${m.id}">彻底删除</button></td>
      </tr>`).join("");
    body = `
      <section class="card"><h2>${HEART}她淡忘了的事</h2>
        <p class="hint" style="margin:0">记得不牢的事慢慢就淡忘了：她平时不会再主动想起，但没有丢——压缩以后留着（一共 ${d.total || 0} 条，只占 ${((d.bytes || 0) / 1024).toFixed(1)} KB）。
          以后有人聊起相关的事，她会“突然想起来”；你也可以点“想起来”把某一条放回去。</p>
        <div class="actions">
          <label class="sr-only" for="mem-q">搜索淡忘的事</label><input id="mem-q" class="input" style="max-width:260px" placeholder="搜一搜" value="${esc(S.mem.q)}">
          <button type="button" class="btn btn-sm" data-act="mem-search">搜索</button>
          ${S.mem.q ? `<button type="button" class="btn btn-sm" data-act="mem-clear">看全部</button>` : ""}
        </div>
        ${rows ? `<div class="table-wrap"><table class="oss-table mem-table"><thead><tr><th>哪天</th><th>那件事</th><th>什么时候淡忘的</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="empty">还没有淡忘的事</p>`}
      </section>`;
  } else if (S.mem.tab === "mytaste") {
    const pf = d.profile || {};
    const LISTS = [["loves", "一直喜欢的", "ok"], ["rising", "最近迷上的", "ok"], ["tired", "有点看腻的", "warn"], ["curious", "听人说起、想去看看的", "neutral"]];
    const lists = LISTS.filter(([k]) => (pf[k] || []).length).map(([k, l, c]) => `<div><dt>${l}</dt><dd>${(pf[k] || []).map((t) => `<span class="pill ${c}">${esc(t)}</span>`).join(" ")}</dd></div>`).join("");
    const rows = (d.topics || []).map((t) => `
      <tr>
        <td>${esc(t.topic)}</td>
        <td style="white-space:nowrap"><span class="pill ${t.score >= 1 ? "ok" : t.score < 0 ? "bad" : "neutral"}">${t.score}</span>${t.trend >= 0.6 ? ` <small style="color:var(--brand)">↑ 更喜欢了</small>` : t.trend <= -0.6 ? ` <small style="color:var(--muted)">↓ 淡了</small>` : ""}</td>
        <td style="white-space:nowrap;color:var(--muted)">刷到 ${t.seen} 个 · 8 分以上 ${t.loved} 个 · 点赞 / 收藏 / 评论 ${t.acted} 个 · 聊到 ${t.talked} 次</td>
        <td style="white-space:nowrap;color:var(--muted)">${esc((t.last_at || "").slice(5, 16))}</td>
      </tr>`).join("");
    body = `
      <section class="card"><div class="actions" style="justify-content:space-between"><h2>${HEART}她最近的口味</h2>
          <button type="button" class="btn btn-sm" data-act="taste-think">让她现在想一想</button></div>
        <p class="hint" style="margin:0">不用你设置：人设里的兴趣（${esc((d.start || []).join("、") || "没写")}）只是她一开始的样子，之后爱看什么全跟着她自己的经历变——
          刷到的视频给了几分、点没点赞、收没收藏、写没写评论，私信和评论区里别人聊起的、她自己说起的，都会让那一类的分数涨一点或掉一点；每一类每天还会自然淡 5%，好久没刷到、没聊到的慢慢就不那么喜欢了。
          每天（或者攒够一批经历）她会回头看看自己，写一段“我最近的口味”，带进她说的每一句话里（刷视频、回私信、回评论、找主人聊天都是同一个她）；刷视频时看腻了的那一类少看一点，听人说起的那一类多看看。
          现在有 ${d.waiting || 0} 件新经历还没想过。</p>
        ${pf.line ? `<p style="margin:10px 0 0;font-size:1.05em">“${esc(pf.line)}”</p><small style="color:var(--muted)">${esc((pf.at || "").slice(5, 16))} 想的</small>` : `<p class="empty">她还没回头想过自己的口味：刷一阵视频、聊几次天以后会自己想</p>`}
        ${lists ? `<dl class="meta">${lists}</dl>` : ""}
      </section>
      <section class="card"><h2>${HEART}每一类视频现在有多喜欢</h2>
        ${rows ? `<div class="table-wrap"><table class="oss-table mem-table"><thead><tr><th>哪一类</th><th>喜欢程度</th><th>经历</th><th>最近一次</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="empty">还没有。她刷视频、聊天以后这里会慢慢多起来</p>`}
      </section>`;
  } else if (S.mem.tab === "taste") {
    const ST = { sent: ["neutral", "等 TA 反应"], liked: ["ok", "TA 喜欢"], neutral: ["neutral", "一般"], disliked: ["bad", "TA 不喜欢"], ignored: ["neutral", "没反应"] };
    const cards = (d.owners || []).map((o) => {
      const chips = (o.taste || []).map((t) => `<span class="pill ${t.like >= 0.55 ? "ok" : t.like < 0.3 ? "bad" : "neutral"}" title="把握：${t.evidence} 次证据${t.said ? "，TA 自己说过" + t.said : ""}">${esc(t.topic)} ${Math.round(t.like * 100)}%</span>`).join(" ");
      const shares = (o.shares || []).map((x) => {
        const [c, l] = ST[x.status] || ["neutral", x.status];
        return `<li>${esc((x.created_at || "").slice(5, 16))} · ${x.way === "dm" ? "私信分享" : "评论里 @"} 《${esc((x.title || "（无文案）").slice(0, 24))}》（${esc(x.topic || "")}） <span class="pill ${c}">${l}</span></li>`;
      }).join("");
      return `<section class="card">
        <div class="actions" style="justify-content:space-between"><h2>${HEART}${esc(o.call || o.name)}${o.call ? `（${esc(o.name)}）` : ""}</h2>
          <button type="button" class="btn btn-sm" data-act="taste-reset" data-name="${esc(o.name)}">重新了解</button></div>
        <p style="margin:0">${o.profile ? esc(o.profile) : `<span style="color:var(--muted)">还不了解 TA 的口味：先少分享、多聊天，慢慢就知道了</span>`}</p>
        ${chips ? `<div class="chips" style="margin-top:8px">${chips}</div>` : ""}
        ${shares ? `<h3 class="sub-h">最近分享给 TA 的</h3><ul style="margin:0;padding-left:18px;line-height:1.9">${shares}</ul>` : ""}
      </section>`;
    }).join("");
    body = `<p class="hint" style="margin:0">她不会什么视频都分享给主人、都 @ 主人：主人在聊天里说过喜欢 / 不喜欢看什么，分享以后 TA 是喜欢、一般、不喜欢还是没反应，她都记着，
      越了解越只挑 TA 真想看的（百分比是她觉得主人会喜欢这类视频的把握）。同一类视频一天最多分享一次。</p>
      ${cards || `<section class="card"><p class="empty">还没有设主人（在“规则与预算 → 主人”里设置）</p></section>`}`;
  } else {
    const LV = { day: "日记", week: "周记", month: "月记" };
    const items = (d.diary || []).map((x) => `
      <section class="card">
        <div class="actions" style="justify-content:space-between"><h2>${HEART}${esc(x.period)} · ${LV[x.level] || x.level}${x.mood ? ` · ${esc(x.mood)}` : ""}</h2>
          <button type="button" class="btn btn-sm btn-danger" data-act="mem-diary-del" data-id="${x.id}">删除</button></div>
        <p style="margin:0;line-height:1.9;white-space:pre-wrap">${esc(x.content)}</p>
      </section>`).join("");
    body = `<p class="hint" style="margin:0">她每天写一篇大约 500 字的日记（同一件事只写一次）。过完的一周合并成周记，过完的一个月合并成月记；一个多月以前的日记只留周记，半年以前的只留月记。</p>
      ${items || `<section class="card"><p class="empty">还没有日记。过完一天（或者当天活跃时段结束后）她会自己写</p></section>`}`;
  }
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>记忆</h1><p>她记得什么、对谁有什么印象、自己学到了什么、了解到主人爱看什么、每天写了什么日记。你可以删掉某条记忆、调整它有多重要，或者让她忘掉某个人</p></div></header>
    <div class="tabs" role="tablist" aria-label="记忆分类">${tabs}</div>
    ${body}`;
  const q = $("#mem-q"); if (q) q.addEventListener("keydown", (e) => { if (e.key === "Enter") ACT["mem-search"](); });
}

/* ---------- 人设 ---------- */
const INTEREST_OPTIONS = ["户外旅行", "甜品美食", "穿搭", "萌宠", "数码", "手账文具", "美妆", "音乐", "游戏", "摄影剪辑", "健身", "读书"];

function renderPersona() {
  const p = S.persona;
  const interests = Array.from(new Set([...INTEREST_OPTIONS, ...(p.interests || [])]));
  const chips = interests.map((it) => `<button type="button" class="chip" aria-pressed="${(p.interests || []).includes(it)}" data-act="interest" data-v="${esc(it)}">${esc(it)}</button>`).join("");
  const grown = (p.grown_traits || []).map((t) => `<li>${esc(t.text)} <small style="color:var(--muted)">（${esc(t.since)} 起，强度 ${t.strength}）</small></li>`).join("");
  const tryLog = S.tryLog.map((x) => x.role === "them"
    ? `<div class="them"><span class="letter" aria-hidden="true">你</span><div class="bubble">${esc(x.text)}</div></div>`
    : `<div class="me">${avatar(36)}<div class="bubble">${esc(x.text)}</div></div>`).join("")
    || `<p class="empty">发一句话试试，比如“你是真人吗？”</p>`;

  $("#main").innerHTML = `
    <header class="page-head">
      <div><h1>人设</h1><p>她的性格不用调：照你给的提示词来，再跟着每天刷到的、聊到的自己慢慢长。这里只设兴趣标签、口头禅和性格提示词。</p></div>
      <button type="button" class="btn btn-primary" data-act="save-persona">保存</button>
    </header>
    <div class="row">
      <div class="col grow-3">
        <section class="card"><h2>${HEART}头像和个性签名</h2>
          <div class="avatar-box">
            ${avatar(112)}
            <div class="col" style="gap:8px">
              <div class="actions">
                <label class="btn btn-sm" for="avatar-file" style="display:inline-flex;align-items:center">从电脑上传照片</label>
                <input id="avatar-file" type="file" accept="image/png,image/jpeg,image/webp" class="sr-only">
                <button type="button" class="btn btn-sm" data-act="reset-avatar">用默认 Q 版形象</button>
              </div>
              <small style="color:var(--muted)">支持 JPG / PNG / WebP，会自动裁成正方形圆头像</small>
            </div>
          </div>
          <div class="field"><label for="p-signature">个性签名</label>
            <input id="p-signature" class="input" maxlength="80" value="${esc(p.signature)}">
            <small>点“同步到抖音简介”会自动加上 AI 标识：${esc(p.douyin_bio_preview || "")}</small></div>
          <div class="actions"><button type="button" class="btn btn-sm" data-act="sync-sig">同步到抖音简介</button></div>
          <div class="field"><label for="p-name">昵称</label><input id="p-name" class="input" maxlength="20" value="${esc(p.name)}"></div>
          <div class="field"><label for="p-bio">一句话简介</label><input id="p-bio" class="input" value="${esc(p.bio)}"></div>
        </section>
        <section class="card"><h2>${HEART}性格提示词</h2>
          <p class="hint" style="margin:0">上传一份 .md 格式的提示词文档，用它规范她的性格和说话方式；也可以在下面的输入框里直接写。两份都会带上（先文档、后输入框）。和“必须遵守”的底线冲突的部分不算数（AI 身份、不搞暧昧、不留联系方式……）。</p>
          <div class="actions">
            <label class="btn btn-sm" for="md-file" style="display:inline-flex;align-items:center">上传 .md 提示词</label>
            <input id="md-file" type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" class="sr-only">
            ${p.prompt_md ? `<span class="pill brand">已用：${esc(p.prompt_md_name || "提示词.md")}（${p.prompt_md.length} 字）</span><button type="button" class="btn btn-sm btn-danger" data-act="md-clear">不用这份文档</button>` : `<span class="pill">还没上传</span>`}
          </div>
          ${p.prompt_md ? `<details><summary>看看文档内容</summary><pre class="md-preview" style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(p.prompt_md)}</pre></details>` : ""}
          <div class="field"><label for="p-text">手动填写（可选）</label><textarea id="p-text" class="input" rows="6" maxlength="2000" placeholder="比如：元气满满、爱笑；说话爱用叠词；看到猫就走不动道；评论先夸一个具体的小细节再提问……">${esc(p.prompt_text || "")}</textarea></div>
        </section>
        <section class="card"><h2>${HEART}兴趣和口头禅</h2>
          <div class="field"><span class="label">她一开始感兴趣的内容（之后她的口味会跟着每天刷到的、聊到的自己慢慢变，在“记忆 → 她的口味”里看）</span><div class="chips">${chips}</div>
            <div class="actions"><input id="new-interest" class="input" style="max-width:220px" placeholder="自定义兴趣"><button type="button" class="btn btn-sm" data-act="add-interest">+ 添加</button></div></div>
          <div class="field"><label for="p-catch">口头禅（用顿号分开）</label><input id="p-catch" class="input" maxlength="200" value="${esc(p.catchphrases)}"></div>
        </section>
        <section class="card"><h2>${HEART}她自己长出来的性格</h2>
          <p class="hint" style="margin:0">每天她会回头看看这一天，把表现出来的性格特点写回记忆（半衰期 7 天：一直这样就越来越明显，不再这样就慢慢淡掉）。这里只能看，不能调。</p>
          ${grown ? `<ul style="margin:6px 0 0;line-height:1.9">${grown}</ul>` : `<p class="empty">还没有。刷几天视频、聊几天天就会慢慢长出来</p>`}
        </section>
        <section class="card" style="flex-direction:row;align-items:flex-start;gap:14px">
          <input type="checkbox" checked disabled id="ai-flag" style="margin-top:2px">
          <div><label for="ai-flag" style="font-weight:700">公开 AI 身份（固定开启）</label>
          <p style="margin:6px 0 0;color:var(--muted);line-height:1.7">有人认真问“你是不是真人”，她会如实回答自己是 AI；同步到抖音的简介会带上 AI 标识。这是抖音规则和国家 AI 内容标识的要求，关不掉哦。</p></div>
        </section>
      </div>
      <section class="card grow-2"><h2>${HEART}和她聊两句试试</h2>
        <p class="hint">输入一条别人的评论或私信，看看她会怎么回（会消耗少量 token，先保存再试效果更准）</p>
        <div class="try-box chat" id="try-box">${tryLog}</div>
        <div class="actions" style="flex-wrap:nowrap">
          <label for="try-input" class="sr-only">测试消息</label>
          <input id="try-input" class="input" placeholder="输入一条测试消息…">
          <button type="button" class="btn btn-primary" data-act="try-send">发送</button>
        </div>
      </section>
    </div>`;
  $("#avatar-file").addEventListener("change", onAvatarFile);
  $("#md-file").addEventListener("change", onPromptFile);
  $("#try-input").addEventListener("keydown", (e) => { if (e.key === "Enter") ACT["try-send"](); });
  const box = $("#try-box"); box.scrollTop = box.scrollHeight;
}

function collectPersona() {
  const p = S.persona;
  return {
    name: $("#p-name").value.trim(), bio: $("#p-bio").value.trim(),
    signature: $("#p-signature").value.trim(), catchphrases: $("#p-catch").value.trim(),
    prompt_text: $("#p-text").value.trim(), prompt_md: p.prompt_md || "", prompt_md_name: p.prompt_md_name || "",
    interests: p.interests || [],
  };
}

function onPromptFile(e) {
  const f = e.target.files && e.target.files[0];
  if (!f) return;
  if (!/\.(md|markdown|txt)$/i.test(f.name)) return toast("请选 .md 格式的提示词文档", true);
  if (f.size > 200 * 1024) return toast("文档太大了：提示词一般几千字以内就够", true);
  const reader = new FileReader();
  reader.onload = () => {
    const text = String(reader.result || "").replace(/^﻿/, "");
    S.persona = { ...S.persona, ...collectPersona(), prompt_md: text.slice(0, 6000), prompt_md_name: f.name };
    renderPersona();
    toast(text.length > 6000 ? "文档超过 6000 字，只用前 6000 字；点“保存”生效" : "读好了，点右上角“保存”生效");
  };
  reader.readAsText(f, "utf-8");
}

function onAvatarFile(e) {
  const f = e.target.files && e.target.files[0];
  if (!f) return;
  if (f.size > 15 * 1024 * 1024) return toast("图片太大了，请选 15MB 以内的照片", true);
  const reader = new FileReader();
  reader.onload = async () => {
    const url = await call("upload_avatar", reader.result);
    S.st.persona.avatar_url = url;
    S.persona = { ...S.persona, ...collectPersona() };
    renderSide(); renderPersona();
    toast("头像换好啦");
  };
  reader.readAsDataURL(f);
}

/* ---------- 模型 ---------- */
const TASKS = [
  ["vision", "看视频、判断要不要互动", "最好用能识图的模型 · 调用最多，建议用便宜的", true],
  ["write", "写评论、回复 @ 和私信", "决定她“像不像她自己”", false],
  ["safety", "敏感内容检查", "每条要发出的内容都会先过一遍，用便宜的就行", false],
  ["fallback", "备用模型", "主模型连不上时自动切换", false],
];

function modelOptions(provs, splitVision) {
  const keyed = provs.filter((x) => x.has_key && x.models.length);
  if (!keyed.length) return '<option value="">（先在上面填好 API Key 和模型名称，并点“保存这家”）</option>';
  const opt = (x, m) => `<option value="${esc(x.id + "|" + m)}">${esc(x.name.split("（")[0])} · ${esc(m)}</option>`;
  if (!splitVision) return '<option value="">（不设置）</option>' + keyed.flatMap((x) => x.models.map((m) => opt(x, m))).join("");
  const see = keyed.flatMap((x) => x.models.filter((m) => x.vision_models.includes(m)).map((m) => opt(x, m))).join("");
  const blind = keyed.flatMap((x) => x.models.filter((m) => !x.vision_models.includes(m)).map((m) => opt(x, m))).join("");
  return '<option value="">（不设置）</option>'
    + (see ? `<optgroup label="能看画面">${see}</optgroup>` : "")
    + (blind ? `<optgroup label="不能看画面（只看文案和评论判断）">${blind}</optgroup>` : "");
}

function visionChecks(models) {
  if (!models.length) return '<small style="color:var(--muted)">先填写模型名称</small>';
  return models.map((m) => `<label class="chip" style="cursor:pointer"><input type="checkbox" data-vm="${esc(m)}" ${S.visDraft.has(m) ? "checked" : ""} style="width:18px;height:18px">${esc(m)}</label>`).join("");
}

function currentModels() {
  return $("#m-models").value.replace(/，/g, ",").split(",").map((s) => s.trim()).filter(Boolean);
}

function renderModels() {
  const provs = S.providers;
  const p = provs.find((x) => x.id === S.selProv) || provs[0];
  if (!S.visDraft || S.visDraftFor !== p.id) { S.visDraft = new Set(p.vision_models); S.visDraftFor = p.id; }
  const list = provs.map((x) => `
    <label class="prov${x.id === p.id ? " sel" : ""}"><input type="radio" name="prov" value="${x.id}" ${x.id === p.id ? "checked" : ""} data-act="prov-sel">
      <span style="flex:1">${esc(x.name)}</span>
      ${x.dsh_key ? '<span class="pill ok">用 DeepSeek 的 Key</span>' : x.has_key ? '<span class="pill ok">已配置</span>' : '<span style="font-size:12px;color:var(--muted)">未配置</span>'}</label>`).join("");
  const anySee = provs.some((x) => x.has_key && x.vision_models.length);
  const tasks = TASKS.map(([k, label, hint, vision]) => `
    <div class="task-row"><div class="what"><label for="task-${k}" style="font-weight:700">${label}</label><small>${hint}</small>
      ${vision && !anySee ? '<small style="color:var(--warn-text)">还没有勾选“能识图”的模型。在上面的模型名称下面勾选能看图的模型并保存；不勾也能用，她会只看文案和评论来判断。</small>' : ""}</div>
      <select id="task-${k}" class="input">${modelOptions(provs, vision)}</select></div>`).join("");

  $("#main").innerHTML = `
    <header class="page-head"><div><h1>模型与 API Key</h1><p>${IN_DSH ? "插件版默认直接用 DeepSeek Harness 自己的 DeepSeek API Key，不用再填；想用别家的模型再在这里填" : "这是她的“小脑袋”～填入任意一家的 API Key 就能用，也可以配好几家，按任务分工"}</p></div></header>
    <div class="row">
      <fieldset class="card grow-2" style="padding:10px;gap:4px;margin:0"><legend class="sr-only">模型服务商</legend>${list}</fieldset>
      <div class="col grow-3">
        <section class="card">
          <div class="actions" style="justify-content:space-between"><h2>${HEART}${esc(p.name)}</h2>
            ${p.key_url ? `<a href="${esc(p.key_url)}" target="_blank" rel="noopener">去哪里获取 API Key？</a>` : ""}</div>
          <div class="field"><label for="m-key">API Key</label>
            <div class="actions" style="flex-wrap:nowrap"><input id="m-key" type="password" class="input" autocomplete="off" placeholder="${p.dsh_key ? "已自动用 DeepSeek Harness 的 API Key，不用填（想换成别的 Key 再粘贴）" : p.has_key ? "已保存：" + esc(p.key_mask) + "（不改就留空）" : "粘贴你的 API Key"}">
            <button type="button" class="btn btn-sm" data-act="toggle-key">显示</button></div>
            <small>${p.dsh_key ? "插件版直接用 DeepSeek Harness「设置 → 模型」里的那把 Key（只在这台电脑上用，不保存、不上传）；只有单独运行的桌面版才需要在这里填。" : "只保存在这台电脑上，用 Windows 系统加密存储，不会上传到任何地方"}</small></div>
          <div class="grid">
            <div class="field"><label for="m-url">接口地址</label><input id="m-url" class="input" value="${esc(p.base_url)}"></div>
            <div class="field"><label for="m-proxy">网络代理（可选）</label><input id="m-proxy" class="input" value="${esc(p.proxy)}" placeholder="例如 http://127.0.0.1:7890"></div>
          </div>
          <div class="field"><label for="m-models">模型名称（多个用逗号隔开）</label><input id="m-models" class="input" value="${esc(p.models.join(", "))}" placeholder="按服务商官网填写模型名"></div>
          <div class="grid">
            <div class="field"><label for="m-pin">输入单价（元 / 百万 token）</label><input id="m-pin" type="number" step="0.01" min="0" class="input" value="${p.price_in || ""}" placeholder="按服务商官网填写"></div>
            <div class="field"><label for="m-pout">输出单价（元 / 百万 token）</label><input id="m-pout" type="number" step="0.01" min="0" class="input" value="${p.price_out || ""}" placeholder="按服务商官网填写"></div>
          </div>
          <div class="field"><span class="label">哪些模型能识图（看视频画面需要，按服务商官网说明勾选）</span>
            <div class="chips" id="m-vision-list">${visionChecks(p.models)}</div></div>
          <details class="field"><summary style="cursor:pointer;color:var(--sub)">高级：额外请求参数（JSON，一般不用改）</summary>
            <textarea id="m-extra" class="input" rows="2" style="margin-top:8px" placeholder='例如 {"thinking": {"type": "disabled"}}'>${esc(p.request_extra)}</textarea>
            <small>会原样加进每次请求里。DeepSeek 默认填了关闭思考模式，否则短回复可能是空的。</small></details>
          <div class="actions">
            <button type="button" class="btn btn-primary" data-act="save-prov">保存这家</button>
            <button type="button" class="btn" data-act="test-prov">测试连接</button>
            ${(p.own_key ?? p.has_key) ? `<button type="button" class="btn btn-danger" data-act="clear-key">删除 Key</button>` : ""}
          </div>
          <div id="test-result" style="display:flex;flex-direction:column;gap:6px"></div>
          <small style="color:var(--muted)">填了单价，仪表盘才能算出每天花了多少钱，到上限时她会自动停下。</small>
        </section>
        <section class="card"><h2>${HEART}任务分工</h2>
          <p class="hint">便宜的模型做量大的活，好一点的模型写要发出去的话，能省不少钱。只有已配置 Key 的服务商会出现在这里。</p>
          ${tasks}
          <div class="actions"><button type="button" class="btn btn-primary" data-act="save-tasks">保存分工</button></div>
        </section>
      </div>
    </div>`;
  for (const [k] of TASKS) {
    const t = S.tasks[k] || {};
    const sel = $("#task-" + k);
    if (!t.provider || !t.model) continue;
    const v = t.provider + "|" + t.model;
    if (![...sel.options].some((o) => o.value === v)) {
      // 之前选的模型现在不可用了（删了 Key 或改了模型名），明确告诉用户，而不是显示一片空白
      sel.insertAdjacentHTML("afterbegin", `<option value="${esc(v)}">（已失效：${esc(t.model)}，请重新选择）</option>`);
    }
    sel.value = v;
  }
  $("#m-models").addEventListener("input", () => { $("#m-vision-list").innerHTML = visionChecks(currentModels()); });
  $("#m-vision-list").addEventListener("change", (e) => {
    const m = e.target.dataset && e.target.dataset.vm;
    if (!m) return;
    if (e.target.checked) S.visDraft.add(m); else S.visDraft.delete(m);
  });
}

function collectProvider() {
  const models = currentModels();
  return {
    id: S.selProv, api_key: $("#m-key").value.trim(), base_url: $("#m-url").value.trim(), proxy: $("#m-proxy").value.trim(),
    models, vision_models: models.filter((m) => S.visDraft.has(m)),
    price_in: $("#m-pin").value, price_out: $("#m-pout").value, request_extra: $("#m-extra").value.trim(),
  };
}

/* ---------- 规则 ---------- */
const LIMITS = [["videos", "看视频（个）"], ["likes", "点赞（次）"], ["collects", "收藏视频（个）"], ["comments", "发评论（条）"],
  ["comment_likes", "赞别人的评论（次）"], ["comment_replies", "回复别人的评论（条）"], ["cost", "模型花费（元）"]];
// 回复找她的人（@、评论回复、作品评论、私信）不设上限：有人找她就回

function renderRules() {
  const r = S.rules;
  const limits = LIMITS.map(([k, l]) => `<div class="field"><label for="l-${k}">${l}</label><input id="l-${k}" type="number" min="0" step="${k === "cost" ? "0.5" : "1"}" class="input" value="${r.limits[k]}"></div>`).join("");
  const topics = Object.keys(r.topic_keywords || {}).map((t) => `<button type="button" class="chip" aria-pressed="${r.topics.includes(t)}" data-act="topic" data-v="${esc(t)}" title="${esc((r.topic_keywords[t] || []).join("、"))}">${esc(t)}</button>`).join("");
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>规则与预算</h1><p>和她约法三章：每天做多少事、花多少钱、哪些话题不碰。任何一项到上限，她当天就乖乖停下～</p></div>
      <button type="button" class="btn btn-primary" data-act="save-rules">保存</button></header>
    <div class="row">
      <div class="col grow-1">
        <section class="card"><h2>${HEART}每日上限</h2><div class="grid-sm">${limits}</div></section>
        <section class="card"><h2>${HEART}节奏</h2><p class="hint">慢慢来、带点随机，更像真人的习惯，也更不容易触发平台风控</p>
          <div class="grid">
            <div class="field"><span class="label" id="r-start-lab">活跃开始</span>${timeField("r-start", r.active_start)}</div>
            <div class="field"><span class="label" id="r-end-lab">活跃结束</span>${timeField("r-end", r.active_end)}</div>
            <div class="field"><label for="r-dmin">每个视频最少停留（秒）</label><input id="r-dmin" type="number" min="3" class="input" value="${r.dwell_min}"></div>
            <div class="field"><label for="r-dmax">每个视频最多停留（秒）</label><input id="r-dmax" type="number" min="5" class="input" value="${r.dwell_max}"></div>
            <div class="field"><label for="r-every">连续刷多少个后休息</label><input id="r-every" type="number" min="1" class="input" value="${r.rest_every}"></div>
            <div class="field"><label for="r-rmin">休息最少（分钟）</label><input id="r-rmin" type="number" min="1" class="input" value="${r.rest_min}"></div>
            <div class="field"><label for="r-rmax">休息最多（分钟）</label><input id="r-rmax" type="number" min="1" class="input" value="${r.rest_max}"></div>
            <div class="field"><label for="r-thr">感兴趣到几分才细看（0–10）</label><input id="r-thr" type="number" min="0" max="10" class="input" value="${r.interest_threshold}"></div>
            <div class="field"><label for="r-frames">每个视频截几帧</label><input id="r-frames" type="number" min="1" max="6" class="input" value="${r.frames_per_video}"></div>
          </div></section>
        <section class="card"><h2>${HEART}回复规则</h2>
          <h3 class="sub-h">刷视频时</h3>
          <p class="hint" style="margin:0">点不点赞、评不评论、收不收藏，由她按自己的性格、兴趣和记忆判断（人设页里调）；这里的每日上限会按活跃时段匀着用。同一个视频她只评论一次。</p>
          <label class="toggle-row"><span>听视频里的声音（把说的话、唱的词转成文字一起判断；浏览器是静音播放的，不会吵到你）<span class="hint" style="display:block;margin:2px 0 0">${listenHint(r)}</span></span><input id="r-listen" type="checkbox" ${r.listen_enabled !== false ? "checked" : ""}></label>
          <div class="toggle-row"><label for="r-lmodel">语音模型</label>
            <select id="r-lmodel" class="input" style="max-width:260px">${[["tiny", "tiny：最快（约 75MB）"], ["base", "base：推荐（约 145MB）"], ["small", "small：最准、最慢（约 480MB）"]].map(([k, v]) => `<option value="${k}" ${(r.listen_model || "base") === k ? "selected" : ""}>${v}</option>`).join("")}</select></div>
          <label class="toggle-row"><span>刷到广告直接划走（不看、不点赞、不评论，也不花模型的钱）</span><input id="r-ads" type="checkbox" ${r.skip_ads !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>刷到特别喜欢、想以后再看的视频时收藏（她自己决定收不收）</span><input id="r-col" type="checkbox" ${r.collect_enabled !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>刷视频时给喜欢的评论点赞、回复别人的评论</span><input id="r-cm" type="checkbox" ${r.engage_comments !== false ? "checked" : ""}></label>
          <div class="field"><label for="r-wex">不想让她看的关键词（逗号分隔）<span class="hint" style="display:block;margin:2px 0 0">视频标题、作者、话题里出现这些词就直接划走：不看、不互动，也不花模型的钱。</span></label><input id="r-wex" class="input" placeholder="比如：赌博, 恐怖" value="${esc((r.watch_exclude || []).join(", "))}"></div>
          <div class="field"><label for="r-wpr">想让她多看的关键词（逗号分隔）<span class="hint" style="display:block;margin:2px 0 0">出现这些词时她会更感兴趣一点（兴趣 +1），但还是她自己决定互不互动。</span></label><input id="r-wpr" class="input" placeholder="比如：猫, 做饭, 旅行" value="${esc((r.watch_prefer || []).join(", "))}"></div>
          <h3 class="sub-h">有人找她的时候</h3>
          <p class="hint" style="margin:0">评论区里 @ 她的、回复她评论的、在她作品下评论的，还有私信：不设开关、不设上限，有人找她，她都会去看、看懂、回复。
            每次点“开始刷视频”、每天活跃时段开始的时候，她先把攒下的评论和私信全部回完，再去刷视频；之前收到还没回的也会回。
            回复时会把前后的聊天记录、那一串评论、TA 以前和她聊过的事连起来看，不会只看一句话就回。</p>
          <div class="toggle-row"><label for="r-watch">别人分享给她的视频，最多完整看（分钟）</label><input id="r-watch" type="number" min="0.5" step="0.5" class="input" style="max-width:120px" value="${r.share_watch_minutes ?? 3}"></div>
          <div class="toggle-row"><label for="r-sframes">看分享的视频时截几帧给模型看</label><input id="r-sframes" type="number" min="0" max="12" class="input" style="max-width:120px" value="${r.share_frames ?? 6}"></div>
          <p class="hint">更长的视频，超过的部分快进着看。截的帧越多越准，也越费 token。</p>
        </section>
        ${ownersSection(r)}
        ${groupSection(r)}
      </div>
      <div class="col grow-1">
        <section class="card"><h2>${HEART}敏感话题</h2>
          <label class="toggle-row"><span>聊到敏感话题时，直接告诉对方为什么不聊<span class="hint" style="display:block;margin:2px 0 0">开：对方的话里出现下面选中话题的关键词，她直接回一句“这个话题涉及××，我不方便聊”，不走模型。关：照常让她回复（发出去之前的安全检查还在）。对主人不做这一步。</span></span><input id="r-sg" type="checkbox" ${r.sensitive_guard !== false ? "checked" : ""}></label>
          <div class="chips">${topics}</div>
          <p class="hint" style="margin:0">点一下可以开关某个话题，鼠标停留能看到关键词。</p>
          <div class="field"><label for="r-kw">自定义屏蔽词（用逗号分隔；命中就不回复）</label><textarea id="r-kw" class="input" rows="2">${esc((r.keywords || []).join(", "))}</textarea></div>
          <fieldset style="margin:0;padding:0;border:0;display:flex;flex-direction:column;gap:8px"><legend class="label" style="font-size:13px;color:var(--sub);margin-bottom:8px">命中屏蔽词、或者她写的回复没通过安全检查时</legend>
            <label style="display:flex;gap:10px;align-items:center"><input type="radio" name="hit" value="pending" ${r.on_hit === "pending" ? "checked" : ""}>不回复，放进“待你处理”</label>
            <label style="display:flex;gap:10px;align-items:center"><input type="radio" name="hit" value="log" ${r.on_hit === "log" ? "checked" : ""}>不回复，只记在日志里</label>
          </fieldset>
        </section>
        ${autoReplySection(r)}
        ${emoteSection(r)}
        ${publishSection(r)}
        ${voiceSection(r)}
        <section class="card" style="background:var(--tint)">
          <div style="display:flex;gap:16px;align-items:flex-start">${avatar(84)}
          <div class="col" style="gap:10px"><h2>她答应你的（固定开启）</h2>
            <ul style="margin:0;padding-left:18px;line-height:2">
              <li>遇到验证码马上停下，弹窗叫你来帮忙</li><li>连续 3 次操作失败（页面改版、网络问题）自动暂停</li>
              <li>不发链接、不留联系方式、不引导到站外</li><li>被问到是不是真人，如实说自己是 AI</li>
              <li>发作品一定等你确认，并且勾选“内容由AI生成”</li></ul></div></div>
        </section>
      </div>
    </div>`;
}

function collectRules() {
  const r = S.rules;
  const num = (id) => Number($(id).value);
  return {
    limits: {
      ...Object.fromEntries(LIMITS.map(([k]) => [k, Number($("#l-" + k).value) || 0])),
      publishes: Number($("#r-pubday").value) || 0,
    },
    at_friends_enabled: false,
    publish_enabled: $("#r-pub").checked, publish_start: $("#r-pubs").value || "11:00", publish_end: $("#r-pube").value || "21:00",
    image_gen_provider: $("#r-igp").value, image_gen_model: $("#r-igm").value.trim(), image_gen_size: $("#r-igs").value.trim(),
    image_gen_price: Math.max(0, Number($("#r-igc").value) || 0), image_gen_auto: $("#r-iga").checked,
    active_start: $("#r-start").value || "09:00", active_end: $("#r-end").value || "23:00",
    dwell_min: num("#r-dmin"), dwell_max: Math.max(num("#r-dmax"), num("#r-dmin")),
    rest_every: num("#r-every"), rest_min: num("#r-rmin"), rest_max: Math.max(num("#r-rmax"), num("#r-rmin")),
    interest_threshold: num("#r-thr"), frames_per_video: num("#r-frames"),
    engage_comments: $("#r-cm").checked, collect_enabled: $("#r-col").checked, skip_ads: $("#r-ads").checked, listen_enabled: $("#r-listen").checked, listen_model: $("#r-lmodel").value,
    share_watch_minutes: Math.max(0.5, Number($("#r-watch").value) || 3), share_frames: Math.max(0, Math.min(12, num("#r-sframes"))),
    topics: r.topics,
    keywords: $("#r-kw").value.split(/[,，\n]/).map((s) => s.trim()).filter(Boolean),
    on_hit: (document.querySelector('input[name="hit"]:checked') || {}).value || "pending",
    sensitive_guard: $("#r-sg").checked,
    auto_replies: $$(".ar-row").map((row) => ({ keys: row.querySelector(".ar-keys").value.trim(), reply: row.querySelector(".ar-reply").value.trim() })),
    watch_exclude: $("#r-wex").value.split(/[,，、\n]/).map((x) => x.trim()).filter(Boolean),
    watch_prefer: $("#r-wpr").value.split(/[,，、\n]/).map((x) => x.trim()).filter(Boolean),
    owner_quiet_start: $("#r-qs").value || "23:30", owner_quiet_end: $("#r-qe").value || "08:00",
    owner_enabled: $("#r-own").checked, owner_share_per_day: Math.max(0, num("#r-ownshare") || 0), owner_at_per_day: Math.max(0, num("#r-ownat") || 0),
    owner_cmd_allow: $$(".cmd-allow").filter((x) => x.checked).map((x) => x.value),
    owner_cmd_dm_per_day: Math.max(0, num("#r-cmddm") || 0), owner_cmd_comment_per_day: Math.max(0, num("#r-cmdcm") || 0),
    owner_cmd_share_per_day: Math.max(0, num("#r-cmdsh") || 0), owner_cmd_secret: $("#r-cmdkey").value.trim(),
    group_enabled: $("#r-grp").checked, group_my_names: $("#r-grpnames").value.trim(),
    group_replies_per_day: Math.max(0, num("#r-grpday") || 0),
    douyin_emoji: $("#r-dyemoji").checked, sticker_dm: $("#r-stdm").checked, sticker_comment: $("#r-stcm").checked,
    sticker_per_day: Math.max(0, num("#r-stday") || 0),
    ...collectVoice(),
    owners: $$(".own-row").map((row) => ({
      name: row.dataset.name || "", call: row.querySelector(".own-call").value.trim(),
      relation: row.querySelector(".own-rel").value.trim(), enabled: row.querySelector(".own-on").checked,
      chat: row.querySelector(".own-chat").checked, share: row.querySelector(".own-share").checked, at: row.querySelector(".own-at").checked,
      cmd: row.querySelector(".own-cmd").checked,
      closeness: Number(row.dataset.close || 0),
    })),
  };
}

function listenHint(r) {
  const st = r.listen_status || {};
  if (st.broken) return "现在用不了：" + esc(st.broken);
  if (st.installed === false) return "还没装听声音的组件（faster-whisper），装好之前她只按画面和文案判断";
  if (!(st.models || []).length) return "第一次用时会下载语音模型，之后离线可用";
  const own = st.bundled || [];
  return "可以直接用的语音模型：" + (st.models || []).map((m) => esc(m) + (own.includes(m) ? "（软件自带）" : "（已下载）")).join("、")
    + "。换成别的模型时，第一次用会先下载";
}

/* 表情：抖音自带的小表情 + 她自己的表情包（用桌宠形象画的） */
function emoteSection(r) {
  return `<section class="card"><h2>${HEART}表情和表情包</h2>
    <label class="toggle-row"><span>说话时偶尔带抖音自带的小表情<span class="hint" style="display:block;margin:2px 0 0">比如 [比心]、[捂脸]，发出去会显示成表情。人设里“表情习惯”选了“不用表情”时不会带。</span></span><input id="r-dyemoji" type="checkbox" ${r.douyin_emoji !== false ? "checked" : ""}></label>
    <label class="toggle-row"><span>私信里发她自己的表情包<span class="hint" style="display:block;margin:2px 0 0">用桌宠现在的形象画的会动的小图，配字是她按聊天内容自己想的。回完文字后再发，大约四五条里配一次。</span></span><input id="r-stdm" type="checkbox" ${r.sticker_dm !== false ? "checked" : ""}></label>
    <label class="toggle-row"><span>评论时也可以配一张表情包<span class="hint" style="display:block;margin:2px 0 0">默认关。评论里的图是不会动的。</span></span><input id="r-stcm" type="checkbox" ${r.sticker_comment ? "checked" : ""}></label>
    <div class="toggle-row"><label for="r-stday">每天最多发几张表情包</label><input id="r-stday" type="number" min="0" max="100" class="input" style="max-width:120px" value="${r.sticker_per_day ?? 10}"></div>
    <div class="actions"><button type="button" class="btn btn-sm" data-act="sticker-sheet">看看她的表情包</button>
      <label class="sr-only" for="st-mood">情绪</label><select id="st-mood" class="input" style="max-width:120px">${(r.sticker_moods || []).map((m) => `<option>${esc(m)}</option>`).join("")}</select>
      <label class="sr-only" for="st-text">配字</label><input id="st-text" class="input" style="max-width:140px" maxlength="8" placeholder="配字，比如 冲鸭">
      <button type="button" class="btn btn-sm" data-act="sticker-one">画一张试试</button></div>
    <div id="sticker-box"></div></section>`;
}

/* 她的声音：BreezeBlue 语音合成（发作品时读文案）：填 Key、填音色 ID、试听 */
function voiceSection(r) {
  return `<section class="card"><h2>${HEART}她的声音</h2>
    <p class="hint">用 BreezeBlue（Breeze TTS 2）把作品的文案读出来，和文字卡片合成一个视频发布（在“作品”页点“用她的声音配音”，可以先试听）。到 breezeblue.ai 注册、在控制台里拿 API Key 和音色 ID（voc_ 开头）：可以用官方音色，也可以在那边用文字描述设计一个只属于她的音色。合成的声音是 AI 生成的，发布时照样声明“内容由 AI 生成”；不要克隆别人的声音。${r.voice_ready ? "" : `<b style="color:var(--warn-text)"> 现在还没设置好：要填 Key 和音色 ID。</b>`}</p>
    <div class="field"><label for="v-key">BreezeBlue API Key ${r.voice_has_key ? `<span class="pill ok">已保存</span>` : `<span class="pill warn">还没填</span>`}</label>
      <div class="actions"><input id="v-key" type="password" class="input" autocomplete="off" placeholder="${r.voice_has_key ? "已经保存了；要换就填新的" : "粘贴 Key，然后点保存 Key"}">
        <button type="button" class="btn btn-sm" data-act="voice-key">保存 Key</button>
        ${r.voice_has_key ? `<button type="button" class="btn btn-sm btn-danger" data-act="voice-key-clear">清掉</button>` : ""}</div>
      <span class="hint">Key 用 Windows 加密后存在这台电脑上，不会显示出来，也不会发到别处。</span></div>
    <div class="field"><label for="v-name">音色 ID</label>
      <div class="actions"><input id="v-name" class="input" value="${esc(r.voice_name || "")}" placeholder="voc_xxxxxxxxxxxx">
        <button type="button" class="btn btn-sm" data-act="voice-list" data-kind="personal">读我账号里的音色</button>
        <button type="button" class="btn btn-sm" data-act="voice-list" data-kind="default">看官方中文女声</button></div>
      <div id="voice-list-box"></div></div>
    <div class="field"><label for="v-ins">表演指令（可不填）：用一句话告诉她怎么读</label><input id="v-ins" class="input" maxlength="300" value="${esc(r.voice_instruction || "")}" placeholder="比如：用轻快、带一点撒娇的语气读，像在跟朋友分享"></div>
    <div class="grid">
      <div class="field"><label for="v-rate">语速（0.5～2，1 是正常）</label><input id="v-rate" type="number" step="0.05" min="0.5" max="2" class="input" value="${r.voice_rate ?? 1}"></div>
      <div class="field"><label for="v-vol">音量（1～200，100 是正常）</label><input id="v-vol" type="number" min="1" max="200" class="input" value="${r.voice_volume ?? 100}"></div>
      <div class="field"><label for="v-guide">多听指令的话（1～10，写了表演指令才有用）</label><input id="v-guide" type="number" step="0.5" min="1" max="10" class="input" value="${r.voice_guidance ?? 3}"></div>
      <div class="field"><label for="v-price">价格（元 / 万字，估算花费用）</label><input id="v-price" type="number" step="0.5" min="0" class="input" value="${r.voice_price ?? 5}"></div>
    </div>
    <details class="d-cards-edit"><summary>连不上或要指定模型时再看这里</summary>
      <div class="field"><label for="v-proxy">代理（可不填；连不上 BreezeBlue 时填，比如 http://127.0.0.1:7890）</label><input id="v-proxy" class="input" value="${esc(r.voice_proxy || "")}"></div>
      <div class="field"><label for="v-model">模型（留空自动选；中文用 breeze-tts-2）</label><input id="v-model" class="input" value="${esc(r.voice_model || "")}" placeholder="留空"></div>
      <div class="field"><label for="v-base">接口地址（留空 = https://api.breeze.blue）</label><input id="v-base" class="input" value="${esc(r.voice_base || "")}"></div></details>
    <div class="toggle-row"><label for="v-form">她自己写作品时用哪种形式<span class="hint" style="display:block;margin:2px 0 0">配音图片视频：文案写在一张带桌宠的图上，写完自动配好音。图文卡片：封面 + 文字卡片。每个作品里还可以再换。</span></label>
      <select id="v-form" class="input" style="max-width:200px"><option value="voice" ${(r.post_form || "voice") !== "cards" ? "selected" : ""}>配音图片视频（默认）</option><option value="cards" ${r.post_form === "cards" ? "selected" : ""}>图文卡片</option></select></div>
    <label class="toggle-row"><span>图文卡片形式的作品也自动配音<span class="hint" style="display:block;margin:2px 0 0">关着也可以在“作品”页手动点“用她的声音配音”。配好的视频要你确认后才会发布。</span></span><input id="v-auto" type="checkbox" ${r.voice_auto ? "checked" : ""}></label>
    <div class="actions"><label class="sr-only" for="v-say">试听的话</label><input id="v-say" class="input" placeholder="输入一句话试听（不填就读一句自我介绍）">
      <button type="button" class="btn btn-sm" data-act="voice-test">试听</button></div>
    <div id="voice-box"></div>
  </section>`;
}

function collectVoice() {
  const g = (id) => $(id);
  return {
    voice_name: g("#v-name").value.trim(), voice_instruction: g("#v-ins").value.trim(),
    voice_rate: Math.min(2, Math.max(0.5, Number(g("#v-rate").value) || 1)),
    voice_volume: Math.min(200, Math.max(1, Number(g("#v-vol").value) || 100)),
    voice_guidance: Math.min(10, Math.max(1, Number(g("#v-guide").value) || 3)),
    voice_price: Math.max(0, Number(g("#v-price").value) || 0),
    voice_proxy: g("#v-proxy").value.trim(), voice_model: g("#v-model").value.trim(), voice_base: g("#v-base").value.trim(),
    voice_auto: g("#v-auto").checked, post_form: g("#v-form").value,
  };
}

/* 关键字自动回复：对方的话里出现关键字，直接发你写好的话，不走模型 */
function autoReplySection(r) {
  const rows = (r.auto_replies || []).map((a, i) => `
    <div class="ar-row list-row">
      <div class="field"><label for="ar-k-${i}">关键字（多个用逗号分开）</label><input id="ar-k-${i}" class="input ar-keys" value="${esc(a.keys || "")}" placeholder="比如：价格，多少钱"></div>
      <div class="field"><label for="ar-r-${i}">自动回复的话</label><textarea id="ar-r-${i}" class="input ar-reply" rows="2" maxlength="300">${esc(a.reply || "")}</textarea></div>
      <button type="button" class="btn btn-sm btn-danger" data-act="ar-del" data-i="${i}">删掉这条</button>
    </div>`).join("");
  return `<section class="card"><h2>${HEART}关键字自动回复</h2>
    <p class="hint" style="margin:0">别人在私信、@ 她或回复她的评论里说到你设的关键字，她直接发你写好的话，不经过模型（不花钱，也最快）。可以设很多条，从上往下第一条命中的生效。</p>
    ${rows || `<p class="empty">还没有设置</p>`}
    <div class="actions"><button type="button" class="btn btn-sm" data-act="ar-add">+ 加一条</button></div></section>`;
}

/* 主人：她会主动找主人聊天、分享视频；和主人聊天不设上限，记忆不会忘 */
/* 主人：只能从互关好友里选（从抖音“关注”列表里核实过的；手动添加的好友不算） */
function ownerChoices(r) {
  const fr = (S.friends && S.friends.friends) || null;
  return fr ? fr.filter((f) => !f.manual && f.nickname) : (r.owner_choices || []).map((n) => ({ nickname: n }));
}
function ownersSection(r) {
  const close = (v) => (v >= 80 ? "非常亲密" : v >= 50 ? "很亲近" : v >= 20 ? "熟悉了" : "刚认识");
  const all = ownerChoices(r);
  const byName = Object.fromEntries(all.map((f) => [f.nickname, f]));
  const fetch = (S.friends && S.friends.fetch) || {};
  const taken = new Set((r.owners || []).map((o) => o.name));
  const free = all.filter((f) => !taken.has(f.nickname));
  const rows = (r.owners || []).map((o, i) => {
    const f = byName[o.name];
    return `
    <div class="own-row list-row" data-close="${Number(o.closeness || 0)}" data-name="${esc(o.name || "")}">
      <div class="own-head">
        ${f && f.avatar ? `<img class="own-avatar" src="${esc(f.avatar)}" alt="" referrerpolicy="no-referrer">` : `<span class="own-avatar letter">${esc((o.name || "?").slice(0, 1))}</span>`}
        <span class="own-who"><b>${esc(o.name || "")}</b>${f && f.douyin_id ? `<small>抖音号 ${esc(f.douyin_id)}</small>` : ""}</span>
        ${f ? `<span class="pill ok">互关好友</span>` : `<span class="pill warn">互关名单里没有 TA</span>`}
        <span class="pill neutral">亲密度 ${Math.round(Number(o.closeness || 0))} · ${close(Number(o.closeness || 0))}</span>
      </div>
      ${f ? "" : `<p class="hint" style="margin:0">互关好友名单里没找到这个名字：可能还没刷新名单、TA 改了昵称，或者已经不是互关了。点下面的“刷新好友列表”再看看；确认不是互关的话请移除。</p>`}
      <div class="grid">
        <div class="field"><label for="own-c-${i}">她怎么称呼 TA</label><input id="own-c-${i}" class="input own-call" maxlength="20" value="${esc(o.call || "")}" placeholder="比如：主人、哥哥、小廖"></div>
        <div class="field"><label for="own-r-${i}">她和 TA 是什么关系</label><textarea id="own-r-${i}" class="input own-rel" rows="2" maxlength="200" placeholder="比如：TA 是把我带到这个世界的人，我最信任 TA，什么都想第一个告诉 TA">${esc(o.relation || "")}</textarea></div>
      </div>
      <div class="actions">
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" class="own-on" ${o.enabled !== 0 && o.enabled !== false ? "checked" : ""}>启用</label>
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" class="own-chat" ${o.chat !== 0 && o.chat !== false ? "checked" : ""}>她可以主动找 TA 聊天</label>
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" class="own-share" ${o.share !== 0 && o.share !== false ? "checked" : ""}>主动分享视频</label>
        <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" class="own-at" ${o.at !== 0 && o.at !== false ? "checked" : ""}>评论里 @ TA 来看</label>
        <label style="display:flex;gap:6px;align-items:center" title="TA 可以在私信里让她去做事：私信别人、在评论区 @ 人、搜视频分享给谁、发作品……"><input type="checkbox" class="own-cmd" ${o.cmd ? "checked" : ""}>可以给她下命令</label>
        <button type="button" class="btn btn-sm btn-danger" data-act="own-del" data-i="${i}">移除</button>
      </div>
    </div>`;
  }).join("");
  const picker = all.length
    ? (free.length
      ? `<select id="own-pick" class="input" style="max-width:260px" aria-label="从互关好友里选一位">${free.map((f) => `<option value="${esc(f.nickname)}">${esc(f.nickname)}${f.douyin_id ? `（抖音号 ${esc(f.douyin_id)}）` : ""}</option>`).join("")}</select>
         <button type="button" class="btn btn-sm btn-primary" data-act="own-add">设为主人</button>`
      : `<span class="hint" style="margin:0">互关好友都已经是主人了</span>`)
    : `<span class="hint" style="margin:0">${S.frLoading ? "正在从你的抖音主页读关注列表…" : "还没有互关好友名单，先点“刷新好友列表”"}</span>`;
  return `<section class="card"><h2>${HEART}主人</h2>
    <label class="toggle-row"><span>开启主人功能<span class="hint" style="display:block;margin:2px 0 0">只有和她互相关注的好友才能设为主人。主人的私信和别人不一样：不在活跃时段也回，想聊多久聊多久；她还会按自己的心情主动找主人聊天——想撒娇、开心、无聊的时候找得勤，犯困、闹小脾气的时候找得少，不用设次数。和主人有关的记忆不会忘，聊得越多越亲近。请只添加你自己的账号，或者同意被她主动联系的朋友。</span></span><input id="r-own" type="checkbox" ${r.owner_enabled !== false ? "checked" : ""}></label>
    <div class="toggle-row"><label for="r-ownshare">每天最多主动分享视频（个）<span class="hint" style="display:block;margin:2px 0 0">用抖音的“分享给朋友”把整个视频发过去：主人私信里收到的是视频卡片，点开直接播放。这是上限：她不会什么都分享，只挑她了解到的、主人真想看的（“记忆 → 主人的口味”里能看到她了解到了什么）。</span></label><input id="r-ownshare" type="number" min="0" class="input" style="max-width:120px" value="${r.owner_share_per_day ?? 2}"></div>
    <div class="toggle-row"><label for="r-ownat">每天最多在评论里 @ 主人（次）<span class="hint" style="display:block;margin:2px 0 0">她给喜欢的视频写评论时，照她对主人口味的了解觉得 TA 也会喜欢，才 @ TA 来看；同一类视频一天最多 @ 一次。</span></label><input id="r-ownat" type="number" min="0" class="input" style="max-width:120px" value="${r.owner_at_per_day ?? 2}"></div>
    <div class="grid">
      <div class="field"><span class="label" id="r-qs-lab">勿扰开始（这段时间她不主动找主人）</span>${timeField("r-qs", r.owner_quiet_start || "23:30")}</div>
      <div class="field"><span class="label" id="r-qe-lab">勿扰结束</span>${timeField("r-qe", r.owner_quiet_end || "08:00")}</div>
    </div>
    <p class="hint" style="margin:0">勿扰时段里主人找她，她照样回；只是她不会主动发消息、分享视频打扰你。开始和结束设成一样就是不设勿扰。每天第一次找主人聊天时，她会顺口说说昨天刷到了什么（来自日报）。</p>
    ${cmdSection(r)}
    ${rows || `<p class="empty">还没有设置主人</p>`}
    <div class="actions">
      ${picker}
      <button type="button" class="btn btn-sm" data-act="fr-fetch" ${S.frLoading ? "disabled" : ""}>${S.frLoading ? "正在读取…" : "刷新好友列表"}</button>
    </div>
    <p class="hint" style="margin:0">${fetch.at ? `好友列表上次读取：${esc(fetch.at)}，互关 ${fetch.count || 0} 人${fetch.error ? `（${esc(fetch.error)}）` : ""}。` : "好友列表从她抖音主页的“关注”里读，只列出互相关注的人。"}主人要先给她发过一条私信（她才能在私信列表里找到 TA）。她连着找了主人几次都没回音，会先不打扰、隔上大半天再问候。被问到是不是真人时，对主人也会如实说自己是 AI。</p></section>`;
}

/* 群聊：只看、只记，被 @ 才回 */
function groupSection(r) {
  const gs = (S.groups && S.groups.groups) || [];
  const names = (S.groups && S.groups.my_names) || [];
  const rows = gs.length ? `<ul class="job-list">${gs.map((g) => `<li class="job"><div class="job-head">
      <span class="job-title">${esc(g.name)}</span><span class="pill neutral">记了 ${g.lines || 0} 句</span>
      <label style="display:flex;gap:6px;align-items:center;white-space:nowrap"><input type="checkbox" class="grp-mute" data-name="${esc(g.name)}" ${g.muted ? "checked" : ""}>只看不说话</label></div></li>`).join("")}</ul>`
    : `<p class="empty">还没看到她在的群（有人拉她进群、群里有新消息时，她看私信时会认出来）</p>`;
  return `<section class="card"><h2>${HEART}群聊</h2>
    <p class="hint" style="margin:0">她在群里<b>只看、只记，不主动说话</b>：群里每一句话谁说的、TA 是主人 / 互关好友 / 陌生人，她都记下来（私信、评论区、群聊的记忆是通的，不会失忆）；
      有人 @ 她，她才看懂上下文（TA 引用的表情包、视频卡片也会去看）再回 TA 一句，回的时候真的 @ 上 TA。主人在群里 @ 她也能下命令，做完要说文件在哪的，私信告诉主人，不在群里说。</p>
    <label class="toggle-row"><span>看群聊、被 @ 时回复</span><input id="r-grp" type="checkbox" ${r.group_enabled !== false ? "checked" : ""}></label>
    <div class="grid">
      <div class="field"><label for="r-grpnames">她在群里的昵称（选填，几个用逗号隔开）</label><input id="r-grpnames" class="input" maxlength="120" value="${esc(r.group_my_names || "")}" placeholder="和人设名、抖音昵称不一样时填"></div>
      <div class="field"><label for="r-grpday">每个群每天最多说几次话（主人除外）</label><input id="r-grpday" type="number" min="0" class="input" value="${r.group_replies_per_day ?? 40}"></div>
    </div>
    <p class="hint" style="margin:0">现在用来认“有人 @ 她”的名字：${esc(names.join("、") || "（还没有）")}。群里有人 @ 她、名字又对不上时，她会从那句话里认出自己在这个群的昵称，记下来。</p>
    ${rows}</section>`;
}

/* 主人的命令：勾了“可以给她下命令”的主人，在私信里让她去做事 */
const CMD_PERMS = [["dm", "私信别人"], ["comment", "发评论（可以 @ 互关好友）"], ["share", "把视频分享给别人"],
  ["search", "搜视频、看视频"], ["like", "点赞、收藏"], ["publish", "写作品、发布作品（先把草稿发给主人看，主人回“发”才发）"],
  ["tools", "用软件的其他功能：下载无水印视频、导出文案（可以改写）、在剪映里剪视频 / 做文案配音草稿（做完私信告诉主人文件在哪）"]];
function cmdSection(r) {
  const allow = Array.isArray(r.owner_cmd_allow) ? r.owner_cmd_allow : CMD_PERMS.map(([k]) => k);
  return `<div class="cmd-box" style="border-top:1px dashed var(--line,#f3c6d6);margin-top:10px;padding-top:10px">
    <h3 style="margin:0 0 4px;font-size:15px">主人的命令</h3>
    <p class="hint" style="margin:0 0 8px">在下面的主人那一栏勾上“可以给她下命令”，TA 就能在私信里让她去做事，比如“去私信小明说周末一起吃饭”“搜个猫咪视频发给小红”“在这个视频下面 @ 小明”“发个关于秋天的作品”。她会自己想好怎么做、一步步做完，再回来告诉 TA 做成了什么、哪里没做成。
      为了不被冒充：她会核对聊天对方的主页 id 和互关好友名单里的主人是不是同一个人（昵称可以重名，主页 id 不会）。只联系私信里聊过的人、互关好友和主人，一次最多 5 个人；发给别人的话都会先过安全检查，不冒充主人、不骚扰、不打广告。</p>
    <div class="fr-grid" style="display:flex;flex-wrap:wrap;gap:6px 16px;margin-bottom:8px">${CMD_PERMS.map(([k, l]) => `
      <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" class="cmd-allow" value="${k}" ${allow.includes(k) ? "checked" : ""}>${l}</label>`).join("")}</div>
    <div class="grid">
      <div class="field"><label for="r-cmddm">每天最多替主人私信别人（次）</label><input id="r-cmddm" type="number" min="0" class="input" value="${r.owner_cmd_dm_per_day ?? 20}"></div>
      <div class="field"><label for="r-cmdcm">每天最多替主人发评论（条）</label><input id="r-cmdcm" type="number" min="0" class="input" value="${r.owner_cmd_comment_per_day ?? 10}"></div>
      <div class="field"><label for="r-cmdsh">每天最多替主人分享视频（次）</label><input id="r-cmdsh" type="number" min="0" class="input" value="${r.owner_cmd_share_per_day ?? 20}"></div>
      <div class="field"><label for="r-cmdkey">命令口令（选填）</label><input id="r-cmdkey" class="input" maxlength="40" autocomplete="off" value="${esc(r.owner_cmd_secret || "")}" placeholder="读不到主页 id 时，消息里带上它才算数"></div>
    </div>
    <p class="hint" style="margin:0">发作品一定先把草稿（图和文字）发给主人看，主人回了“发”才发布，发布时照样勾“内容由AI生成”；说“改一下……”她就改了再给你看，说“不发了”就不发。让她去问别人事情时，对方回了她会转告主人。她做的每件事都记在“历史记录 → 回复”里。</p>
  </div>`;
}

/* @ 互关好友：下拉框只显示互关的好友，选中的人她才会 @ */

/* 发作品：每天按心情想一想要不要发，写好草稿等你确认；配图可以是文字卡片、AI 生图、你上传的素材 */
function publishSection(r) {
  const provs = (r.image_options || []).map((p) => `<option value="${esc(p.id)}" ${r.image_gen_provider === p.id ? "selected" : ""}>${esc(p.name)}${p.has_key ? "" : "（未填 Key）"}</option>`).join("");
  return `
        <section class="card"><h2>${HEART}发作品</h2>
          <p class="hint">每天在下面的时间段里，她会按心情决定想不想发作品；想发就写好文案和文字卡片，在软件里提示“您的小可爱想发作品”。你确认后才会发布，发布时一定勾选“内容由AI生成”。</p>
          <label class="toggle-row"><span>允许她自己想发作品</span><input id="r-pub" type="checkbox" ${r.publish_enabled !== false ? "checked" : ""}></label>
          <div class="toggle-row"><label for="r-pubday">每天最多发几个作品</label><input id="r-pubday" type="number" min="0" max="10" class="input" style="max-width:120px" value="${r.limits.publishes ?? 1}"></div>
          <div class="grid">
            <div class="field"><span class="label" id="r-pubs-lab">每天想一想的时间段：从</span>${timeField("r-pubs", r.publish_start || "11:00")}</div>
            <div class="field"><span class="label" id="r-pube-lab">到</span>${timeField("r-pube", r.publish_end || "21:00")}</div>
          </div>
          <h3 class="sub-h">AI 生图（可选，用你自己的服务商）</h3>
          <div class="toggle-row"><label for="r-igp">用哪家服务商</label><select id="r-igp" class="input" style="max-width:260px"><option value="">不用 AI 生图</option>${provs}</select></div>
          <div class="toggle-row"><label for="r-igm">生图模型名称</label><input id="r-igm" class="input" style="max-width:220px" placeholder="例如 doubao-seedream-4-0" value="${esc(r.image_gen_model || "")}"></div>
          <div class="toggle-row"><label for="r-igs">图片尺寸</label><input id="r-igs" class="input" style="max-width:160px" value="${esc(r.image_gen_size || "1024x1024")}"></div>
          <div class="toggle-row"><label for="r-igc">单价（元 / 张）</label><input id="r-igc" type="number" min="0" step="0.01" class="input" style="max-width:120px" value="${r.image_gen_price ?? 0}"></div>
          <label class="toggle-row"><span>她写草稿时自动生成一张配图</span><input id="r-iga" type="checkbox" ${r.image_gen_auto !== false ? "checked" : ""}></label>
          <p class="hint">需要服务商提供 OpenAI 兼容的生图接口（/images/generations），模型名按服务商官网填。不配置也没关系：草稿会带她写的文字卡片，你也可以从电脑上传图片或视频。</p>
        </section>`;
}

/* ---------- 作品 ---------- */
const DRAFT_STATUS = {
  wish: ["warn", "她想发 · 等你确认"], publishing: ["brand", "发布中…"], published: ["ok", "已发布"],
  failed: ["bad", "没发出去"], discarded: ["neutral", "不发了"],
};

async function loadDrafts() {
  S.drafts = await call("list_drafts");
  const list = S.drafts.drafts;
  if (S.selDraft && !list.find((d) => d.id === S.selDraft)) S.selDraft = null;
  if (!S.selDraft && list.length) S.selDraft = (list.find((d) => d.status === "wish") || list[0]).id;
  S.draft = S.selDraft ? await call("get_draft", S.selDraft) : null;
}

function renderDrafts() {
  const D = S.drafts || { drafts: [] };
  const list = D.drafts.length ? D.drafts.map((d) => {
    const [cls, label] = DRAFT_STATUS[d.status] || ["neutral", d.status];
    return `<button type="button" class="msg-item draft-item" data-act="draft-sel" data-id="${d.id}" ${S.selDraft === d.id ? 'aria-current="true"' : ""}>
      <span class="d-cover">${d.cover ? `<img src="${d.cover}" alt="">` : "🖼"}</span>
      <span style="display:flex;flex-direction:column;gap:4px;min-width:0;flex:1">
        <span class="who"><b>${esc(d.title || "（还没有标题）")}</b><span>${esc((d.created_at || "").slice(5, 16))}</span></span>
        <span class="txt">${esc(d.reason || "")}</span>
        <span class="pill ${cls}" style="align-self:flex-start">${label}${d.source === "manual" ? " · 你让她写的" : ""}</span>
      </span></button>`;
  }).join("") : `<p class="empty">还没有作品草稿。她心情好的时候会自己想发，也可以点右上角让她现在写一个</p>`;
  const d = S.draft;
  let editor = `<p class="empty">选一个草稿看看</p>`;
  if (d) {
    const [cls, label] = DRAFT_STATUS[d.status] || ["neutral", d.status];
    const locked = d.status === "publishing" || d.status === "published" || d.status === "discarded";
    const media = (d.media_view || []).map((m, i) => `
      <div class="d-media">
        ${!m.exists ? `<div class="d-video">⚠<span>文件不见了</span></div>`
          : m.kind === "video" ? `<button type="button" class="d-open d-video" data-act="d-view" data-name="${esc(m.name)}" aria-label="播放视频 ${esc(m.file)}"><span class="d-play" aria-hidden="true">▶</span><span>${esc(m.file)}</span><span>点一下播放</span></button>`
          : m.thumb ? `<button type="button" class="d-open" data-act="d-view" data-name="${esc(m.name)}" aria-label="放大看图片 ${i + 1}"><img src="${m.thumb}" alt="图片 ${i + 1}"><span class="d-zoom" aria-hidden="true">🔍 点开放大</span></button>`
          : `<div class="d-video">⚠<span>图片打不开</span></div>`}
        <span class="d-src">${{ card: "文字卡片", ai: "AI 生成", upload: "你上传的", voice: "配音视频", voicecard: "配音图片" }[m.source] || ""}</span>
        ${locked ? "" : `<div class="d-ops">
          <button type="button" class="btn btn-sm" data-act="d-move" data-name="${esc(m.name)}" data-dir="-1" ${i === 0 ? "disabled" : ""} aria-label="往前挪">‹</button>
          <button type="button" class="btn btn-sm" data-act="d-move" data-name="${esc(m.name)}" data-dir="1" ${i === d.media_view.length - 1 ? "disabled" : ""} aria-label="往后挪">›</button>
          <button type="button" class="btn btn-sm btn-danger" data-act="d-del" data-name="${esc(m.name)}" aria-label="删除">✕</button></div>`}
      </div>`).join("") || `<p class="empty">还没有图片或视频</p>`;
    // 一张卡片一段；只有一句话的卡片就写一行；有好几句但没有小标题的，第一行写“-”
    const cardsText = (d.cards || []).map((c) => {
      const lines = c.lines || [];
      if (!c.title && lines.length === 1) return lines[0];
      return [c.title || "-", ...lines].join("\n");
    }).join("\n\n");
    const form = d.form || "cards";
    editor = `
      <div class="actions" style="justify-content:space-between"><h2>${HEART}${d.status === "wish" && d.source === "auto" ? "她想发的作品" : "作品草稿"}</h2><span class="pill ${cls}">${label}</span></div>
      ${d.reason ? `<div class="me">${avatar(36)}<div class="bubble">${esc(d.reason)}</div></div>` : ""}
      ${d.error ? `<div class="alert"><span>${esc(d.error)}</span></div>` : ""}
      <div class="field"><label for="d-title">标题（20 字以内最好）</label><input id="d-title" class="input" maxlength="30" value="${esc(d.title)}" ${locked ? "disabled" : ""}></div>
      <div class="field"><label for="d-text">正文</label><textarea id="d-text" class="input" rows="5" ${locked ? "disabled" : ""}>${esc(d.text)}</textarea></div>
      <div class="field"><label for="d-tags">话题（空格分隔，最多 5 个，不用写 #）</label><input id="d-tags" class="input" value="${esc((d.tags || []).join(" "))}" ${locked ? "disabled" : ""}></div>
      <div class="field"><span class="label">图片 / 视频（按顺序发布；视频作品只能放 1 个视频）。点图片可以放大看，点视频可以播放</span><div class="d-grid">${media}</div></div>
      ${(d.media_view || []).some((m) => m.exists) ? `<div class="actions">
        <button type="button" class="btn btn-sm" data-act="d-view-all">▶ 从头预览全部</button>
        ${(d.media_view || []).some((m) => m.audio_url) ? `<button type="button" class="btn btn-sm" data-act="d-voice-play">🔊 听她的配音</button>` : ""}
      </div>` : ""}
      ${locked ? `<p class="hint" style="margin:0">作品形式：${FORM_NAME[form]}</p>` : `
      <div class="field"><span class="label">作品形式（换形式时，上一种形式自动生成的图和配音会去掉，你上传的不动）</span>
        <div class="seg" role="radiogroup" aria-label="作品形式">
          ${["voice", "cards", "upload"].map((f) => `<button type="button" class="chip" role="radio" aria-checked="${form === f}" aria-pressed="${form === f}" data-act="d-form" data-form="${f}">${FORM_NAME[f]}</button>`).join("")}
        </div>
        <p class="hint" style="margin:6px 0 0">${FORM_HINT[form]}</p></div>
      ${form === "voice" ? `<div class="actions">
        <button type="button" class="btn btn-sm btn-primary" data-act="d-voice" ${d.can_voice ? "" : "disabled"} title="${d.can_voice ? "" : "先到“规则与预算 → 她的声音”里填好 Key 和音色 ID"}">${d.has_voice ? "重新生成图片并配音" : "生成图片并配音"}</button>
        ${d.can_voice ? "" : `<span class="hint" style="margin:0">还没设置她的声音，现在只有图片：到“规则与预算 → 她的声音”里填好 Key 和音色 ID 就能配音。</span>`}
      </div>
      <p class="hint" style="margin:0">${d.has_voice ? "已经配好音了：发布时发的是“配音视频”（一张图 + 她读文案的声音，画面不翻页）。" : "发布前点上面的按钮配音；不配音的话发出去的是这一张图。"}改了标题或正文，图会马上按新文案重画，配音需要重新生成；每次重新生成，桌宠会换一个动作。</p>
      ${bgSection(d)}` : form === "cards" ? `<div class="actions">
        <button type="button" class="btn btn-sm" data-act="d-cards">重新生成文字卡片</button>
        <button type="button" class="btn btn-sm" data-act="d-voice" ${d.can_voice ? "" : "disabled"} title="${d.can_voice ? "" : "先到“规则与预算 → 她的声音”里填好 Key 和音色 ID"}">${d.has_voice ? "重新配音" : "用她的声音配音"}</button>
        <button type="button" class="btn btn-sm" data-act="d-files">从电脑添加图片 / 视频</button>
        ${d.can_ai_image ? `<input id="d-prompt" class="input" style="max-width:240px" placeholder="AI 配图的画面描述" value="${esc(d.image_prompt || "")}"><button type="button" class="btn btn-sm" data-act="d-ai">AI 生成一张配图</button>` : `<span class="hint" style="margin:0">想用 AI 生图？去“规则与预算 → 发作品”配置</span>`}
      </div>
      <p class="hint" style="margin:0">“重新生成文字卡片”会按正文输入框里现在的全部内容重新分卡片（正文里每一句都会在卡片上）。${d.has_voice ? "这个草稿已经配好音了：发布时只发“配音视频”（文字卡片已经在视频里）；不想发视频就把配音视频删掉。改了标题或正文后配音会自动去掉，需要重新配。" : ""}</p>
      ${bgSection(d)}
      <details class="d-cards-edit"><summary>想自己安排每张卡片写什么（可选）</summary>
        <p class="hint">每张卡片一段，段与段之间空一行，最多 9 张，想写几张写几张。一段只有一行，就是一句话的卡片；一段有好几行时，第一行是小标题、后面每行一句（最多 8 句），不想要小标题就在第一行写一个“-”。字多了会自动缩小。改完点“重新生成文字卡片”。</p>
        <textarea id="d-cardtext" class="input" rows="6">${esc(cardsText)}</textarea>
        <div class="actions" style="margin-top:8px"><button type="button" class="btn btn-sm" data-act="d-cards-custom">按上面写的重画卡片</button></div></details>` : `<div class="actions">
        <button type="button" class="btn btn-sm btn-primary" data-act="d-files">从电脑添加图片 / 视频</button>
        ${d.can_ai_image ? `<input id="d-prompt" class="input" style="max-width:240px" placeholder="AI 配图的画面描述" value="${esc(d.image_prompt || "")}"><button type="button" class="btn btn-sm" data-act="d-ai">AI 生成一张配图</button>` : `<span class="hint" style="margin:0">想用 AI 生图？去“规则与预算 → 发作品”配置</span>`}
      </div>`}`}
      <div class="decl"><input type="checkbox" checked disabled id="d-ai-decl"><label for="d-ai-decl">发布时自动勾选“内容由AI生成”声明（固定开启）</label></div>
      <div class="actions">
        ${locked ? (d.status === "publishing" ? `<span class="pill brand">${d.publish_step ? `正在发布：${esc(d.publish_step)}…` : "排好队了：她做完手上这一小步就去发（一般 1 分钟内）"}</span>`
          : d.status === "discarded" ? `<span class="hint" style="margin:0">这个作品已经不发了，留着只是个记录。</span><button type="button" class="btn btn-danger" data-act="d-remove">删除这条记录</button>` : "") : `
        <button type="button" class="btn btn-primary" data-act="d-publish">确认发布</button>
        <button type="button" class="btn" data-act="d-save">保存草稿</button>
        <button type="button" class="btn btn-danger" data-act="d-discard">不发了</button>`}
      </div>`;
  }
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>作品</h1><p>她想发的作品都在这里：你可以改文案、换图、加图片或视频，确认后才会发布。今天已发布 ${D.today || 0} / ${D.limit || 0} 个</p></div>
      <div class="actions"><button type="button" class="btn" data-act="d-new">我自己写一个</button><button type="button" class="btn btn-primary" data-act="d-now">让她现在写一个</button></div></header>
    <div class="row">
      <section class="card msg-list grow-2" aria-label="作品列表">${list}</section>
      <section class="card grow-3 d-editor">${editor}</section>
    </div>`;
}

/* 预览：图片放大看、视频和配音直接播放。items: [{ type: "image"|"video"|"audio", url, label, name }]
   ← → 换上一个 / 下一个，Esc 或点空白处关闭。文件由软件在本机开的小服务提供（只有这台电脑能访问）。 */
function previewItems(d) {
  const SRC = { card: "文字卡片", ai: "AI 生成的配图", upload: "你上传的", voice: "配音视频", voicecard: "配音图片" };
  const out = [];
  (d.media_view || []).forEach((m, i) => {
    if (!m.exists) return;
    out.push({ type: m.kind === "video" ? "video" : "image", url: m.url, thumb: m.thumb, name: m.name, i,
               label: `${SRC[m.source] || (m.kind === "video" ? "视频" : "图片")} · 第 ${i + 1} 个` });
    if (m.audio_url) out.push({ type: "audio", url: m.audio_url, name: m.audio, i, label: "她的配音（只听声音）" });
  });
  return out;
}
function lightbox(items, at = 0) {
  if (!items.length) return;
  let idx = Math.max(0, Math.min(at, items.length - 1));
  const wrap = document.createElement("div");
  wrap.className = "lightbox";
  wrap.setAttribute("role", "dialog");
  wrap.setAttribute("aria-modal", "true");
  wrap.setAttribute("aria-label", "预览");
  const stop = () => wrap.querySelectorAll("video, audio").forEach((x) => { try { x.pause(); } catch (e) { /* 已经停了 */ } });
  const close = () => { stop(); document.removeEventListener("keydown", onKey); wrap.remove(); };
  const draw = () => {
    stop();
    const it = items[idx];
    const sys = `<button type="button" class="btn btn-sm" data-lb="sys">用电脑上的播放器打开</button>`;
    let body;
    if (!it.url && it.type !== "image") body = `<div class="lb-msg">软件里暂时播放不了这个文件。${sys}</div>`;
    else if (it.type === "video") body = `<video controls autoplay playsinline src="${esc(it.url)}"></video>`;
    else if (it.type === "audio") body = `<div class="lb-audio"><div class="lb-note" aria-hidden="true">🔊</div><audio controls autoplay src="${esc(it.url)}"></audio></div>`;
    else body = `<img src="${esc(it.url || it.thumb)}" alt="${esc(it.label)}">`;
    wrap.innerHTML = `
      <div class="lb-top"><span>${esc(it.label)}${items.length > 1 ? `（${idx + 1} / ${items.length}）` : ""}</span>
        <span class="actions">${it.type === "image" ? "" : sys}<button type="button" class="btn btn-sm" data-lb="close" aria-label="关闭预览">关闭 ✕</button></span></div>
      <div class="lb-stage">
        ${items.length > 1 ? `<button type="button" class="lb-nav" data-lb="prev" aria-label="上一个" ${idx === 0 ? "disabled" : ""}>‹</button>` : ""}
        <div class="lb-body">${body}</div>
        ${items.length > 1 ? `<button type="button" class="lb-nav" data-lb="next" aria-label="下一个" ${idx === items.length - 1 ? "disabled" : ""}>›</button>` : ""}
      </div>`;
    const media = wrap.querySelector("video, audio");
    if (media) media.addEventListener("error", () => {
      wrap.querySelector(".lb-body").innerHTML = `<div class="lb-msg">这个文件的格式软件里播放不了。${sys}</div>`;
    });
    const img = wrap.querySelector(".lb-body img");
    if (img && it.url && it.thumb) img.addEventListener("error", () => { img.src = it.thumb; }, { once: true });
    (wrap.querySelector('[data-lb="close"]') || wrap).focus();
  };
  const go = (step) => { const n = idx + step; if (n >= 0 && n < items.length) { idx = n; draw(); } };
  const onKey = (e) => {
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft") go(-1);
    else if (e.key === "ArrowRight") go(1);
  };
  wrap.addEventListener("click", (e) => {
    const b = e.target.closest("[data-lb]");
    if (b) {
      const what = b.dataset.lb;
      if (what === "close") close();
      else if (what === "prev") go(-1);
      else if (what === "next") go(1);
      else if (what === "sys") call("open_draft_media", S.selDraft, items[idx].name).catch(() => {});
    } else if (e.target === wrap || e.target.classList.contains("lb-stage") || e.target.classList.contains("lb-body")) close();
  });
  document.addEventListener("keydown", onKey);
  document.body.appendChild(wrap);
  draw();
}

/* 文字卡片的背景：内置粉色样式 / 背景图库里的图 / 上传新的；文字写在白卡片上还是直接写在图上 */
function bgSection(d) {
  const cur = d.card_bg || d.bg_default || "none";   // 这个草稿实际用的背景
  const panel = d.card_bg ? d.card_panel !== 0 : d.panel_default;
  const isDefault = (cur === "none" ? "" : cur) === (d.bg_default || "");
  const tiles = [`<button type="button" class="bg-tile builtin${cur === "none" ? " on" : ""}" data-act="d-bg" data-name="none" aria-pressed="${cur === "none"}"><span>内置粉色</span></button>`]
    .concat((d.backgrounds || []).map((b) => `
      <div class="bg-wrap"><button type="button" class="bg-tile${cur === b.name ? " on" : ""}" data-act="d-bg" data-name="${esc(b.name)}" aria-pressed="${cur === b.name}" aria-label="用这张背景：${esc(b.label || "")}" title="${esc(b.label || "")}"><img src="${b.thumb}" alt=""></button>
        <button type="button" class="bg-x" data-act="d-bg-del" data-name="${esc(b.name)}" aria-label="从背景图库删掉">✕</button></div>`)).join("");
  return `
      <div class="field bg-field"><span class="label">图片的背景（选好马上重画）</span>
        <div class="bg-tiles">${tiles}
          <button type="button" class="bg-tile add" data-act="d-bg-up"><span>＋ 上传背景图</span></button></div>
        ${cur !== "none" ? `<label class="toggle-row" style="min-height:40px"><span>文字写在半透明白卡片上（关掉就直接写在背景图上，自动加描边）</span><input type="checkbox" id="d-panel" ${panel ? "checked" : ""}></label>` : ""}
        <div class="actions" style="margin-top:4px">
          ${isDefault ? `<span class="hint" style="margin:0">这是她以后写作品默认用的背景</span>`
                      : `<button type="button" class="btn btn-sm btn-link" data-act="d-bg-default" data-name="${esc(cur)}">以后她写的作品都用这个背景</button>`}
          <span class="hint" style="margin:0">建议竖版 3:4（1080×1440），图会自动铺满、居中裁剪</span>
        </div>
      </div>`;
}

/* 作品的三种形式 */
const FORM_NAME = { voice: "配音图片视频", cards: "图文卡片", upload: "我上传的图片 / 视频" };
const FORM_HINT = {
  voice: "标题和正文全部写在一张图上，图上站着桌宠（每次随机一个动作和表情），她用自己的声音把正文读出来（不读标题），做成一个画面不动的视频。",
  cards: "一张封面 + 几张文字卡片，当图文发；也可以点“用她的声音配音”做成一张张翻的视频。",
  upload: "只发你从电脑上添加的图片或视频（视频作品只能放 1 个视频），标题、正文、话题照常填。",
};

function collectDraft() {
  const out = { title: $("#d-title").value.trim(), text: $("#d-text").value, tags: $("#d-tags").value };
  if ($("#d-cardtext")) out.cards = $("#d-cardtext").value;
  return out;
}

/* 有新的“她想发作品”：弹窗提示（每个只提示一次） */
let shownWish = new Set(JSON.parse(localStorageGet("shownWish") || "[]"));
function localStorageGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function localStorageSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 忽略 */ } }

async function handleWishes(wishes) {
  const w = (wishes || []).find((x) => !x.seen && !shownWish.has(x.id));
  if (!w || S.page === "drafts") return;
  shownWish.add(w.id);
  localStorageSet("shownWish", JSON.stringify([...shownWish].slice(-50)));
  const go = await dialog({ title: "您的小可爱想发作品 💌", body: `《${w.title || "未命名"}》\n${w.reason || ""}`, ok: "去看看", cancel: "稍后再说" });
  if (go) { S.selDraft = w.id; await showPage("drafts"); }
}

/* ---------- 桌宠 ---------- */

/* 她的成长：等级、经验条、阶段、累计做过的事（桌宠页） */
function growthSection(g) {
  if (!g || !g.level) return "";
  const pct = Math.round((g.level_xp / 100) * 100);
  const T = g.totals || {};
  const tot = [["videos", "看过视频"], ["likes", "点赞"], ["comments", "评论"], ["collects", "收藏"], ["replies_dm", "回私信"], ["publishes", "发作品"]]
    .map(([k, l]) => `<span class="pill neutral">${l} ${T[k] || 0}</span>`).join("");
  const stages = (g.stages || []).map((st, i) => `<li class="${i < g.stage ? "done" : i === g.stage ? "now" : ""}"><b>${esc(st.name)}</b><small>${st.need} 经验</small></li>`).join("");
  return `<section class="card growth"><h2>${HEART}她的成长</h2>
    <div class="growth-head"><span class="growth-lv">Lv.${g.level}</span><div style="flex:1;min-width:0">
      <b>${esc(g.stage_name)}</b><span class="hint" style="margin:0 0 0 8px">${esc(g.stage_desc || "")}</span>
      <div class="xp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${g.level_xp}" aria-label="这一级的经验"><span style="width:${pct}%"></span></div>
      <small class="hint" style="margin:0">一共 ${g.xp} 经验 · 这一级 ${g.level_xp}/100${g.stage_next ? ` · 离下一个阶段还差 ${g.stage_next - g.xp}` : " · 已经是最高阶段啦"}</small></div></div>
    <ol class="stage-list">${stages}</ol>
    <div class="chips" style="gap:6px">${tot}<span class="pill neutral">活跃 ${g.active_days} 天</span><span class="pill neutral">确认学到 ${g.knowledge} 条</span><span class="pill neutral">找主人 ${g.owner_touches} 次</span></div>
    <p class="hint" style="margin:0">经验只从她真的做过的事里算：看视频、互动、回消息、学到并确认的东西、和主人聊天……同一天最多算 300 经验。升级的时候桌宠会开心地转圈圈。</p>
    <div class="actions"><button type="button" class="btn btn-sm btn-primary" data-act="growth-card">生成成长卡</button></div>
  </section>`;
}

function renderPet() {
  const P = S.pet || {};
  const s = P.settings || {};
  const st = P.status || {};
  const sizes = [[0.7, "小"], [1, "中"], [1.3, "大"], [1.6, "特大"]].map(([v, l]) => `<option value="${v}" ${Math.abs((s.size || 1) - v) < 0.01 ? "selected" : ""}>${l}</option>`).join("");
  const acts = (P.actions || []).filter((a) => a.role === "random" || a.role === "click");
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>桌宠</h1><p>她在桌面上陪着你：站在你正在用的窗口顶上走来走去，闲着时自己吹气球、逗猫、玩电脑、打瞌睡……</p></div></header>
    <div class="row">
      <div class="col grow-2">
        <section class="card"><h2>${HEART}显示和互动</h2>
          ${st.error ? `<div class="alert"><span>${esc(st.error)}</span></div>` : ""}
          <label class="toggle-row"><span>显示桌宠</span><input id="p-on" type="checkbox" ${s.enabled !== false ? "checked" : ""}></label>
          <div class="toggle-row"><label for="p-size">大小</label><select id="p-size" class="input" style="max-width:140px">${sizes}</select></div>
          <label class="toggle-row"><span>和主人聊天（时不时冒一句话）</span><input id="p-chat" type="checkbox" ${s.chatter !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>同步她在抖音上做的事（冒一句话；刷视频时更爱玩电脑，回私信时更爱听语音）</span><input id="p-sync" type="checkbox" ${s.sync !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>跟着我在用的窗口走（窗口是普通大小时她跳到窗口顶上；最大化、全屏时回到她的“家”）</span><input id="p-follow" type="checkbox" ${s.follow !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>自己走来走去（待机时在脚下左右走动）</span><input id="p-walk" type="checkbox" ${s.walk !== false ? "checked" : ""}></label>
          <h3 class="sub-h">对话框颜色</h3>
          <div class="bubble-colors">
            <label>底色<input id="p-bb" type="color" value="${esc(s.bubble_bg || "#FFE8F2")}"></label>
            <label>边框<input id="p-bd" type="color" value="${esc(s.bubble_border || "#FF8CB9")}"></label>
            <label>文字<input id="p-bt" type="color" value="${esc(s.bubble_text || "#B3245F")}"></label>
            <button type="button" class="btn btn-sm" data-act="pet-colors-reset">恢复默认颜色</button>
          </div>
          <div class="bubble-preview" id="bubble-preview">主人好～我来陪你啦！</div>
          <p class="hint" id="bubble-warn"></p>
          <div class="actions"><button type="button" class="btn btn-primary" data-act="pet-save">保存</button></div>
          <p class="hint">单击她会摸摸头，顺便告诉你 ${IN_DSH ? "DeepSeek Harness" : "DeepSeek（填了 DeepSeek 的 Key 才有）"} 的余额还剩多少；按住拖动她会挣扎，轻轻放下她就待在那儿（那就是她的“家”），甩出去会掉到任务栏上；双击打开控制面板；右键有更多菜单（做个动作、走一走、回家、开始 / 暂停刷抖音、大小）。</p>
          <div class="actions">
            ${acts.map((a) => `<button type="button" class="btn btn-sm" data-act="pet-do" data-id="${esc(a.id)}">${esc(a.role === "click" ? "摸摸头" : a.label)}</button>`).join("")}
          </div>
        </section>
        ${growthSection(S.growth)}
        <section class="card"><h2>${HEART}她的动作</h2>
          <p class="hint">形象是固定的（“桌宠动作”里的小女孩），不能换。</p>
          <div class="actions"><button type="button" class="btn btn-sm" data-act="pet-preview">预览全部动作</button></div>
          <div id="pet-preview-box"></div>
        </section>
      </div>
    </div>`;
  ["#p-bb", "#p-bd", "#p-bt"].forEach((id) => $(id).addEventListener("input", updateBubblePreview));
  updateBubblePreview();
}

/* 对话框颜色预览 + 看不清时提醒（按 WCAG 对比度算） */
function lum(hex) {
  const v = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
}
function updateBubblePreview() {
  const bg = $("#p-bb").value, bd = $("#p-bd").value, tx = $("#p-bt").value;
  const box = $("#bubble-preview");
  box.style.background = bg; box.style.borderColor = bd; box.style.color = tx;
  const [a, b] = [lum(bg), lum(tx)].sort((x, y) => y - x);
  const ratio = (a + 0.05) / (b + 0.05);
  $("#bubble-warn").textContent = ratio < 3 ? `文字和底色太接近了（对比度 ${ratio.toFixed(1)}），在桌面上可能看不清，换个深一点或浅一点的颜色吧` : "";
}

function collectPet() {
  return {
    enabled: $("#p-on").checked, size: Number($("#p-size").value), chatter: $("#p-chat").checked, sync: $("#p-sync").checked,
    follow: $("#p-follow").checked, walk: $("#p-walk").checked,
    bubble_bg: $("#p-bb").value, bubble_border: $("#p-bd").value, bubble_text: $("#p-bt").value,
  };
}

/* ---------- 设置 ---------- */
function renderSettings() {
  const theme = S.st.ui.theme;
  const card = (k, name, desc, colors) => `
    <button type="button" class="card" data-act="theme" data-v="${k}" style="cursor:pointer;text-align:left;flex:1 1 260px;${theme === k ? "outline:3px solid var(--brand);outline-offset:2px" : ""}">
      <div style="display:flex;gap:6px">${colors.map((c) => `<span style="width:36px;height:36px;border-radius:50%;background:${c};border:1px solid rgba(0,0,0,.1)"></span>`).join("")}</div>
      <b style="font-size:16px">${name}${theme === k ? "（使用中）" : ""}</b><span style="color:var(--muted)">${desc}</span></button>`;
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>设置</h1><p>${IN_DSH ? "数据文件和调试工具" : "外观主题、数据文件和调试工具"}</p></div></header>
    ${IN_DSH ? "" : `<section class="card"><h2>${HEART}外观主题</h2>
      <div class="row">
        ${card("pink", "粉色 Q 版卡通", "默认主题：甜系配色、圆润卡片、Q 版小助手", ["#CF2E68", "#FFE4EE", "#F06292", "#FFF5F8"])}
        ${card("blue", "简约蓝白", "第一版主题：深色侧边栏、蓝色主色、清爽简洁", ["#2F5BEA", "#15171C", "#EEF2FF", "#F4F5F7"])}
      </div></section>`}
    <section class="card"><h2>${HEART}数据</h2>
      <p style="margin:0">人设、看过的视频、消息记录都保存在安装目录的 data 文件夹（SQLite 数据库 app.db），整个文件夹复制走就是完整备份。卸载软件时不会删除它。</p>
      <div class="actions"><button type="button" class="btn" data-act="open-data">打开数据文件夹</button></div></section>
    ${storageCard(S.storage)}
    <section class="card"><h2>${HEART}调试工具</h2>
      <p style="margin:0">如果某个动作在抖音上失效（比如找不到私信入口），先在弹出的浏览器里打开对应页面，再点下面的按钮，把 data\\debug 里新生成的截图和 HTML 发给开发者校准。页面定位写在 data\\selectors.json 里，也可以直接修改。</p>
      <div class="actions"><button type="button" class="btn" data-act="dump">保存当前页面结构</button></div></section>
    <section class="card"><h2>${HEART}浏览器窗口</h2>
      <p style="margin:0">她用的浏览器平时藏在屏幕外面、在后台运行，不会弹出来挡住你用电脑，也不会抢走你的键盘焦点。只有扫码登录、抖音要求手动验证时，才会自动拿到前面，完成后自动藏回去。请不要在任务栏里把它关掉。</p>
      <div class="actions">
        <button type="button" class="btn" data-act="browser-show">看看她的浏览器</button>
        <button type="button" class="btn" data-act="browser-hide">藏回后台</button>
      </div></section>
    <section class="card"><h2>${HEART}关于</h2>
      <p style="margin:0">${esc(S.st.app.name)}（${esc(S.st.app.name_en || "aiWannaTikTok")}）v${esc(S.st.app.version)} · 公开 AI 身份的抖音虚拟人，所有数据只保存在这台电脑上。</p>
      <p style="margin:0">作者：<b>liaozhijin</b> · 桌宠美术设计：<b>谢欣雨Rain</b></p>
      <p style="margin:0">许可证：源代码和文档用 MIT；桌宠角色形象（小女孩和她的 Q 版头像）版权归作者所有、保留所有权利，不适用 MIT，不能单独拿去用或仿制（见 LICENSE-ASSETS.md）。</p>
      <h3 class="oss-title">用到的开源组件</h3>
      <p style="margin:0;color:var(--muted)">感谢这些开源项目的作者和贡献者。</p>
      <div class="table-wrap"><table class="oss-table"><thead><tr><th>名称</th><th>在软件里做什么</th><th>许可证</th></tr></thead><tbody>
        ${((S.about && S.about.oss) || []).map((o) => `<tr><td>${esc(o.name)}<br><small style="color:var(--muted);word-break:break-all">${esc(o.url)}</small></td><td>${esc(o.use)}</td><td>${esc(o.license)}</td></tr>`).join("")}
      </tbody></table></div></section>`;
}

function mb(n) { n = Number(n || 0); return n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(0, n / 1024).toFixed(n ? 1 : 0)} KB`; }

/* 存储空间：数据库占多少、归档压缩了多少、各个文件夹多大 */
function storageCard(u) {
  if (!u) return `<section class="card"><h2>${HEART}存储空间</h2><p class="empty">正在统计…</p></section>`;
  const a = u.archive || {};
  const R = u.rows || {};
  const last = u.last || {};
  const arcN = Object.values(last.archived || {}).reduce((x, y) => x + Number(y || 0), 0);
  const item = (label, v, note) => `<div class="stat"><small>${label}</small><b>${mb(v)}</b>${note ? `<small class="hint" style="margin:0">${note}</small>` : ""}</div>`;
  return `<section class="card storage"><h2>${HEART}存储空间</h2>
    <p class="hint" style="margin:0">她会一直刷下去，记录越攒越多，所以软件会自动整理：最近的记录照常放着（查得快）；一个多月前的看视频、操作记录按天打包压缩归档（压缩前先用这些记录训练一本“字典”，同类记录压得更小），要看的时候再解压；淡忘的记忆也压缩收起来；数据库删掉的空间会还给磁盘。每 6 小时自动整理一次。</p>
    <div class="stat-grid">
      ${item("数据库", (u.db || 0) + (u.wal || 0), u.free ? `其中 ${mb(u.free)} 空着、等着回收` : "")}
      ${item("归档前的原始大小", a.raw, `${a.rows || 0} 条记录，${a.blocks || 0} 包`)}
      ${item("压缩后只占", a.stored, a.ratio ? `压缩到原来的 1/${a.ratio}` : "还没有需要归档的旧记录")}
      ${item("浏览器缓存", u.browser_cache, u.browser_running ? "浏览器开着，关掉后才能清" : "打开浏览器前会自动清到 300MB 以内")}
      ${item("调试快照", u.debug, "只留 14 天")}
      ${item("日报和成长卡", u.reports)}
      ${item("下载的视频", u.downloads)}
      ${item("本地模型", u.models)}
    </div>
    <p class="hint" style="margin:0">现在有：看过的视频 ${R.videos || 0} 条、操作记录 ${R.events || 0} 条、记忆 ${R.memories || 0} 条（淡忘收起的 ${R.memory_archive || 0} 条）、学到的 ${R.knowledge || 0} 条、私信记录 ${R.dm_history || 0} 条。${last.at ? `上次整理：${esc(last.at)}${arcN ? `，归档了 ${arcN} 条` : ""}。` : ""}</p>
    <div class="actions"><button type="button" class="btn btn-primary" data-act="storage-clean">现在整理</button>
      <button type="button" class="btn btn-sm" data-act="storage-load">重新统计</button></div>
  </section>`;
}

/* ---------- 页面切换和刷新 ---------- */
async function showPage(page) {
  S.page = page;
  if (IN_DSH && typeof window.__aiwOnPage === "function") {
    try { window.__aiwOnPage(page); } catch (e) { /* 设置页已经关了 */ }
  }
  renderSide();
  if (page === "dashboard") renderDashboard();
  else if (page === "inbox") { await loadMessages(); renderInbox(); }
  else if (page === "persona") { S.persona = await call("get_persona"); renderPersona(); }
  else if (page === "models") { const d = await call("get_providers"); S.providers = d.providers; S.tasks = d.tasks; renderModels(); }
  else if (page === "rules") { S.rules = await call("get_rules"); S.friends = await call("get_friends"); S.groups = await call("groups_list"); renderRules(); }
  else if (page === "drafts") { await loadDrafts(); renderDrafts(); }
  else if (page === "pet") { S.pet = await call("get_pet"); S.growth = await call("growth_info"); renderPet(); }
  else if (page === "settings") { if (!S.about) S.about = await call("about"); renderSettings(); S.storage = await call("storage_info"); renderSettings(); }
  else if (page === "memory") { await loadMemory(); renderMemory(); }
  else if (page === "tools") { S.tools = await call("tools_info"); S.jy = await call("jianying_info"); renderTools(); pollTools(); }
  else if (page === "history") {
    if (!S.hist.data) S.hist.day = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    await loadHistory(); renderHistory();
  }
  $("#main").scrollTop = 0;
  if (IN_DSH) {                       // 插件版：换页时内容轻轻淡入（定时刷新不重播）
    const m = $("#main");
    m.classList.remove("aiw-enter");
    void m.offsetWidth;
    m.classList.add("aiw-enter");
    setTimeout(() => m.classList.remove("aiw-enter"), 400);
  }
}

function applyTheme() {
  // 插件版跟着 DeepSeek Harness 自己的配色（浅色 / 深色都跟着变），没有粉色和蓝白主题；只有桌面版能选主题
  document.documentElement.dataset.theme = IN_DSH ? "dsh" : (S.st && S.st.ui.theme) || "pink";
}

async function refresh() {
  try {
    S.st = await call("get_state", S.evPage || 1);
  } catch (e) { return; }
  applyTheme();
  handleAttention(S.st.agent && S.st.agent.attention);
  const req = S.st.ui_request || {};
  if (S.uiSeq === null) S.uiSeq = req.seq;
  else if (req.seq !== S.uiSeq) { S.uiSeq = req.seq; if (req.page) { if (req.page === "drafts") S.selDraft = null; await showPage(req.page); } }
  handleWishes(S.st.wishes);
  toolEvents(S.st.tool_events);
  renderSide();
  const typing = document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
  if (S.page === "dashboard") renderDashboard();
  else if (S.page === "inbox" && !typing) { await loadMessages(); renderInbox(); }
  else if (S.page === "drafts" && !typing && S.draft && S.draft.status === "publishing") { await loadDrafts(); renderDrafts(); }
}

/* ---------- 其他功能：下载无水印视频、导出视频文案 ---------- */
const JOB_STATUS = { queued: ["neutral", "排队中"], running: ["warn", "进行中"] };

function fmtSecs(n) {
  n = Math.max(0, Math.floor(Number(n) || 0));
  const m = Math.floor(n / 60), r = n % 60;
  return m ? `${m} 分 ${r} 秒` : `${r} 秒`;
}

/* 任务做到哪一步了：分了几大步的（剪视频）一步步列出来，做完的打勾、正在做的写清楚在做什么、做了多久；
   没分步的就写这一小步在做什么，做得久了也写出来（看得出没卡死） */
function jobSteps(j) {
  const steps = j.steps || [];
  if (!steps.length) {
    return `<p class="hint" style="margin:0">${esc(j.stage)}${j.stage_secs > 20 ? `（这一步已经 ${fmtSecs(j.stage_secs)}）` : ""}</p>`;
  }
  const cur = steps.findIndex((x) => x.state === "active");
  return `<ol class="job-steps" aria-label="进度">${steps.map((x, i) => `<li class="job-step ${esc(x.state)}"${x.state === "active" ? ' aria-current="step"' : ""}>
      <span class="job-step-dot" aria-hidden="true">${x.state === "done" ? "✓" : x.state === "failed" ? "!" : i + 1}</span>
      <span>${esc(x.label)}</span>
      ${x.state === "active" ? `<small>${esc(j.stage)}${x.secs > 20 ? ` · 这一步已经 ${fmtSecs(x.secs)}` : ""}</small>` : ""}
    </li>`).join("")}</ol>
    <p class="hint" style="margin:0">${cur >= 0 ? `第 ${cur + 1} / ${steps.length} 步 · ` : ""}一共已经 ${fmtSecs(j.elapsed)}</p>`;
}

/* 只显示排队中、正在做的任务：做完了进度条就消失（不留记录） */
function jobRows(kinds) {
  const jobs = ((S.tools && S.tools.jobs) || []).filter((j) => kinds.includes(j.kind) && JOB_STATUS[j.status]);
  if (!jobs.length) return "";
  return `<ul class="job-list">${jobs.map((j) => {
    const [cls, label] = JOB_STATUS[j.status];
    return `<li class="job">
      <div class="job-head"><span class="pill ${cls}">${label}</span>${j.paused ? `<span class="pill warn">已暂停</span>` : ""}${j.site_name ? `<span class="pill neutral">${esc(j.site_name)}</span>` : ""}
        <span class="job-title" title="${esc(j.url)}">${esc(j.title || j.url)}</span>
        ${jobButtons(j)}</div>
      <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(j.progress * 100)}" aria-label="${esc(j.stage)}"><i style="width:${Math.max(3, Math.round(j.progress * 100))}%"></i></div>
      ${jobSteps(j)}
    </li>`;
  }).join("")}</ul>`;
}

/* 要在电脑上操作剪映的任务：暂停 / 继续 / 终止；别的任务：取消 */
function jobButtons(j) {
  if (!j.uses_jianying) return `<button type="button" class="btn btn-sm" data-act="tool-cancel" data-id="${j.id}">取消</button>`;
  return (j.paused ? `<button type="button" class="btn btn-sm btn-primary" data-act="tool-resume" data-id="${j.id}">继续</button>`
    : `<button type="button" class="btn btn-sm" data-act="tool-pause" data-id="${j.id}">暂停</button>`)
    + `<button type="button" class="btn btn-sm" data-act="tool-cancel" data-id="${j.id}" data-stop="1">终止</button>`;
}

/* “剪映”那一块最上面：正在用剪映处理的提示 */
function jianyingBusy() {
  const jobs = ((S.tools && S.tools.jobs) || []).filter((j) => j.uses_jianying && ["queued", "running"].includes(j.status));
  if (!jobs.length) return "";
  return jobs.map((j) => `<div class="alert" role="status" style="flex-wrap:wrap">
      <span style="flex:1 1 320px"><b>${j.paused ? "已暂停" : "正在使用剪映处理"}</b>：${esc(TOOL_KIND[j.kind] || "任务")}${j.title ? `《${esc(j.title)}》` : ""}${j.who ? `（主人 ${esc(j.who)} 让她做的）` : ""}<br>
        <small>${esc(j.stage || "")}（${Math.round((j.progress || 0) * 100)}%）</small>
        ${(j.steps || []).length ? jobSteps(j) : ""}</span>
      <span style="display:flex;gap:8px">${jobButtons(j)}</span>
    </div>`).join("") + `<p class="hint" style="margin:0">暂停：要在电脑上点剪映的那几步先不做，她不再抢你的鼠标键盘，点“继续”才接着做（导出文案、转文字这些后台的事照常做）。终止：这次任务直接结束。她刷视频、回消息都不受影响；这时主人再下新命令，她会告诉主人还有事在做，做完再说。</p>`;
}

/* 刚做完的任务：成功给个小提示；失败弹窗说原因（这是唯一会弹窗的情况） */
const TOOL_KIND = { video: "下载视频", text: "导出视频文案", cut: "剪视频（剪映草稿）", voiceover: "文案配音（剪映草稿）", setup: "" };
async function toolEvents(evts) {
  for (const ev of evts || []) {
    const what = ev.kind === "setup" ? ev.title : TOOL_KIND[ev.kind] || "任务";
    if (ev.status === "done" && ev.warning) {          // 做完了，但有一部分没成功（比如改写失败）：也说清楚
      await dialog({ title: `${what}完成了，但有一部分没成功`, html: `<p style="margin:0 0 8px"><b>${esc(ev.title || "")}</b></p>
        <p style="margin:0;white-space:pre-wrap">${esc(ev.warning)}</p>`, ok: "知道了", cancel: "" });
    } else if (ev.status === "done") {
      toast(ev.kind === "setup" ? (ev.note || `${what}：完成`) : `${what}完成：${ev.files && ev.files[0] ? ev.files[0] : ev.title}`);
    } else if (ev.status === "failed") {
      await dialog({ title: `${what}没成功`, html: `<p style="margin:0 0 8px"><b>${esc(ev.title || "")}</b></p>
        ${ev.url && ev.url !== ev.title ? `<p class="hint" style="margin:0 0 8px;word-break:break-all">${esc(ev.url)}</p>` : ""}
        <p style="margin:0;white-space:pre-wrap">${esc(ev.error || "不知道为什么没成功")}</p>`, ok: "知道了", cancel: "" });
    }
  }
}

function renderTools() {
  const t = S.tools || { settings: {}, status: {}, asr: {}, jobs: [] };
  const st = t.status || {}, cfg = t.settings || {}, asr = t.asr || {};
  const yt = st.ytdlp ? `下载组件 yt-dlp ${esc(st.ytdlp)}${st.updated ? "（已更新）" : ""}` : "没有下载组件 yt-dlp";
  const js = st.js ? `JavaScript 运行环境：${esc(st.js)}` : "没有 JavaScript 运行环境（下载 YouTube 要用）";
  $("#main").innerHTML = `
    <header class="page-head"><div><h1>其他功能</h1><p>粘贴视频网站的地址：把视频下载到电脑上（不带水印、原画质），或者把视频里说的话导出成文本文件。抖音、YouTube、B 站、TikTok、快手、微博……都可以</p></div>
      <button type="button" class="btn" data-act="tool-open" data-path="">打开保存文件夹</button></header>
    <div class="row">
      <div class="col grow-1">
        <section class="card"><h2>${HEART}下载无水印视频</h2>
          <p class="hint" style="margin:0">在抖音 App 里点“分享 → 复制链接”，或者复制浏览器地址栏里的网址，整段粘贴进来就行（一次可以贴好几个，一行一个）。
            <b>不用她去操作，也不用登录</b>：抖音先读作品分享页（和网上的“抖音解析”工具一样），要原画质时在后台单独开一个看不见的浏览器读网页里的作品数据（和“抖音视频下载器”插件一样），图文作品下载原图；
            YouTube、B 站等其他网站和 en.loader.to 这类网站一样，可以选画质，或者只要声音（MP3 / M4A）。</p>
          <label class="sr-only" for="tool-video-url">视频地址</label>
          <textarea id="tool-video-url" class="input" rows="3" placeholder="比如：7.43 复制打开抖音，看看【xx的作品】… https://v.douyin.com/xxxx/  或  https://www.youtube.com/watch?v=…"></textarea>
          <div class="field"><label for="tool-format">下载成什么格式</label><select id="tool-format" class="input" style="max-width:260px">${[["best", "最高画质 MP4"], ["1080", "1080p MP4"], ["720", "720p MP4"], ["480", "480p MP4"], ["mp3", "只要声音 MP3"], ["m4a", "只要声音 M4A"]].map(([k, l]) => `<option value="${k}" ${(cfg.format || "best") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
          <label class="toggle-row"><span>抖音尽量下原画质（2K / 4K 这些档位只在网页数据里有：在后台单独开一个看不见的浏览器读，会慢几秒；不勾选就只读分享页，最高 1080p）</span><input id="tool-dybest" type="checkbox" ${cfg.douyin_best !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>同样的画质里优先 H.264（老电脑、老播放器更容易打开；不勾选就是纯按画质最高）</span><input id="tool-h264" type="checkbox" ${cfg.prefer_h264 ? "checked" : ""}></label>
          <div class="actions"><button type="button" class="btn btn-primary" data-act="tool-start" data-kind="video">开始下载</button></div>
          ${jobRows(["video"])}
        </section>
        <section class="card"><h2>${HEART}导出视频文案</h2>
          <p class="hint" style="margin:0">把视频里说的话导出成 .txt 文本（带标题、作者、地址、简介），可以同时导出 .srt 字幕。有平台字幕的（YouTube、B 站的 CC / AI 字幕）直接用字幕，最准；
            没有字幕的，下载声音后在本机语音转文字（Whisper，不上传、不花钱，视频越长越久）。</p>
          <label class="sr-only" for="tool-text-url">视频地址</label>
          <textarea id="tool-text-url" class="input" rows="3" placeholder="粘贴视频的分享链接或网址，一次可以贴好几个"></textarea>
          <div class="grid">
            <div class="field"><label for="tool-lang">视频的语言</label><select id="tool-lang" class="input">${[["auto", "自动识别"], ["zh", "中文"], ["en", "英文"]].map(([k, l]) => `<option value="${k}" ${cfg.lang === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
            <div class="field"><label for="tool-asr">语音转文字用的模型</label><select id="tool-asr" class="input">${[["tiny", "tiny：最快"], ["base", "base：推荐"], ["small", "small：最准、最慢"]].map(([k, l]) => `<option value="${k}" ${(cfg.asr_model || "base") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
          </div>
          <label class="toggle-row"><span>同时导出 .srt 字幕文件（带时间）</span><input id="tool-srt" type="checkbox" ${cfg.srt !== false ? "checked" : ""}></label>
          <label class="toggle-row"><span>用大模型加标点、分段、改错别字（会花一点模型的钱；不改写内容）</span><input id="tool-polish" type="checkbox" ${cfg.polish ? "checked" : ""}></label>
          <label class="toggle-row"><span><b>用大模型改写成适合发短视频的文案</b>（用“模型与 API Key”里写作用的模型，会花一点模型的钱）：知识点和原文完全一致、字数差不多只是更精简、换成原创的说法、开头抓人结尾引导评论，另给 3 个标题和 5 个话题。导出的文本里原文和改写都有</span><input id="tool-rewrite" type="checkbox" ${cfg.rewrite ? "checked" : ""}></label>
          <div class="field" ${cfg.rewrite ? "" : "hidden"} id="tool-rewrite-box"><label for="tool-rewrite-extra">改写时的补充要求（可以不填，比如“面向新手宝妈”“语气更活泼”）</label>
            <input id="tool-rewrite-extra" class="input" maxlength="300" value="${esc(cfg.rewrite_extra || "")}" placeholder="不填就按默认的改写规则"></div>
          <div class="actions" style="margin:0"><button type="button" class="btn btn-sm btn-link" data-act="tool-rules">看看改写规则</button></div>
          ${asr.installed === false ? `<p class="hint" style="margin:0;color:var(--bad-text)">没装语音转文字的组件 faster-whisper：没有字幕的视频导不出文字（重新运行 build.bat 安装）</p>` : ""}
          <div class="actions"><button type="button" class="btn btn-primary" data-act="tool-start" data-kind="text">开始导出</button></div>
          ${jobRows(["text"])}
        </section>
        ${cutSection(cfg)}
        ${voiceoverSection(cfg)}
      </div>
      <div class="col grow-1">
        <section class="card"><h2>${HEART}保存位置和网络</h2>
          <div class="field"><span class="label">保存到</span><div class="actions" style="margin:0"><code style="word-break:break-all">${esc(cfg.dir_effective || "")}</code>
            <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="dir">换一个文件夹</button></div>
            <p class="hint" style="margin:0">视频放在“视频”子文件夹，文案放在“文案”子文件夹。</p></div>
          <div class="field"><label for="tool-proxy">代理（访问 YouTube 等需要时填，比如 http://127.0.0.1:7890；抖音不用填）</label>
            <input id="tool-proxy" class="input" value="${esc(cfg.proxy || "")}" placeholder="不用代理就留空"></div>
          <div class="field"><span class="label">cookies.txt（可选：YouTube 要求登录确认、B 站要下 1080P 以上时用）</span>
            <div class="actions" style="margin:0"><code style="word-break:break-all">${esc(cfg.cookies || "没有")}</code>
            <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="cookies">选择文件</button>
            ${cfg.cookies ? `<button type="button" class="btn btn-sm" data-act="tool-nocookies">不用了</button>` : ""}</div>
            <p class="hint" style="margin:0">用浏览器扩展（比如 Get cookies.txt LOCALLY）从你自己登录的网站导出。只在你的电脑上用，不会上传。</p></div>
          <div class="actions"><button type="button" class="btn btn-sm" data-act="tool-save">保存</button></div>
        </section>
        <section class="card"><h2>${HEART}下载组件</h2>
          <ul style="margin:0;padding-left:18px;line-height:1.9">
            <li>${yt}</li><li>${js}</li><li>${st.ffmpeg ? "合并画面和声音：ffmpeg（软件自带）" : "没有 ffmpeg：画面和声音分开的视频合不起来"}</li>
            <li>语音转文字：${asr.installed ? `Whisper（已有模型：${esc((asr.models || []).join("、") || "第一次用时下载")}）` : "没装"}</li></ul>
          <p class="hint" style="margin:0">网站一改版，下载组件就可能失效：遇到下载不了，先点“更新下载组件”（下载官方最新版，重启软件后生效）。
            下载 YouTube 需要 JavaScript 运行环境（yt-dlp 官方的要求），电脑上没有 deno / node 的话点“安装 deno”，只下载这一个程序放在软件的 data 文件夹里。</p>
          <div class="actions">
            <button type="button" class="btn btn-sm" data-act="tool-setup" data-what="ytdlp">更新下载组件</button>
            ${st.js ? "" : `<button type="button" class="btn btn-sm" data-act="tool-setup" data-what="deno">安装 deno</button>`}
          </div>
          ${jobRows(["setup"])}
        </section>
        ${jianyingSection(cfg)}
        <section class="card" style="background:var(--tint)"><h2>用之前请注意</h2>
          <p class="hint" style="margin:0">只下载你自己的作品、或者已经得到作者允许的内容，用于个人学习、备份；转载、二次发布请先取得作者授权，并遵守各个平台的用户协议和法律法规。</p></section>
      </div>
    </div>`;
}

/* 剪映：剪视频、文案配音（只生成草稿，你打开剪映验收、导出） */
function cutSection(cfg) {
  const picked = S.cutPicked || [];
  return `<section class="card"><h2>${HEART}剪视频（剪映草稿）</h2>
    <p class="hint" style="margin:0">选好素材、用一句话说怎么剪，她在剪映里剪一个草稿：<b>剪精华 / 剪出讲某件事的那段</b>（按视频里说的话挑）、<b>口播精剪</b>（去停顿、说错重说的、重复的只留最后一遍）、<b>自动加字幕</b>（可以在剪映里直接改字）。
      不导出成片：剪好后她会自己打开剪映、点开这个草稿给你验收（可以在下面“剪映”里关掉），你再改、再导出。主人也可以在私信 / 群里说“把 D:\\素材\\xx.mp4 剪个 1 分钟精华”。</p>
    <div class="actions" style="margin:0"><button type="button" class="btn btn-sm" data-act="cut-pick" data-what="cut_files">选视频（可以多选）</button>
      <button type="button" class="btn btn-sm" data-act="cut-pick" data-what="cut_folder">选一个素材文件夹</button>
      ${picked.length ? `<button type="button" class="btn btn-sm" data-act="cut-clear">清空</button>` : ""}</div>
    <p class="hint" style="margin:0;word-break:break-all">${picked.length ? picked.map(esc).join("<br>") : "还没选素材"}</p>
    <div class="field"><label for="cut-how">怎么剪</label><textarea id="cut-how" class="input" rows="2" placeholder="比如：剪一个 60 秒左右的精华 / 把讲价格的那段剪出来 / 口播精剪，去掉停顿和口误"></textarea></div>
    <label class="toggle-row"><span>口播精剪（去掉停顿、说错重说的、重复的句子）</span><input id="cut-tight" type="checkbox"></label>
    <label class="toggle-row"><span>自动加字幕</span><input id="cut-subs" type="checkbox" checked></label>
    <div class="field"><label for="cut-sec">成片大概多少秒（0 = 她看内容决定）</label><input id="cut-sec" type="number" min="0" class="input" style="max-width:140px" value="${cfg.cut_seconds || 0}"></div>
    <div class="actions"><button type="button" class="btn btn-primary" data-act="cut-start">开始剪</button></div>
    ${jobRows(["cut"])}
  </section>`;
}
function voiceoverSection(cfg) {
  return `<section class="card"><h2>${HEART}文案配音（剪映草稿）</h2>
    <p class="hint" style="margin:0">粘贴视频地址：她先按上面“导出视频文案”设好的规则导出一份 .txt（存在下载文件夹的“文案”里，和你点“导出”一样），再读这个 .txt——勾了“改写”用里面改写后的文案，不勾用原文——把文字放到剪映时间轴上，自动点“文本朗读”、用你设好的音色配音，再把每一段配音首尾拼接整齐、字幕对齐，生成一个剪映草稿，你只要验收。
      <b>她要操作剪映的界面</b>：你一动鼠标、键盘她就先停下（不跟你抢），你 10 秒不动她会接着做，确认一下剪映现在在哪一步、从那一步继续，直到做完；剪映要登录过（文本朗读要登录才能用）。主人也可以在私信 / 群里发视频卡片（或者贴视频地址）说“导出文案改写一下，用知性女声 1.2 倍速配个音”：说了“改写”才用改写后的文案，没说就用原文；她不会先打开视频看，直接交给软件做。</p>
    <label class="sr-only" for="vo-url">视频地址</label>
    <textarea id="vo-url" class="input" rows="2" placeholder="粘贴视频的分享链接或网址"></textarea>
    <div class="grid">
      <div class="field"><label for="vo-voice">剪映里的音色名（和剪映“朗读”里写的一样）</label><input id="vo-voice" class="input" maxlength="30" list="vo-voices" value="${esc(cfg.jy_voice || "")}" placeholder="比如：知性女声（留空用剪映默认的）">
        <datalist id="vo-voices">${(cfg.jy_voices || []).map((v) => `<option value="${esc(v)}"></option>`).join("")}</datalist></div>
      <div class="field"><label for="vo-speed">语速（倍）</label><input id="vo-speed" type="number" min="0.5" max="3" step="0.05" class="input" value="${cfg.jy_speed ?? 1}"></div>
      <div class="field"><label for="vo-vol">音量（%）</label><input id="vo-vol" type="number" min="0" max="200" step="5" class="input" value="${cfg.jy_volume ?? 100}"></div>
    </div>
    <p class="hint" style="margin:0">${(cfg.jy_voices || []).length ? `她在剪映“朗读”里见过的音色（输入框里点一下能选）：${(cfg.jy_voices || []).slice(-30).map(esc).join("、")}` : "她第一次在剪映里配音时，会把“朗读”里看到的音色名都记下来，以后在这里能直接选。"}
      也可以用你自己在剪映里克隆好的音色（会消耗剪映积分，积分不够她会告诉你、这次不生成）。生成以后她把每段配音听一遍：去掉头尾空白、把句子中间的长停顿剪短，字幕跟着对齐；听着读错字或卡住的句子再让剪映读一遍，哪遍好用哪遍。
      主人一句话就能指定：“用解说小帅、1.2 倍速、音量 80 配个音”“用我克隆的声音配个音”（中文数字也行，比如“一点二倍速”“音量八十”）；名字差一个字（“知性女生”）她会用剪映里写的那个，并告诉主人。</p>
    <label class="toggle-row"><span>用改写后的文案配音（导出时用大模型改写；不勾就用原文配音）</span><input id="vo-rw" type="checkbox"></label>
    <div class="actions"><button type="button" class="btn btn-primary" data-act="vo-start">开始配音</button></div>
    ${jobRows(["voiceover"])}
  </section>`;
}
function jianyingSection(cfg) {
  const j = S.jy || {};
  const ok = (b, y, n) => (b ? `<span class="pill ok">${y}</span>` : `<span class="pill warn">${n}</span>`);
  return `<section class="card"><h2>${HEART}剪映</h2>
    ${jianyingBusy()}
    <ul style="margin:0;padding-left:18px;line-height:1.9">
      <li>草稿文件夹：${j.drafts ? `<code style="word-break:break-all">${esc(j.drafts)}</code>` : `<span style="color:var(--bad-text)">${esc(j.drafts_problem || "没找到")}</span>`}</li>
      <li>剪映程序：${j.exe ? `<code style="word-break:break-all">${esc(j.exe)}</code>` : "没找到（文案配音、剪好后自动打开要用：点下面“选剪映安装目录”）"}</li>
      <li>生成草稿的组件 pyJianYingDraft：${ok(j.lib, "有", "没装（重新运行 build.bat）")}</li>
      <li>认屏幕上的字（文案配音时操作剪映用）：${ok(j.ocr, "有", "没装（重新运行 build.bat）")}</li></ul>
    <div class="actions">
      <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="jy_drafts">换草稿文件夹</button>
      <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="jy_dir">选剪映安装目录</button>
      <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="jy_exe">选剪映程序</button>
      <button type="button" class="btn btn-sm" data-act="tool-pick" data-what="material_dir">设素材文件夹</button></div>
    <label class="toggle-row"><span>剪好、配好后自己打开剪映，点开那个草稿给你验收<span class="hint" style="display:block;margin:2px 0 0">剪映开着的话她会先关掉再打开（新草稿要重开剪映才出现在列表里；剪映会自动保存你正在改的草稿，关不掉时她会告诉你）。你用电脑时她停下，10 秒不动接着做。</span></span><input id="jy-open" type="checkbox" ${cfg.jy_open_after !== false ? "checked" : ""}></label>
    <label class="toggle-row"><span>用我克隆的音色时，积分够就自动确认消耗积分<span class="hint" style="display:block;margin:2px 0 0">用你自己在剪映里克隆好的音色朗读要消耗剪映积分：开着，剪映问的时候她点确认；积分不够，她关掉提示、这次不生成配音，告诉你积分不足。关掉的话，要消耗积分她就不做。她只选你已经克隆好的音色，从不点“点击克隆”。${(cfg.jy_clone_voices || []).length ? `她见过的你的克隆音色：${(cfg.jy_clone_voices || []).map(esc).join("、")}` : ""}</span></span><input id="jy-points" type="checkbox" ${cfg.jy_points_ok !== false ? "checked" : ""}></label>
    <p class="hint" style="margin:0">安装目录选剪映装在的那个文件夹就行（比如 <code>C:\\Users\\你\\AppData\\Local\\JianyingPro</code>），她自己找里面的 JianyingPro.exe。草稿文件夹在剪映的“全局设置 → 草稿位置”里能看到，没改过的话会自动找到。素材文件夹：主人说“剪素材文件夹里最新的那个”时用（不设就用下载的“视频”文件夹）${cfg.material_dir ? `，现在是 <code>${esc(cfg.material_dir)}</code>` : ""}。
      她只新建草稿（名字带“她剪的 / 她的配音”和时间），从不改、不删你已有的草稿和素材；草稿是按路径引用素材的，素材别挪走。文案配音时每一步的截图存在 data\\debug\\jianying 里，哪一步没做成看截图就知道。</p>
  </section>`;
}

function toolOpts() {
  return { format: $("#tool-format")?.value, douyin_best: $("#tool-dybest")?.checked, prefer_h264: $("#tool-h264")?.checked, lang: $("#tool-lang")?.value, asr_model: $("#tool-asr")?.value, srt: $("#tool-srt")?.checked, polish: $("#tool-polish")?.checked, rewrite: $("#tool-rewrite")?.checked, rewrite_extra: ($("#tool-rewrite-extra")?.value || "").trim() };
}

async function pollTools() {
  if (S.page !== "tools" || S.toolPoll) return;
  S.toolPoll = true;
  try {
    while (S.page === "tools") {
      const r = await call("tools_jobs");
      if (!r) break;
      const jobs = r.jobs || [];
      const before = JSON.stringify((S.tools && S.tools.jobs) || []);
      S.tools.jobs = jobs;
      const typing = document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
      if (JSON.stringify(jobs) !== before && !typing) renderTools();
      toolEvents(r.events);
      // 没有任务时也慢慢看着：主人在私信 / 群里让她做的事一开始，“剪映”那里就能看到、能暂停
      await new Promise((r) => setTimeout(r, jobs.length ? 800 : 3000));
    }
  } finally { S.toolPoll = false; }
}

/* 好友下拉框：勾选状态和“喜欢看什么” */
function friendChoices() {
  const fr = (S.friends && S.friends.friends) || [];
  const checks = Object.fromEntries($$(".fr-check").map((c) => [c.dataset.uid, c.checked]));
  const tags = Object.fromEntries($$(".fr-tags").map((c) => [c.dataset.uid, c.value.trim()]));
  return fr.map((f) => ({ uid: f.uid, enabled: f.uid in checks ? checks[f.uid] : !!f.enabled, tags: f.uid in tags ? tags[f.uid] : (f.tags || "") }));
}
function keepFriendInputs() {
  if (!S.friends) return;
  const ch = friendChoices();
  S.friends.friends = S.friends.friends.map((f) => { const c = ch.find((x) => x.uid === f.uid); return c ? { ...f, enabled: c.enabled ? 1 : 0, tags: c.tags } : f; });
}
document.addEventListener("change", async (e) => {
  if (e.target.classList && e.target.classList.contains("mem-imp")) {
    await call("memory_action", "importance", Number(e.target.dataset.id), Number(e.target.value));
    await loadMemory(); renderMemory(); toast(Number(e.target.value) >= 5 ? "设成重要了，她不会忘" : "重要程度改好了");
    return;
  }
  if (e.target.id === "jy-points") {
    const s = await call("tools_settings", { jy_points_ok: e.target.checked });
    if (s) { S.tools.settings = s; toast(e.target.checked ? "用克隆音色时，积分够她就自动确认" : "要消耗积分时她不做，告诉你"); }
    return;
  }
  if (e.target.id === "jy-open") {
    const s = await call("tools_settings", { jy_open_after: e.target.checked });
    if (s) { S.tools.settings = s; toast(e.target.checked ? "做好后她会打开剪映给你看" : "做好后不打开剪映了，你自己打开看"); }
    return;
  }
  if (e.target.id === "tool-rewrite") {                 // 勾了“改写”才显示“补充要求”
    const box = $("#tool-rewrite-box");
    if (box) box.hidden = !e.target.checked;
  }
  if (e.target.classList && e.target.classList.contains("grp-mute") && S.page === "rules") {
    const g = await call("group_mute", e.target.dataset.name, e.target.checked);
    if (g) { S.groups = g; toast(e.target.checked ? "这个群里她只看、不说话了" : "这个群里有人 @ 她，她会回"); }
    return;
  }
  if (e.target.classList && e.target.classList.contains("fr-check") && S.page === "rules") {
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs(); renderRules();
  }
  if (e.target.id === "d-panel" && S.page === "drafts" && S.draft) {  // 文字写在白卡片上 / 直接写在图上：马上重画
    const cur = S.draft.card_bg || S.draft.bg_default || "none";
    (async () => {
      await call("save_draft", S.selDraft, collectDraft());
      toast("正在重画卡片…");
      await call("draft_set_bg", S.selDraft, cur, e.target.checked);
      await loadDrafts(); renderDrafts();
    })();
  }
});

/* ---------- 按钮动作 ---------- */
const ACT = {
  nav: (el) => showPage(el.dataset.page),
  login: async () => {
    if (S.st.agent.logged_in) {
      await dialog({ title: "已经登录啦", body: "抖音已经登录着，不用再扫码。登录状态会一直保存在这台电脑上，下次点“开始刷视频”会直接开始。想换账号的话，先点“退出登录”。", cancel: "" });
      return;
    }
    await call("douyin_login");
    toast("浏览器窗口打开后，用抖音 App 扫码登录");
  },
  logout: async () => {
    const ok = await dialog({
      title: "退出抖音登录？",
      body: "退出后，她会停止刷视频，这台电脑上保存的抖音登录状态会被清除。下次需要重新扫码登录（抖音可能会要求验证手机）。",
      ok: "确定退出", cancel: "先不退出",
    });
    if (!ok) return;
    await call("douyin_logout");
    toast("已退出抖音登录");
    setTimeout(refresh, 1500);
  },
  start: async () => {
    const go = await dialog({
      title: "开始刷视频前",
      body: "登录抖音的浏览器不能关闭，避免影响观看视频，浏览器可以后台运行，你可以去做别的事情，不影响。",
      ok: "知道了，开始刷视频",
    });
    if (!go) return;
    await call("start_agent");
    toast("她开始刷视频啦");
    setTimeout(refresh, 800);
  },
  pause: async (el) => {
    if (el) { el.disabled = true; el.textContent = "正在停下…"; }
    await call("pause_agent");
    toast("好的，她做完手上这一小步就休息");
    refresh();
  },
  activity: (el) => showActivity(el.dataset.k),
  "event-detail": (el) => showEventDetail(el.dataset.ref, el.dataset.title),
  "tp-open": (el) => openTimePop(el),
  "tp-pick": (el) => pickTime(el),
  "ev-page": async (el) => { S.evPage = Number(el.dataset.p) || 1; S.st = await call("get_state", S.evPage); renderDashboard(); },
  "h-page": async (el) => { S.hist.page = Number(el.dataset.p) || 1; await loadHistory(); renderHistory(); $("#main").scrollTop = 0; },
  "h-day": async (el) => { S.hist.day = el.dataset.day || ""; S.hist.page = 1; await loadHistory(); renderHistory(); },
  "h-shift": async (el) => {
    if (!S.hist.day) return;
    S.hist.day = shiftDay(S.hist.day, Number(el.dataset.n)); S.hist.page = 1; await loadHistory(); renderHistory();
  },
  "open-video": async (el) => { await call("open_video", el.dataset.url); },
  "check-inbox": async () => { await call("check_inbox_now"); toast("马上去看看有没有人找她"); },
  dismiss: async () => { await call("dismiss_alert"); refresh(); },
  "goto-msg": async (el) => { S.msgFilter = "pending"; S.selMsg = Number(el.dataset.id); await showPage("inbox"); },

  "msg-filter": async (el) => { S.msgFilter = el.dataset.f; S.selMsg = null; await loadMessages(); renderInbox(); },
  "msg-sel": (el) => { S.selMsg = Number(el.dataset.id); renderInbox(); },
  "msg-do": async (el) => {
    const act = el.dataset.do;
    const text = act === "manual" ? $("#manual-text").value.trim() : "";
    if (act === "manual" && !text) return toast("先写好回复内容", true);
    if (act === "block" && !confirm("以后都不自动回复这个人了，确定吗？")) return;
    await call("message_action", S.selMsg, act, text);
    toast({ manual: "已交给她发送", open: "已在浏览器里打开", done: "已标记", block: "以后不回复此人" }[act]);
    await loadMessages(); renderInbox();
  },

  interest: (el) => {
    const v = el.dataset.v; const list = S.persona.interests || [];
    S.persona.interests = list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
    el.setAttribute("aria-pressed", String(S.persona.interests.includes(v)));
  },
  "add-interest": () => {
    const v = $("#new-interest").value.trim();
    if (!v) return;
    S.persona = { ...S.persona, ...collectPersona() };
    if (!S.persona.interests.includes(v)) S.persona.interests.push(v);
    renderPersona();
  },
  "save-persona": async () => { await call("save_persona", collectPersona()); S.persona = await call("get_persona"); await refresh(); renderPersona(); toast("人设已保存"); },
  "reset-avatar": async () => { await call("reset_avatar"); S.st.persona.avatar_url = ""; S.persona = { ...S.persona, ...collectPersona() }; renderSide(); renderPersona(); },
  "sync-sig": async () => {
    await call("save_persona", collectPersona());
    const bio = await call("sync_signature");
    toast("正在同步到抖音简介：" + bio);
  },
  "try-send": async () => {
    const input = $("#try-input"); const text = input.value.trim();
    if (!text || S.busy) return;
    S.busy = true; S.persona = { ...S.persona, ...collectPersona() };
    S.tryLog.push({ role: "them", text }); renderPersona();
    try {
      const d = await call("try_chat", text);
      S.tryLog.push({ role: "me", text: d.ok ? d.text : `（这条不会发出去：${d.reason}）${d.text}` });
    } catch (e) { S.tryLog.push({ role: "me", text: "（没能回复：" + e.message + "）" }); }
    S.busy = false; renderPersona();
  },

  "prov-sel": (el) => { S.selProv = el.value; renderModels(); },
  "toggle-key": (el) => { const k = $("#m-key"); k.type = k.type === "password" ? "text" : "password"; el.textContent = k.type === "password" ? "显示" : "隐藏"; },
  "save-prov": async () => { await call("save_provider", collectProvider()); S.visDraftFor = null; await showPage("models"); toast("已保存"); },
  "clear-key": async () => { if (!confirm("确定删除这家的 API Key 吗？")) return; await call("save_provider", { ...collectProvider(), api_key: "", clear_key: true }); S.visDraftFor = null; await showPage("models"); },
  "test-prov": async () => {
    const out = $("#test-result"); out.innerHTML = '<span class="pill neutral" style="align-self:flex-start">逐个测试模型中，请稍等…</span>';
    await call("save_provider", collectProvider());
    try {
      const d = await call("test_provider", S.selProv, "");
      out.innerHTML = d.results.map((r) => {
        if (!r.ok) return `<span class="pill bad" style="align-self:flex-start;white-space:normal">✕ ${esc(r.model)}：${esc(r.error)}</span>`;
        const v = r.vision_ok === true ? " · 看图正常" : r.vision_ok === false ? ` · ${esc(r.error)}` : " · 未勾选识图";
        return `<span class="pill ${r.vision_ok === false ? "warn" : "ok"}" style="align-self:flex-start;white-space:normal">● ${esc(r.model)}：连接成功 · ${r.seconds} 秒${v}</span>`;
      }).join("");
      const prov = await call("get_providers"); S.providers = prov.providers;
    } catch (e) { out.innerHTML = `<span class="pill bad" style="align-self:flex-start">测试失败：${esc(e.message)}</span>`; }
  },
  "save-tasks": async () => {
    const t = {};
    for (const [k] of TASKS) { const [provider, ...m] = ($("#task-" + k).value || "").split("|"); t[k] = { provider: provider || "", model: m.join("|") }; }
    await call("save_tasks", t); S.tasks = t; toast("分工已保存"); refresh();
  },

  topic: (el) => {
    const v = el.dataset.v; const r = S.rules;
    r.topics = r.topics.includes(v) ? r.topics.filter((x) => x !== v) : [...r.topics, v];
    el.setAttribute("aria-pressed", String(r.topics.includes(v)));
  },
  "md-clear": () => { S.persona = { ...S.persona, ...collectPersona(), prompt_md: "", prompt_md_name: "" }; renderPersona(); toast("点“保存”后生效"); },
  "ar-add": () => { S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs(); S.rules.auto_replies.push({ keys: "", reply: "" }); renderRules(); },
  "ar-del": (el) => { S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs(); S.rules.auto_replies.splice(Number(el.dataset.i), 1); renderRules(); },
  "own-add": () => {
    const pick = $("#own-pick");
    if (!pick || !pick.value) { toast("先点“刷新好友列表”，再从互关好友里选一位", true); return; }
    const name = pick.value;
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs();
    S.rules.owners.push({ name, call: "", relation: "", enabled: 1, chat: 1, share: 1, at: 1, closeness: 0 });
    renderRules(); toast(`把 ${name} 设为主人了，填好称呼后记得点右上角“保存”`);
  },
  "own-del": (el) => { S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs(); S.rules.owners.splice(Number(el.dataset.i), 1); renderRules(); },
  "mem-tab": async (el) => { S.mem.tab = el.dataset.t; S.mem.person = ""; S.mem.q = ""; await loadMemory(); renderMemory(); },
  "mem-search": async () => { S.mem.q = $("#mem-q").value.trim(); await loadMemory(); renderMemory(); },
  "mem-clear": async () => { S.mem.q = ""; S.mem.person = ""; await loadMemory(); renderMemory(); },
  "mem-person": async (el) => { S.mem = { tab: "events", q: "", person: el.dataset.name, data: null }; await showPage("memory"); },
  "know-ok": async (el) => { await call("memory_action", "confirm_knowledge", Number(el.dataset.id)); await loadMemory(); renderMemory(); toast("确认了"); },
  "faded-back": async (el) => { await call("memory_action", "restore_faded", Number(el.dataset.id)); await loadMemory(); renderMemory(); toast("她想起来了"); },
  "faded-del": async (el) => {
    const ok = await dialog({ title: "彻底删除这条记忆？", html: "<p>删除以后就再也想不起来了。</p>", ok: "删除", cancel: "算了" });
    if (!ok) return;
    await call("memory_action", "delete_faded", Number(el.dataset.id)); await loadMemory(); renderMemory(); toast("删掉了");
  },
  "report-view": async (el) => { await showReport(el.dataset.day); },
  "doc-fb": async (el) => { await call("doctor_feedback", Number(el.dataset.id), el.dataset.s); await refresh(); toast(el.dataset.s === "dismissed" ? "好的" : "谢谢反馈"); },
  "doc-history": async () => {
    const d = await call("doctor_info");
    if (!d) return;
    const eff = (k, label) => { const e = d.effect[k]; return `<li>${label}：提醒了 ${e.cards} 次，你说有用 ${e.helpful} 次、没用 ${e.useless} 次${e.rate !== null ? `（有用的占 ${e.rate}%）` : ""}</li>`; };
    const ST = { open: "待你看", helpful: "有用", useless: "没用", dismissed: "知道了" };
    const list = d.cards.map((c) => `<li>${esc(c.day.slice(5))} ${esc(c.title)} <span class="pill neutral">${ST[c.status] || c.status}</span></li>`).join("");
    await dialog({ title: "她的自检", html: `<p class="hint">自检只用固定的规则看最近 24 小时的记录（不调用模型）：反复发不出去、通知面板打不开、模型老出错、花费用得太快、卡住了、待你处理太多、占的空间太大……同一条规则一天最多提醒一次。</p>
      <ul>${eff("d7", "最近 7 天")}${eff("d30", "最近 30 天")}</ul>${list ? `<h3 class="sub-h">最近的提醒</h3><ul>${list}</ul>` : ""}`, ok: "关闭", cancel: "", wide: true });
  },
  "storage-clean": async (el) => {
    el.disabled = true; toast("正在整理，可能要几秒钟…");
    const r = await call("storage_clean");
    if (r) { S.storage = r.usage; renderSettings(); toast(`整理好了，省出 ${(r.done.saved / 1048576).toFixed(1)} MB${r.done.cache_skipped ? "（浏览器开着，缓存没清）" : ""}`); }
    el.disabled = false;
  },
  "storage-load": async () => { S.storage = await call("storage_info"); renderSettings(); },
  "growth-card": async () => {
    const r = await call("growth_card");
    if (!r) return;
    const ok = await dialog({ title: "她的成长卡", html: `<img src="${r.url}" alt="成长卡" style="width:100%;border-radius:16px">`, ok: "在文件夹里看", cancel: "关闭", wide: true });
    if (ok) await call("growth_card_open");
  },
  "know-del": async (el) => { await call("memory_action", "delete_knowledge", Number(el.dataset.id)); await loadMemory(); renderMemory(); toast("这条删掉了"); },
  "learn-now": async (el) => {
    el.disabled = true; toast("她在整理学到的东西…");
    const r = await call("memory_action", "learn_now");
    await loadMemory(); renderMemory();
    if (r) toast(`整理好了${r.cost ? `，花了 ¥${r.cost}` : ""}`);
  },
  "taste-think": async (el) => {
    el.disabled = true; toast("她在想自己最近爱看什么…");
    const r = await call("memory_action", "taste_think");
    await loadMemory(); renderMemory();
    if (r) toast(`想好了${r.cost ? `，花了 ¥${r.cost}` : ""}`);
  },
  "taste-reset": async (el) => {
    const ok = await dialog({ title: "重新了解主人的口味？", html: `<p>她对 ${esc(el.dataset.name)} 口味的了解会清空，以后重新慢慢学。</p>`, ok: "清空", cancel: "算了" });
    if (!ok) return;
    await call("memory_action", "reset_taste", el.dataset.name); await loadMemory(); renderMemory(); toast("清空了，她会重新慢慢了解");
  },
  "tool-start": async (el) => {
    const box = $(el.dataset.kind === "video" ? "#tool-video-url" : "#tool-text-url");
    const text = box.value.trim();
    if (!text) { toast("先粘贴视频地址"); box.focus(); return; }
    const opts = toolOpts();
    await call("tools_settings", opts);
    const jobs = await call("tools_start", el.dataset.kind, text, opts);
    if (!jobs) return;
    box.value = "";
    toast(jobs.length > 1 ? `开始了 ${jobs.length} 个任务` : "开始了");
    S.tools = await call("tools_info"); renderTools(); pollTools();
  },
  "tool-rules": async () => {
    const rules = (S.tools && S.tools.rewrite_rules) || "";
    await dialog({ title: "改写规则", html: `<div class="md" style="white-space:pre-wrap;line-height:1.75">${esc(rules)}</div>
      <p class="hint" style="margin:8px 0 0">改完以后软件还会自己检查一遍：字数不到原文的 70% 或者比原文还长、有连着 13 个字以上和原文一模一样的地方，就把问题告诉大模型重改一次；检查结果会写在导出的文本里。</p>`, ok: "知道了", cancel: "", wide: true });
  },
  "tool-cancel": async (el) => {
    if (el.dataset.stop && !(await dialog({ title: "终止这次任务？", html: "<p style=\"margin:0\">终止以后这次任务直接结束，不再操作剪映（已经生成的草稿留着）。</p>", ok: "终止", cancel: "先不" }))) return;
    await call("tools_cancel", el.dataset.id); const r = await call("tools_jobs"); if (r) { S.tools.jobs = r.jobs; renderTools(); toolEvents(r.events); }
  },
  "tool-pause": async (el) => { if (await call("tools_pause", el.dataset.id)) toast("暂停了：她不再操作你的电脑，点“继续”再接着做"); const r = await call("tools_jobs"); if (r) { S.tools.jobs = r.jobs; renderTools(); } },
  "tool-resume": async (el) => { if (await call("tools_resume", el.dataset.id)) toast("继续：你手离开键盘鼠标 3 秒她就接着做"); const r = await call("tools_jobs"); if (r) { S.tools.jobs = r.jobs; renderTools(); } },
  "tool-open": async (el) => { await call("tools_open", el.dataset.path || "", true); },
  "tool-pick": async (el) => { const s = await call("tools_pick", el.dataset.what); if (s) { S.tools.settings = s; S.jy = await call("jianying_info"); renderTools(); } },
  "cut-pick": async (el) => { const r = await call("tools_pick", el.dataset.what); if (r && r.picked && r.picked.length) { S.cutPicked = r.picked; renderTools(); } },
  "cut-clear": () => { S.cutPicked = []; renderTools(); },
  "cut-start": async () => {
    const picked = S.cutPicked || [];
    if (!picked.length) { toast("先选要剪的视频或者素材文件夹"); return; }
    const opts = { how: ($("#cut-how").value || "").trim(), tighten: $("#cut-tight").checked, subtitles: $("#cut-subs").checked, seconds: Number($("#cut-sec").value) || 0 };
    await call("tools_settings", { cut_seconds: opts.seconds });
    const jobs = await call("tools_start", "cut", picked.join("\n"), opts);
    if (jobs) { toast("开始剪了：剪好会在剪映里出现一个“她剪的……”草稿"); S.tools = await call("tools_info"); renderTools(); pollTools(); }
  },
  "vo-start": async () => {
    const url = ($("#vo-url").value || "").trim();
    if (!url) { toast("先粘贴视频地址"); return; }
    const cfg = { jy_voice: $("#vo-voice").value.trim(), jy_speed: Number($("#vo-speed").value) || 1, jy_volume: Number($("#vo-vol").value) || 100 };
    await call("tools_settings", cfg);
    const jobs = await call("tools_start", "voiceover", url, { voice: cfg.jy_voice, speed: cfg.jy_speed, volume: cfg.jy_volume, rewrite: $("#vo-rw").checked });
    if (jobs) { toast("开始了：一会儿要操作剪映。你用电脑时她会停下，你 10 秒不动她接着做"); S.tools = await call("tools_info"); renderTools(); pollTools(); }
  },
  "tool-nocookies": async () => { S.tools.settings = await call("tools_settings", { cookies: "" }); renderTools(); },
  "tool-save": async () => { const s = await call("tools_settings", { ...toolOpts(), proxy: $("#tool-proxy").value.trim() }); if (s) { S.tools.settings = s; renderTools(); toast("保存好了"); } },
  "tool-setup": async (el) => { await call("tools_setup", el.dataset.what); S.tools = await call("tools_info"); renderTools(); pollTools(); },
  "mem-del": async (el) => { await call("memory_action", "delete", Number(el.dataset.id)); await loadMemory(); renderMemory(); toast("这条记忆删掉了"); },
  "mem-diary-del": async (el) => {
    if (!(await dialog({ title: "删掉这篇日记？", body: "删掉以后她就不记得这一天写过什么了。", ok: "删除", cancel: "先留着" }))) return;
    await call("memory_action", "delete_diary", Number(el.dataset.id)); await loadMemory(); renderMemory();
  },
  "mem-card": async (el) => { toast("正在整理印象…"); await call("memory_action", "refresh_card", el.dataset.name); await loadMemory(); renderMemory(); },
  "mem-forget": async (el) => {
    const name = el.dataset.name;
    if (!(await dialog({ title: `忘掉 ${name}？`, body: "她对 TA 的印象卡、和 TA 的私信聊天记录、和 TA 有关的记忆都会删掉，恢复不了。以后 TA 再来私信，她会当成第一次认识。", ok: "忘掉", cancel: "先留着" }))) return;
    await call("memory_action", "forget_person", name); await loadMemory(); renderMemory(); toast("已经忘掉 " + name);
  },
  "mem-note": async () => {
    const v = $("#mem-note").value.trim();
    if (!v) return toast("先写点内容", true);
    await call("memory_action", "add_note", "", v); await loadMemory(); renderMemory(); toast("她记住了");
  },
  "save-rules": async () => {
    const res = await call("save_rules", collectRules());
    if (S.friends) await call("save_friends", friendChoices());
    S.rules = await call("get_rules"); S.friends = await call("get_friends"); renderRules(); refresh();
    const no = (res && res.owners_refused) || [];
    if (no.length) toast(`规则已保存；${no.join("、")} 不是互关好友，没有设为主人`, true); else toast("规则已保存");
  },

  "goto-draft": async (el) => { S.selDraft = Number(el.dataset.id); await showPage("drafts"); },
  "fr-open": () => { S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs(); S.frOpen = !S.frOpen; renderRules(); },
  "fr-fetch": async () => {
    if (S.frLoading) return;
    const before = (S.friends && S.friends.fetch && S.friends.fetch.at) || "";
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs();
    if (S.friends) await call("save_friends", friendChoices());  // 先存好你已经勾选的
    await call("fetch_friends");
    S.frLoading = true; renderRules();
    toast("她去你的抖音主页读互关好友了，读完会自动刷新");
    const t0 = Date.now();
    const poll = async () => {
      let f = null;
      try { f = await call("get_friends"); } catch (e) { /* 已经提示 */ }
      const done = f && ((f.fetch && f.fetch.at) || "") !== before;
      if (!done && Date.now() - t0 < 180000) { setTimeout(poll, 2000); return; }
      S.frLoading = false;
      if (f) S.friends = f;
      if (S.page !== "rules") return;
      S.rules = { ...S.rules, ...collectRules() };
      S.frOpen = true; renderRules();
      if (!done) toast("还没读完，可能浏览器在忙，稍后再点一次试试", true);
      else if (f.fetch.error) toast(f.fetch.error, true);
      else toast(`读好啦：互关好友 ${f.fetch.count || 0} 人`);
    };
    setTimeout(poll, 2000);
  },
  "fr-add": async () => {
    const v = $("#fr-new").value.trim();
    if (!v) return toast("先输入好友的抖音昵称", true);
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs();
    await call("save_friends", friendChoices()); await call("add_friend", v);
    S.friends = await call("get_friends"); S.frOpen = true; renderRules(); toast("已添加");
  },

  "draft-sel": async (el) => { S.selDraft = Number(el.dataset.id); S.draft = await call("get_draft", S.selDraft); renderDrafts(); },
  "d-new": async () => { S.selDraft = await call("new_draft"); await loadDrafts(); renderDrafts(); },
  "d-now": async () => { await call("draft_now"); toast("她在构思了，写好会提醒你～"); setTimeout(async () => { if (S.page === "drafts") { await loadDrafts(); renderDrafts(); } }, 15000); },
  "d-save": async () => { await call("save_draft", S.selDraft, collectDraft()); await loadDrafts(); renderDrafts(); toast("草稿已保存"); },
  "d-cards": async (el) => {
    // 按正文输入框里现在的全部内容重新分卡片
    const data = collectDraft(); delete data.cards;
    el.disabled = true; el.textContent = "正在按正文画卡片…";
    try { await call("save_draft", S.selDraft, data); await call("draft_cards", S.selDraft, true); toast("按正文重新做好文字卡片啦"); } catch (e) { /* 已经提示 */ }
    await loadDrafts(); renderDrafts();
  },
  "d-cards-custom": async (el) => {
    el.disabled = true; el.textContent = "正在画卡片…";
    try { await call("save_draft", S.selDraft, collectDraft()); await call("draft_cards", S.selDraft, false); toast("按你写的重画好啦"); } catch (e) { /* 已经提示 */ }
    await loadDrafts(); renderDrafts();
  },
  "d-voice": async (el) => {
    await call("save_draft", S.selDraft, collectDraft());
    el.disabled = true; el.textContent = "正在配音、合成视频，可能要半分钟…";
    try { await call("draft_voice", S.selDraft); toast("配好音啦，点视频可以播放"); } catch (e) { /* 已经提示 */ }
    await loadDrafts(); renderDrafts();
  },
  "d-form": async (el) => {
    const form = el.dataset.form;
    if (form === (S.draft || {}).form) return;
    const made = ((S.draft || {}).media || []).some((m) => ["card", "voice", "voicecard"].includes(m.source));
    if (made && !(await dialog({ title: `换成“${FORM_NAME[form]}”？`, body: "现在这种形式自动生成的图片和配音会去掉（你从电脑上添加的不动），再按新的形式重新做。", ok: "换", cancel: "不换" }))) return;
    await call("save_draft", S.selDraft, collectDraft());
    toast(form === "voice" ? "正在画图、配音，可能要半分钟…" : "正在换作品形式…");
    try {
      const r = await call("draft_set_form", S.selDraft, form);
      toast(form === "voice" ? (r.voiced ? "图片和配音都做好啦" : "图片做好了（还没配音）") : form === "cards" ? "文字卡片做好啦" : "已换成只用你上传的图片 / 视频");
    } catch (e) { /* 已经提示 */ }
    await loadDrafts(); renderDrafts();
  },
  "d-voice-play": () => {
    const items = previewItems(S.draft || {});
    const at = items.findIndex((x) => x.type === "audio");
    if (at < 0) return toast("这个作品还没有配音", true);
    lightbox(items, at);
  },
  "d-view": (el) => {
    const items = previewItems(S.draft || {});
    lightbox(items, Math.max(0, items.findIndex((x) => x.name === el.dataset.name && x.type !== "audio")));
  },
  "d-view-all": () => lightbox(previewItems(S.draft || {}), 0),
  "d-remove": async () => {
    const ok = await dialog({ title: "删除这条作品记录？", body: "它的文案、文字卡片、AI 配图和配音都会一起删掉，恢复不了。你从电脑上添加的图片 / 视频原文件不会动。", ok: "删除", cancel: "先留着" });
    if (!ok) return;
    await call("delete_draft", S.selDraft); S.selDraft = null; await loadDrafts(); renderDrafts(); toast("已删除");
  },
  "sticker-sheet": async (el) => {
    el.disabled = true;
    try { const r = await call("sticker_preview"); $("#sticker-box").innerHTML = `<img src="${r.image}" alt="她的表情包预览" style="max-width:100%;border-radius:12px">`; } finally { el.disabled = false; }
  },
  "sticker-one": async (el) => {
    el.disabled = true;
    try { const r = await call("sticker_preview", $("#st-mood").value, $("#st-text").value.trim()); $("#sticker-box").innerHTML = `<img src="${r.image}" alt="表情包" style="width:240px;border-radius:12px">`; } finally { el.disabled = false; }
  },
  "voice-test": async (el) => {
    el.disabled = true; el.textContent = "正在合成…";
    try { const r = await call("voice_test", $("#v-say").value.trim(), collectVoice()); $("#voice-box").innerHTML = `<audio controls autoplay src="${r.audio}" style="width:100%"></audio>`; } catch (e) { /* 已经提示 */ }
    el.disabled = false; el.textContent = "试听";
  },
  "voice-key": async () => {
    const key = $("#v-key").value.trim();
    if (!key) { toast("先把 Key 粘贴进来", true); return; }
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs();
    const r = await call("voice_save_key", key);
    S.rules.voice_has_key = r.has_key; S.rules.voice_ready = r.has_key && !!S.rules.voice_name;
    renderRules(); toast("Key 保存好了（已加密）");
  },
  "voice-key-clear": async () => {
    S.rules = { ...S.rules, ...collectRules() }; keepFriendInputs();
    await call("voice_save_key", ""); S.rules.voice_has_key = false; S.rules.voice_ready = false;
    renderRules(); toast("Key 清掉了");
  },
  "voice-list": async (el) => {
    el.disabled = true;
    try {
      const r = await call("voice_list", el.dataset.kind, collectVoice());
      $("#voice-list-box").innerHTML = r.voices.length
        ? `<div class="voice-list">${r.voices.map((v) => `<button type="button" class="btn btn-sm" data-act="voice-pick" data-id="${esc(v.id)}" title="${esc(v.desc || "")}">${esc(v.name)}<span class="hint" style="margin:0 0 0 6px">${esc(v.id)}</span></button>`).join("")}</div><span class="hint">点一个就填到上面；填好后可以试听，再点右上角“保存”。</span>`
        : `<span class="hint">${el.dataset.kind === "personal" ? "你的账号里还没有自己的音色：到 BreezeBlue 控制台里设计一个，或者先用官方音色。" : "没读到官方音色。"}</span>`;
    } catch (e) { /* 已经提示 */ }
    el.disabled = false;
  },
  "voice-pick": (el) => { $("#v-name").value = el.dataset.id; toast("填好了，可以点“试听”听听看"); },
  "d-ai": async (el) => {
    const prompt = $("#d-prompt").value.trim();
    await call("save_draft", S.selDraft, collectDraft());
    el.disabled = true; el.textContent = "正在生成，可能要几十秒…";
    try { await call("draft_ai_image", S.selDraft, prompt); toast("配图生成好啦"); } catch (e) { /* 已经提示 */ }
    await loadDrafts(); renderDrafts();
  },
  "d-bg": async (el) => {
    await call("save_draft", S.selDraft, collectDraft());
    toast("正在按新背景重画卡片…");
    await call("draft_set_bg", S.selDraft, el.dataset.name, $("#d-panel") ? $("#d-panel").checked : null);
    await loadDrafts(); renderDrafts();
  },
  "d-bg-up": async () => {
    await call("save_draft", S.selDraft, collectDraft());
    const names = await call("card_bg_upload", S.selDraft);
    if (names && names.length) toast(`加了 ${names.length} 张背景，已经换上`);
    await loadDrafts(); renderDrafts();
  },
  "d-bg-del": async (el) => {
    const ok = await dialog({ title: "从背景图库删掉这张图？", body: "已经画好的卡片不受影响。", ok: "删掉", cancel: "算了" });
    if (!ok) return;
    await call("card_bg_delete", el.dataset.name); await loadDrafts(); renderDrafts();
  },
  "d-bg-default": async (el) => {
    await call("card_bg_set_default", el.dataset.name, $("#d-panel") ? $("#d-panel").checked : true);
    toast("好的，以后她写的作品都用这个背景"); await loadDrafts(); renderDrafts();
  },
  "d-files": async () => {
    await call("save_draft", S.selDraft, collectDraft());
    const n = await call("draft_add_files", S.selDraft);
    await loadDrafts(); renderDrafts(); if (n) toast(`加了 ${n} 个文件`);
  },
  "d-del": async (el) => { await call("save_draft", S.selDraft, collectDraft()); await call("draft_remove_media", S.selDraft, el.dataset.name); await loadDrafts(); renderDrafts(); },
  "d-move": async (el) => {
    const names = S.draft.media.map((m) => m.name);
    const i = names.indexOf(el.dataset.name); const j = i + Number(el.dataset.dir);
    if (i < 0 || j < 0 || j >= names.length) return;
    [names[i], names[j]] = [names[j], names[i]];
    await call("save_draft", S.selDraft, { ...collectDraft(), order: names }); await loadDrafts(); renderDrafts();
  },
  "d-publish": async () => {
    await call("save_draft", S.selDraft, collectDraft());
    const ok = await dialog({ title: "确认发布这个作品？", body: "会用她的抖音账号发布，并自动勾选“内容由AI生成”声明。发布过程中浏览器在后台操作，不会打扰你。", ok: "确认发布", cancel: "再看看" });
    if (!ok) return;
    await call("publish_draft", S.selDraft); toast("开始发布啦"); await loadDrafts(); renderDrafts();
  },
  "d-discard": async () => {
    const ok = await dialog({ title: "不发这个作品了吗？", body: "她可能会有一点点失落哦。草稿会保留在列表里，标记为“不发了”；之后想清掉，可以点“删除这条记录”。", ok: "不发了", cancel: "再想想" });
    if (!ok) return;
    await call("discard_draft", S.selDraft); await loadDrafts(); renderDrafts();
  },

  "pet-save": async () => { await call("save_pet", collectPet()); S.pet = await call("get_pet"); renderPet(); toast("桌宠设置已保存"); },
  "pet-colors-reset": () => { $("#p-bb").value = "#FFE8F2"; $("#p-bd").value = "#FF8CB9"; $("#p-bt").value = "#B3245F"; updateBubblePreview(); },
  "pet-do": async (el) => { await call("pet_action", el.dataset.id); },
  "pet-preview": async (el) => { el.disabled = true; const url = await call("pet_preview", "current"); $("#pet-preview-box").innerHTML = `<img class="pet-grid" src="${url}" alt="动作预览">`; el.disabled = false; },

  theme: async (el) => { await call("set_theme", el.dataset.v); S.st.ui.theme = el.dataset.v; applyTheme(); renderSettings(); renderSide(); },
  "open-data": () => call("open_data_dir"),
  dump: async () => { await call("dump_page"); toast("已保存到 data\\debug"); },
  "browser-show": async () => { await call("browser_window", true); toast("浏览器窗口拿到前面了，看完点“藏回后台”"); },
  "browser-hide": async () => { await call("browser_window", false); toast("浏览器已经藏回后台"); },
};

document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  if (!el) return;
  const fn = ACT[el.dataset.act];
  if (!fn) return;
  if (el.tagName === "BUTTON") e.preventDefault();
  Promise.resolve(fn(el, e)).catch(() => {});
});

async function init() {
  await refresh();
  await showPage((IN_DSH && window.__aiwStartPage) || "dashboard");
  setInterval(refresh, 3000);
}

/* DeepSeek 设置页的标签页切到哪一页，这里就显示哪一页 */
/* 插件版：页面滚动后，吸顶的页面头下面出现一条细线 */
if (IN_DSH) {
  const main = document.getElementById("main");
  if (main) main.addEventListener("scroll", () => main.classList.toggle("aiw-scrolled", main.scrollTop > 4), { passive: true });
}
if (IN_DSH) window.__aiwShowPage = (page) => { if (PAGES.some(([k]) => k === page) && page !== S.page) showPage(page); };

if (window.pywebview && window.pywebview.api) init();
else window.addEventListener("pywebviewready", init);
}
// ↑↑↑ 生成的部分到这里 ↑↑↑

const PICKER_MS = 11 * 60 * 1000;        // 选文件 / 文件夹：等人慢慢选
const PANEL_CALL_MS = 150 * 1000;
// 要弹“选择文件”窗口的接口：在 DeepSeek 里由插件弹窗选好（窗口在最前面），再把选好的路径交给软件
const PICKERS = {
  tools_pick: (args) => {
    const what = String(args[0] || "dir");
    if (what === "cut_files") return { mode: "files", filter: "视频|*.mp4;*.mov;*.mkv;*.avi;*.flv;*.m4v;*.webm;*.wmv;*.ts|所有文件|*.*", title: "选要剪的视频（可以选好几个）" };
    if (what === "jy_exe") return { mode: "file", filter: "程序|*.exe|所有文件|*.*", title: "选剪映的程序 JianyingPro.exe" };
    if (what === "cookies") return { mode: "file", filter: "cookies 文件|*.txt", title: "选 cookies.txt" };
    return { mode: "folder", title: what === "jy_drafts" ? "选剪映草稿文件夹" : what === "material_dir" ? "选素材文件夹" : what === "jy_dir" ? "选剪映的安装文件夹" : "选文件夹" };
  },
  card_bg_upload: () => ({ mode: "files", filter: "图片|*.jpg;*.jpeg;*.png;*.webp;*.bmp", title: "选背景图（可以选好几张）" }),
  draft_add_files: () => ({ mode: "files", filter: "图片和视频|*.jpg;*.jpeg;*.png;*.webp;*.mp4;*.mov;*.m4v;*.webm", title: "选要加进作品的图片和视频" }),
};
const PICKER_ARG = { tools_pick: 1, card_bg_upload: 1, draft_add_files: 1 };   // 选好的路径放在第几个参数

let panelFont = null;                    // 卡通字体只取一次（约 1.5 MB）

async function pickPaths(api, spec) {
  let r = await api.invoke("pick_paths", spec, PICKER_MS);
  if (!r || r.ok === false) throw new Error((r && r.error) || "打不开选择窗口");
  let res = r.data || {};
  const until = Date.now() + PICKER_MS;
  while (res.pending && Date.now() < until) {
    await new Promise((ok) => setTimeout(ok, PICK_POLL_MS));
    const s = await api.snapshot();
    const pk = (s && s.pick) || {};
    if (pk.seq === res.seq && !pk.open) {
      if (pk.error) throw new Error(pk.error);
      res = { paths: pk.paths || (pk.dir ? [pk.dir] : []) };
    }
  }
  return res.pending ? [] : (res.paths || []);
}

// 界面调软件：返回软件原样的回话 { ok, data | error }（界面自己会提示出错）
function panelBridge(api, isClosed) {
  return async (name, args) => {
    if (isClosed()) return new Promise(() => {});     // 面板已经关了：不再回话
    try {
      if (PICKERS[name]) {
        const paths = await pickPaths(api, PICKERS[name](args));
        const full = args.slice(0, PICKER_ARG[name]);
        while (full.length < PICKER_ARG[name]) full.push(name === "tools_pick" ? "dir" : 0);
        full.push(paths);
        args = full;
      }
      const r = await api.call(name, args, PANEL_CALL_MS);
      return r && typeof r === "object" ? r : { ok: false, error: "软件没回话" };
    } catch (e) {
      return { ok: false, error: errText(e) };
    }
  };
}

function b64ToBuffer(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out.buffer;
}

async function loadPanelFont(api, win, doc) {
  try {
    if (typeof win.FontFace !== "function" || !doc.fonts) return;
    if (!panelFont) {
      const r = await api.invoke("panel_font", null, 60000);
      if (!r || r.ok === false || !r.data) return;
      panelFont = b64ToBuffer(String(r.data));
    }
    const face = new win.FontFace("ZCOOL KuaiLe", panelFont.slice(0));
    await face.load();
    doc.fonts.add(face);
  } catch (e) { /* 没有卡通字体就用系统字体，不影响使用 */ }
}

// ---------- 跟着 DeepSeek 的配色 ----------
// 插件版的页面不用桌面版的粉色 / 蓝白主题：把 DeepSeek 页面上的配色变量（--dsw-*）和字体原样抄进 iframe，
// 页面里的样式（主题 dsh）全用这些变量；DeepSeek 换浅色 / 深色时跟着重新抄一遍。
const DSW_VARS = [
  "--dsw-alias-bg-layer-1", "--dsw-alias-bg-module-platform", "--dsw-alias-interactive-bg-hover",
  "--dsw-alias-border-l2", "--dsw-alias-border-l3", "--dsw-alias-border-l4",
  "--dsw-alias-label-primary", "--dsw-alias-label-secondary", "--dsw-alias-label-tertiary", "--dsw-alias-label-primary-foreground",
  "--dsw-alias-button-primary-fill", "--dsw-alias-button-primary-hover", "--dsw-alias-brand-primary",
  "--dsw-alias-state-error-primary", "--dsw-alias-state-success-primary", "--dsw-alias-state-warning-primary",
  "--dsw-radius-sm", "--dsw-radius-md", "--dsw-radius-lg",
];

function luminance(color) {
  const m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(color || "");
  if (!m) return 1;
  return (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255;
}

// 从 DeepSeek 的页面读配色，写到 iframe 的根元素上
function copyTheme(frame, doc) {
  const hostWin = frame.ownerDocument && frame.ownerDocument.defaultView;
  const root = doc && doc.documentElement;
  if (!hostWin || !root) return;
  const cs = hostWin.getComputedStyle(frame.parentElement || frame);
  const names = new Set(DSW_VARS);
  for (let i = 0; i < cs.length; i += 1) if (String(cs[i]).startsWith("--dsw-")) names.add(cs[i]);
  names.forEach((n) => {
    const v = cs.getPropertyValue(n).trim();
    if (v) root.style.setProperty(n, v); else root.style.removeProperty(n);
  });
  if (cs.fontFamily) root.style.setProperty("--dsh-font", cs.fontFamily);
  // 深色模式：底色很暗时，提示色用半透明的底（浅色模式用默认的浅色底）
  const probe = frame.ownerDocument.createElement("span");
  probe.style.cssText = "position:absolute;visibility:hidden;color:var(--dsw-alias-bg-layer-1,#fff)";
  (frame.parentElement || frame.ownerDocument.body).appendChild(probe);
  const dark = luminance(hostWin.getComputedStyle(probe).color) < 0.4;
  probe.remove();
  root.style.setProperty("--dsh-scheme", dark ? "dark" : "light");
  frame.style.colorScheme = dark ? "dark" : "light";   // 和页面里的一致：iframe 才是透明的，透出 DeepSeek 的底色
  const tints = dark
    ? { "--dsh-ok-bg": "rgba(46,160,67,.18)", "--dsh-warn-bg": "rgba(210,153,34,.18)", "--dsh-bad-bg": "rgba(229,72,77,.18)" }
    : { "--dsh-ok-bg": "#E7F6EC", "--dsh-warn-bg": "#FDF3E1", "--dsh-bad-bg": "#FDECEC" };
  Object.keys(tints).forEach((k) => root.style.setProperty(k, tints[k]));
}

// DeepSeek 换主题（根元素 / body 的 class、style、data-* 变了，或者系统浅色 / 深色变了）：重新抄配色。返回取消监听的函数
function watchTheme(frame, doc) {
  const hostDoc = frame.ownerDocument;
  const hostWin = hostDoc && hostDoc.defaultView;
  if (!hostWin) return () => {};
  let pending = 0;
  const again = () => {
    hostWin.clearTimeout(pending);
    pending = hostWin.setTimeout(() => { try { copyTheme(frame, doc); } catch (e) { /* 设置页已经关了 */ } }, 50);
  };
  const obs = typeof hostWin.MutationObserver === "function" ? new hostWin.MutationObserver(again) : null;
  if (obs) {
    obs.observe(hostDoc.documentElement, { attributes: true });
    if (hostDoc.body) obs.observe(hostDoc.body, { attributes: true });
  }
  const mq = hostWin.matchMedia ? hostWin.matchMedia("(prefers-color-scheme: dark)") : null;
  if (mq && mq.addEventListener) mq.addEventListener("change", again);
  return () => {
    hostWin.clearTimeout(pending);
    if (obs) obs.disconnect();
    if (mq && mq.removeEventListener) mq.removeEventListener("change", again);
  };
}

// 把控制面板的页面装进 iframe（只有页面内容，没有左边的菜单栏：每个页面是设置里的一个标签页）。
// hooks：startPage 先显示哪一页；onPage(页面) 面板里自己跳了页（比如点了“去看看”）；onBadges({inbox, drafts}) 标签上的小红点数字。
// 返回 { showPage(页面), dispose }：dispose 在关掉设置页时停掉它所有的定时刷新
function mountPanel(frame, api, hooks) {
  hooks = hooks || {};
  let closed = false;
  const timers = new Set();
  const intervals = new Set();
  const T = {
    setTimeout: (fn, ms, ...a) => {
      const id = setTimeout(() => { timers.delete(id); if (!closed && typeof fn === "function") fn(...a); }, ms);
      timers.add(id);
      return id;
    },
    clearTimeout: (id) => { timers.delete(id); clearTimeout(id); },
    setInterval: (fn, ms, ...a) => {
      const id = setInterval(() => { if (!closed && typeof fn === "function") fn(...a); }, ms);
      intervals.add(id);
      return id;
    },
    clearInterval: (id) => { intervals.delete(id); clearInterval(id); },
  };
  const win = frame.contentWindow;
  const doc = frame.contentDocument;
  if (!win || !doc) return { dispose() {} };
  doc.open();
  doc.write(PANEL_DOC);
  doc.close();
  let unwatch = () => {};
  try {
    copyTheme(frame, doc);
    unwatch = watchTheme(frame, doc);
  } catch (e) { /* 读不到 DeepSeek 的配色：用和 DeepSeek 浅色界面一样的中性色 */ }
  const bridge = panelBridge(api, () => closed);
  win.pywebview = {
    api: new Proxy({}, { get: (_t, name) => (typeof name === "string" ? (...args) => bridge(name, args) : undefined) }),
  };
  win.__aiwStartPage = hooks.startPage || "dashboard";
  win.__aiwOnPage = (page) => { if (!closed && hooks.onPage) hooks.onPage(page); };
  win.__aiwOnBadges = (b) => { if (!closed && hooks.onBadges) hooks.onBadges(b); };
  try {
    runPanel(win, doc, T.setTimeout, T.setInterval, T.clearTimeout, T.clearInterval);
  } catch (e) {
    doc.body.textContent = "控制面板没打开：" + errText(e);
  }
  loadPanelFont(api, win, doc);
  return {
    showPage(page) {
      if (!closed && typeof win.__aiwShowPage === "function") win.__aiwShowPage(page);
    },
    dispose() {
      closed = true;
      unwatch();
      timers.forEach((id) => clearTimeout(id));
      intervals.forEach((id) => clearInterval(id));
      timers.clear();
      intervals.clear();
    },
  };
}

// 控制面板的页面（一个 iframe，切标签页时只换页面、不重新加载；切到“运行环境”时先藏起来）
function PagePanel(p) {
  const ref = useRef(null);
  const handle = useRef(null);
  const cb = useRef(p);
  cb.current = p;
  useEffect(() => {
    if (!ref.current) return undefined;
    handle.current = mountPanel(ref.current, p.api, {
      startPage: p.page,
      onPage: (page) => cb.current.onPage && cb.current.onPage(page),
      onBadges: (b) => cb.current.onBadges && cb.current.onBadges(b),
    });
    return () => { handle.current.dispose(); handle.current = null; };
  }, []);
  useEffect(() => {
    if (handle.current && !p.hidden) handle.current.showPage(p.page);
  }, [p.page, p.hidden]);
  return h("iframe", { ref, className: "aiwd-frame", title: TITLE + " · " + (PAGE_LABEL[p.page] || ""), hidden: p.hidden || undefined });
}

// ---------- 整页 ----------

// 标签页：控制面板左边菜单栏的每一项各是一个标签页（和单独窗口里的页面一样），最后是插件自己的“运行环境”
const PAGE_TABS = [
  ["dashboard", "仪表盘"], ["history", "历史记录"], ["inbox", "消息中心"], ["memory", "记忆"], ["drafts", "作品"],
  ["persona", "人设"], ["pet", "桌宠"], ["models", "模型与 API Key"], ["rules", "规则与预算"], ["tools", "其他功能"], ["settings", "设置"],
];
const TABS = PAGE_TABS.concat([["env", "运行环境"]]);
// 标签分三组，中间用细竖线隔开：她在做什么（看数据）｜她是怎样的、怎么做（改设置）｜插件自己
const TAB_GROUP_START = new Set(["persona", "env"]);
const PAGE_LABEL = Object.fromEntries(PAGE_TABS);

// 标签栏：一行放不下时左右滑动（滚轮也能横着滑），两头渐隐提示还有；切到的标签自动滚进视野
function TabBar(p) {
  const wrap = useRef(null);
  const bar = useRef(null);
  const [fade, setFade] = useState({ l: false, r: false });
  const measure = () => {
    const el = bar.current;
    if (!el) return;
    const l = el.scrollLeft > 2;
    const r = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
    setFade((f) => (f.l === l && f.r === r ? f : { l, r }));
  };
  useEffect(() => {
    const el = bar.current;
    if (!el) return undefined;
    measure();
    const onWheel = (e) => {
      if (el.scrollWidth <= el.clientWidth || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
      e.preventDefault();
      el.scrollLeft += e.deltaY;
    };
    const win = el.ownerDocument && el.ownerDocument.defaultView;
    el.addEventListener("scroll", measure, { passive: true });
    el.addEventListener("wheel", onWheel, { passive: false });
    if (win) win.addEventListener("resize", measure);
    return () => {
      el.removeEventListener("scroll", measure);
      el.removeEventListener("wheel", onWheel);
      if (win) win.removeEventListener("resize", measure);
    };
  }, []);
  useEffect(() => {
    const el = bar.current;
    const on = el && el.querySelector && el.querySelector("[data-active=true]");
    if (on && on.scrollIntoView) on.scrollIntoView({ block: "nearest", inline: "nearest" });
    measure();
  }, [p.tab]);
  const items = [];
  TABS.forEach((t) => {
    if (TAB_GROUP_START.has(t[0])) items.push(h("span", { key: "sep-" + t[0], className: "aiwd-tab-sep", "aria-hidden": "true" }));
    items.push(h("button", {
      key: t[0], type: "button", role: "tab", className: "aiwd-tab",
      "aria-selected": p.tab === t[0], "data-active": p.tab === t[0] ? "true" : undefined,
      onClick: () => p.onTab(t[0]),
    }, t[1], p.badges[t[0]] ? h("span", { className: "aiwd-badge" }, String(p.badges[t[0]])) : null));
  });
  return h("div", { ref: wrap, className: "aiwd-tabs-wrap", "data-fade-l": fade.l ? "true" : undefined, "data-fade-r": fade.r ? "true" : undefined },
    h("div", { ref: bar, className: "aiwd-tabs", role: "tablist", "aria-label": TITLE }, items));
}

// 软件还没跑起来时，页面标签页上显示的：在准备运行环境 / 在搬数据 / 软件没开 / 正在启动
function EngineGate(p) {
  const snap = p.snap;
  const setup = snap.setup || {};
  const mv = snap.move || {};
  if (mv.state === "working") {
    return h("div", { className: "aiwd-card" },
      h("h3", null, "正在搬她的数据"),
      h("p", { className: "aiwd-hint" }, mv.text || ""),
      h(Bar, { pct: typeof mv.percent === "number" ? mv.percent : 100 }));
  }
  if (setup.state !== "ready") return h(SetupCard, { setup, act: p.act, busy: p.busy, goEnv: p.goEnv });
  if (!snap.engine || !snap.engine.running) {
    return h("div", { className: "aiwd-card" },
      h("h3", null, "软件没在运行"),
      h("p", { className: "aiwd-hint" }, snap.engine && snap.engine.lastExit ? "上次退出：" + snap.engine.lastExit : "可能刚刚被关掉了。"),
      h("div", { className: "aiwd-actions" }, h(Button, { kind: "primary", small: true, disabled: p.busy, onClick: () => p.act("restart_engine", null, "正在启动") }, "启动软件")));
  }
  return h("div", { className: "aiwd-card" },
    h("h3", null, "软件正在启动…"),
    h("p", { className: "aiwd-hint" }, snap.error || "过几秒她的数据就会出现在这里。"));
}

function makeSection(api) {
  return function DouyinHelperSection() {
    const [tab, setTab] = useState("dashboard");
    const [page, setPage] = useState("dashboard");      // 面板现在显示的页面（切到“运行环境”时还记着）
    const [badges, setBadges] = useState({});
    const [snap, setSnap] = useState(null);
    const [loadErr, setLoadErr] = useState("");
    const [busy, setBusy] = useState("");
    const [note, setNote] = useState(null);
    const [tick, setTick] = useState(0);
    const noteTimer = useRef(null);
    const tabRef = useRef(tab);
    tabRef.current = tab;

    useEffect(() => {
      let alive = true;
      let timer = null;
      let wait = POLL_MS;
      const load = async () => {
        try {
          const s = await api.snapshot();
          if (alive) { setSnap(s); setLoadErr(""); }
          const ready = !!(s && s.engine && s.engine.running && s.state);
          wait = s && s.move && s.move.state === "working" ? POLL_FAST_MS : ready && tabRef.current !== "env" ? POLL_PANEL_MS : POLL_MS;
        } catch (e) {
          if (alive) setLoadErr(errText(e));
        }
        if (alive) timer = setTimeout(load, wait);
      };
      load();
      return () => { alive = false; clearTimeout(timer); };
    }, [tick]);

    useEffect(() => () => clearTimeout(noteTimer.current), []);

    const flash = (kind, text) => {
      setNote({ kind, text });
      clearTimeout(noteTimer.current);
      noteTimer.current = setTimeout(() => setNote(null), kind === "err" ? 8000 : 3500);
    };

    // 点按钮：成功返回软件给的数据；失败显示原因并返回 undefined
    const act = async (action, payload, okText) => {
      setBusy(action);
      try {
        const r = await api.invoke(action, payload);
        if (r && r.ok === false) throw new Error(r.error || "没做成");
        if (okText) flash("ok", okText);
        setTick((t) => t + 1);
        return r ? (r.data === undefined ? true : r.data) : true;
      } catch (e) {
        flash("err", errText(e));
        return undefined;
      } finally {
        setBusy("");
      }
    };

    const moving = !!(snap && snap.move && snap.move.state === "working");
    const ready = !!(snap && snap.engine && snap.engine.running && snap.state) && !moving;
    const goEnv = () => setTab("env");
    const onTab = (k) => {
      setTab(k);
      if (k !== "env") setPage(k);
    };
    const onPanelPage = (k) => {                       // 面板里自己跳了页（“去看看”“去配置”……）：标签跟着走
      if (!PAGE_LABEL[k]) return;
      setPage(k);
      if (tabRef.current !== "env") setTab(k);
    };
    const onEnv = tab === "env";
    let body;
    if (!snap) body = loadErr ? h("div", { className: "aiwd-warn" }, h("span", null, loadErr)) : h("p", { className: "aiwd-hint" }, "正在读取…");
    else body = h(React.Fragment, null,
      onEnv ? h("div", { className: "aiwd-env" }, h(Env, { snap, api, act, busy: !!busy, refresh: () => setTick((t) => t + 1) }))
        : h(UpdateBanner, { snap, goEnv }),
      ready ? h(PagePanel, { api, page, hidden: onEnv, onPage: onPanelPage, onBadges: setBadges })
        : onEnv ? null : h(EngineGate, { snap, act, busy: !!busy, goEnv }));

    return h("div", { className: "aiwd" },
      h("h2", null, TITLE),
      h("p", { className: "aiwd-intro" }, "刷抖音的她：她在做什么、消息、记忆、作品和所有设置都在下面的标签页里，直接在这里看、直接在这里改。"),
      h(TabBar, { tab, onTab, badges }),
      note ? h("div", { className: "aiwd-note", "data-kind": note.kind, role: "status" }, note.text) : null,
      snap && loadErr ? h("div", { className: "aiwd-warn" }, h("span", null, "刷新失败：" + loadErr)) : null,
      h("div", { className: "aiwd-panel" }, body),
      h("p", { className: "aiwd-author" }, "AI也要刷抖音" + (snap && snap.version ? " · 插件版本 " + snap.version : "") + " · 作者：" + AUTHOR + " · 桌宠美术设计 " + ART));
  };
}

// 设置左边栏的小图标：一块屏幕里一个播放键（自己画的通用图形，不是谁的商标）
function SectionIcon(p) {
  const size = (p && p.size) || 16;
  return h("svg", { width: size, height: size, viewBox: "0 0 16 16", fill: "none", "aria-hidden": "true" },
    h("rect", { x: 1.75, y: 2.25, width: 12.5, height: 9.5, rx: 2.25, stroke: "currentColor", strokeWidth: 1.3 }),
    h("path", { d: "M6.6 5.1v3.8L9.8 7 6.6 5.1Z", fill: "currentColor" }),
    h("path", { d: "M5.5 13.75h5", stroke: "currentColor", strokeWidth: 1.3, strokeLinecap: "round" }));
}

const inject = ["slots", "connection"];

function apply(ctx) {
  ensureStyle();
  const api = makeApi(ctx);
  const Section = makeSection(api);
  ctx.slots.inject("settings.section", () => ctx.slots.register({
    name: "settings.section",
    id: SECTION_ID,
    order: 90,
    label: () => TITLE,
  }, Section));
  ctx.slots.inject("settings.section.icon", () => ctx.slots.register({
    name: "settings.section.icon",
    id: SECTION_ID,
    label: () => TITLE,
  }, SectionIcon));
}

exports.apply=apply;exports.inject=inject;exports.__test={makeApi,makeSection,EngineGate,PagePanel, PAGE_TABS,mountPanel,panelBridge,PICKERS,Env,DataCard,UpdateCard,UpdateBanner,failText,SetupCard,SectionIcon,remoteMessage};return module.exports}});
