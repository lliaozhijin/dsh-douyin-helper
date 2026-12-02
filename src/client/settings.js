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

/*@@AIW_PANEL@@*/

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
