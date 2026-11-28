window.__ModuleLoader__.load({id:`dsh-douyin-helper`,factory:require=>{var module={exports:{}};var exports=module.exports;Object.defineProperty(exports,Symbol.toStringTag,{value:`Module`});
// AI也要刷抖音 —— DeepSeek Harness 设置页里的“AI也要刷抖音”分页（浏览器半边）。
// 手写成 DeepSeek 模块加载器要的“惰性 CJS 工厂”格式：这个文件只登记工厂，第一次用到才运行。
// 数据都经 DeepSeek 自己的连接（ctx.connection）向插件的宿主半边要：douyinHelper/snapshot、douyinHelper/invoke。
"use strict";
const React = require("react");
const h = React.createElement;
const { useState, useEffect, useCallback, useRef } = React;

const NS = "douyinHelper";
const PKG_NAME = "dsh-douyin-helper";   // 和 package.json 的 name 一样（snapshot 里有就用 snapshot 的）
const SECTION_ID = "douyin-helper";
const TITLE = "AI也要刷抖音";
const POLL_MS = 3000;
const POLL_FAST_MS = 800;           // 搬数据时刷新快一点
const PICK_MS = 10 * 60 * 1000;     // “选择文件夹”窗口最多等 10 分钟
const PICK_POLL_MS = 700;

const CSS = `
.aiwd{max-width:760px;color:var(--dsw-alias-label-primary);display:flex;flex-direction:column;gap:12px;font-size:13px;line-height:1.5}
.aiwd h2{margin:0;font-size:18px;font-weight:600;line-height:26px}
.aiwd h3{margin:0;font-size:14px;font-weight:500;line-height:20px}
.aiwd-intro{margin:0;color:var(--dsw-alias-label-tertiary)}
.aiwd-tabs{border-bottom:.5px solid var(--dsw-alias-border-l2);display:flex;gap:22px;align-items:flex-end;margin-top:2px}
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

function Switch(p) {
  return h("button", {
    type: "button",
    role: "switch",
    className: "aiwd-switch",
    "aria-checked": p.checked ? "true" : "false",
    "aria-label": p.label,
    disabled: !!p.disabled,
    onClick: () => p.onChange(!p.checked),
  }, h("i", null));
}

function Row(p) {
  return h("div", { className: "aiwd-row" },
    h("div", { className: "aiwd-row-text" },
      h("span", { className: "aiwd-row-label" }, p.label),
      p.hint ? h("p", { className: "aiwd-hint" }, p.hint) : null),
    h("div", { className: "aiwd-pair" }, p.children));
}

function Bar(p) {
  const pct = Math.max(0, Math.min(100, Number(p.pct) || 0));
  return h("div", { className: "aiwd-bar" }, h("i", { style: { width: pct + "%" } }));
}

function hhmm(ts) {
  const m = /(\d{2}):(\d{2})/.exec(String(ts || ""));
  return m ? m[1] + ":" + m[2] : "";
}

function fmtNum(v) {
  const n = Number(v) || 0;
  return Number.isInteger(n) ? String(n) : n.toFixed(2);
}

// ---------- 仪表盘 ----------

const USAGE_KEYS = ["videos", "likes", "comments", "replies_dm", "comment_replies", "collects", "publishes", "cost"];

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

function Dashboard(p) {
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
  const st = snap.state;
  if (!st) {
    return h("div", { className: "aiwd-card" },
      h("h3", null, "软件正在启动…"),
      h("p", { className: "aiwd-hint" }, snap.error || "过几秒这里就会显示她在做什么。"));
  }
  const agent = st.agent || {};
  const persona = st.persona || {};
  const mood = st.mood || {};
  const growth = st.growth || {};
  const counts = st.counts || {};
  const usage = (st.usage || []).filter((u) => USAGE_KEYS.indexOf(u.key) >= 0);
  const events = (st.events && st.events.items) || [];
  const wishes = st.wishes || [];
  const running = !!agent.running;
  const sub = [agent.label, agent.current || agent.detail].filter(Boolean).join(" · ");
  return h(React.Fragment, null,
    h("div", { className: "aiwd-card" },
      h("div", { className: "aiwd-head" },
        h("div", { className: "aiwd-who" },
          persona.avatar_url ? h("img", { className: "aiwd-avatar", src: persona.avatar_url, alt: "" }) : null,
          h("div", { style: { minWidth: 0 } },
            h("div", { className: "aiwd-name" }, persona.name || TITLE),
            h("div", { className: "aiwd-sub" }, sub || "还没开始"))),
        h("div", { className: "aiwd-actions" },
          mood.label ? h("span", { className: "aiwd-pill" }, (mood.emoji || "") + " " + mood.label) : null,
          growth.level ? h("span", { className: "aiwd-pill" }, "Lv." + growth.level + " " + (growth.stage_name || "")) : null,
          h("span", { className: "aiwd-pill" }, h("i", { className: "aiwd-dot", "data-on": running }), running ? "在刷抖音" : "休息中"))),
      !st.models_ready ? h("div", { className: "aiwd-warn" },
        h("span", null, "还没配置模型：先在完整控制面板的“模型与 API Key”里填好，她才能开始思考。"),
        h(Button, { small: true, onClick: () => p.act("open_panel", ["models"]) }, "去配置")) : null,
      agent.alert ? h("div", { className: "aiwd-warn" },
        h("span", null, typeof agent.alert === "string" ? agent.alert : (agent.alert.text || agent.alert.title || "有事需要你处理")),
        h(Button, { small: true, onClick: () => p.act("dismiss_alert") }, "知道了")) : null,
      h("div", { className: "aiwd-actions" },
        running
          ? h(Button, { kind: "primary", small: true, disabled: p.busy, onClick: () => p.act("pause_agent", null, "让她歇一会儿") }, "暂停")
          : h(Button, { kind: "primary", small: true, disabled: p.busy || !st.models_ready, onClick: () => p.act("start_agent", null, "开始刷抖音（先回私信和评论）") }, "开始刷抖音"),
        agent.logged_in === false ? h(Button, { small: true, onClick: () => p.act("douyin_login", null, "登录窗口打开了，用抖音扫码") }, "登录抖音") : null,
        h(Button, { small: true, onClick: () => p.act("check_inbox_now", null, "去看私信了") }, "现在看私信"),
        h(Button, { small: true, onClick: () => p.act("browser_window", [!!agent.browser_hidden], agent.browser_hidden ? "浏览器显示出来了" : "浏览器藏起来了") },
          agent.browser_hidden ? "显示她的浏览器" : "藏起浏览器"),
        h(Button, { small: true, onClick: () => p.act("open_panel", ["dashboard"]) }, "打开完整控制面板"))),
    usage.length ? h("div", { className: "aiwd-card" },
      h("h3", null, "今天"),
      h("div", { className: "aiwd-grid" }, usage.map((u) => h("div", { className: "aiwd-stat", key: u.key },
        h("span", { className: "aiwd-hint" }, u.label),
        h("span", { className: "aiwd-stat-num" }, (u.key === "cost" ? "¥" : "") + fmtNum(u.used) + (u.unlimited || !u.limit ? "" : " / " + fmtNum(u.limit))),
        u.unlimited || !u.limit ? null : h(Bar, { pct: u.pct }))))) : null,
    counts.pending_count || wishes.length ? h("div", { className: "aiwd-card" },
      counts.pending_count ? h("div", { className: "aiwd-head" },
        h("span", null, "有 " + counts.pending_count + " 条消息等你处理"),
        h(Button, { small: true, onClick: () => p.act("open_panel", ["inbox"]) }, "去处理")) : null,
      wishes.length ? h("div", { className: "aiwd-head" },
        h("span", null, "她写好了 " + wishes.length + " 个作品草稿，等你确认才会发"),
        h(Button, { small: true, onClick: () => p.act("open_panel", ["drafts"]) }, "去看看")) : null) : null,
    h("div", { className: "aiwd-card" },
      h("h3", null, "她刚刚在做什么"),
      events.length
        ? h("ul", { className: "aiwd-events" }, events.map((e) => h("li", { key: e.id || (e.ts + e.title) },
          h("span", { className: "aiwd-time" }, hhmm(e.ts)),
          h("div", { className: "aiwd-ev" },
            h("div", null, e.title),
            e.detail ? h("div", { className: "aiwd-ev-detail", title: e.detail }, e.detail) : null))))
        : h("p", { className: "aiwd-hint" }, "还没有动静。点“开始刷抖音”让她开始吧。")));
}

// ---------- 功能开关 ----------

const FEATURE_GROUPS = [
  { title: "刷视频", rows: [
    { key: "active_start", key2: "active_end", type: "range", label: "每天刷视频的时间", hint: "超出这段时间她只回私信和评论" },
    { key: "limits.videos", type: "number", label: "每天最多看几个视频" },
    { key: "limits.likes", type: "number", label: "每天最多点几个赞" },
    { key: "limits.comments", type: "number", label: "每天最多发几条评论" },
    { key: "limits.collects", type: "number", label: "每天最多收藏几个视频" },
    { key: "skip_ads", type: "switch", label: "刷到广告直接划走", hint: "不看、不点赞，也不花模型的钱" },
    { key: "collect_enabled", type: "switch", label: "收藏特别喜欢的视频" },
    { key: "engage_comments", type: "switch", label: "给喜欢的评论点赞、回复" },
    { key: "listen_enabled", type: "switch", label: "听视频里的声音", hint: "在本机把声音转成文字（第一次用会下载语音模型）" },
  ] },
  { title: "和人互动", rows: [
    { key: "at_friends_enabled", type: "switch", label: "刷到合适的视频 @ 互关好友" },
    { key: "group_enabled", type: "switch", label: "在群里有人 @ 她才回", hint: "关掉就完全不在群里说话" },
    { key: "douyin_emoji", type: "switch", label: "说话时偶尔带个抖音小表情" },
    { key: "sticker_dm", type: "switch", label: "私信里发她自己的表情包" },
    { key: "sticker_comment", type: "switch", label: "评论里也带表情包" },
    { key: "sensitive_guard", type: "switch", label: "聊到敏感话题直接婉拒" },
  ] },
  { title: "主人", rows: [
    { key: "owner_enabled", type: "switch", label: "主动找主人聊天、分享视频", hint: "主人在完整控制面板的“规则与预算”里设置" },
    { key: "cmd_confirm", type: "switch", label: "主人的命令先发确认清单", hint: "主人确认了才去做，改了内容会重新发清单" },
  ] },
  { title: "发作品", rows: [
    { key: "publish_enabled", type: "switch", label: "想发作品时写好草稿", hint: "每个作品都要你确认才发，并且一定勾选“内容由AI生成”" },
    { key: "limits.publishes", type: "number", label: "每天最多发几个作品" },
    { key: "voice_auto", type: "switch", label: "图文卡片也自动配音做成视频" },
  ] },
  { title: "花费", rows: [
    { key: "limits.cost", type: "number", step: "0.5", label: "每天模型花费上限（元）", hint: "到了上限今天就不再调用模型" },
  ] },
];

function getPath(obj, path) {
  return path.split(".").reduce((o, k) => (o && typeof o === "object" ? o[k] : undefined), obj);
}

function Features(p) {
  const [rules, setRules] = useState(null);
  const [draft, setDraft] = useState({});
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const load = useCallback(() => {
    setErr("");
    p.api.invoke("get_rules").then((r) => {
      if (!r || r.ok === false) throw new Error((r && r.error) || "读不到设置");
      setRules(r.data || {});
      setDraft({});
    }).catch((e) => setErr(errText(e)));
  }, [p.api]);
  useEffect(() => { if (p.ready) load(); }, [p.ready, load]);
  if (!p.ready) return h("p", { className: "aiwd-hint" }, "软件开起来以后才能改这些设置。");
  if (err) return h("div", { className: "aiwd-warn" }, h("span", null, err), h(Button, { small: true, onClick: load }, "再试一次"));
  if (!rules) return h("p", { className: "aiwd-hint" }, "正在读取设置…");
  const value = (key) => (Object.prototype.hasOwnProperty.call(draft, key) ? draft[key] : getPath(rules, key));
  const set = (key, v) => setDraft((d) => Object.assign({}, d, { [key]: v }));
  const dirty = Object.keys(draft).length > 0;
  const save = async () => {
    const patch = {};
    const limits = Object.assign({}, rules.limits || {});
    let touchedLimits = false;
    for (const key of Object.keys(draft)) {
      let v = draft[key];
      const row = FEATURE_GROUPS.reduce((a, g) => a.concat(g.rows), []).find((r) => r.key === key || r.key2 === key);
      if (row && row.type === "number") v = Math.max(0, Number(v) || 0);
      if (key.indexOf("limits.") === 0) { limits[key.slice(7)] = v; touchedLimits = true; } else patch[key] = v;
    }
    if (touchedLimits) patch.limits = limits;
    setSaving(true);
    const ok = await p.act("save_rules", [patch], "设置保存好了");
    setSaving(false);
    if (ok !== undefined) load();
  };
  return h(React.Fragment, null,
    FEATURE_GROUPS.map((g) => h("div", { key: g.title, style: { display: "flex", flexDirection: "column", gap: "6px" } },
      h("h3", null, g.title),
      h("div", { className: "aiwd-gray" }, g.rows.map((row) => h(Row, { key: row.key, label: row.label, hint: row.hint },
        row.type === "switch" ? h(Switch, { checked: !!value(row.key), label: row.label, onChange: (v) => set(row.key, v) })
          : row.type === "number" ? h("input", { className: "aiwd-input", type: "number", min: 0, step: row.step || "1", value: value(row.key) === undefined ? "" : value(row.key), onChange: (e) => set(row.key, e.target.value) })
            : h(React.Fragment, null,
              h("input", { className: "aiwd-input", type: "time", value: value(row.key) || "", onChange: (e) => set(row.key, e.target.value) }),
              h("span", null, "到"),
              h("input", { className: "aiwd-input", type: "time", value: value(row.key2) || "", onChange: (e) => set(row.key2, e.target.value) }))))))),
    h("div", { className: "aiwd-foot" },
      h("p", { className: "aiwd-hint" }, "人设、模型和 API Key、主人和好友、关键词这些更细的设置在完整控制面板里。"),
      h("div", { className: "aiwd-actions" },
        h(Button, { small: true, onClick: () => p.act("open_panel", ["rules"]) }, "更多设置"),
        h(Button, { small: true, disabled: !dirty || saving, onClick: () => setDraft({}) }, "撤销"),
        h(Button, { kind: "primary", small: true, disabled: !dirty || saving, onClick: save }, saving ? "保存中…" : "保存"))));
}

// ---------- 桌宠 ----------

const PET_SIZES = [["0.7", "小"], ["1", "中"], ["1.3", "大"], ["1.6", "特大"]];

function Pet(p) {
  const [pet, setPet] = useState(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    setErr("");
    p.api.invoke("get_pet").then((r) => {
      if (!r || r.ok === false) throw new Error((r && r.error) || "读不到桌宠设置");
      setPet(r.data || {});
    }).catch((e) => setErr(errText(e)));
  }, [p.api]);
  useEffect(() => { if (p.ready) load(); }, [p.ready, load]);
  if (!p.ready) return h("p", { className: "aiwd-hint" }, "软件开起来以后才能设置桌宠。");
  if (err) return h("div", { className: "aiwd-warn" }, h("span", null, err), h(Button, { small: true, onClick: load }, "再试一次"));
  if (!pet) return h("p", { className: "aiwd-hint" }, "正在读取桌宠设置…");
  const s = pet.settings || {};
  const running = !!(pet.status && pet.status.running);
  const save = async (key, v) => {
    setPet((x) => Object.assign({}, x, { settings: Object.assign({}, x.settings, { [key]: v }) }));
    await p.act("save_pet", [{ [key]: v }]);
    load();
  };
  const actions = (pet.actions || []).filter((a) => a.role === "random" || a.id === "pat");
  return h(React.Fragment, null,
    h("div", { className: "aiwd-gray" },
      h(Row, { label: "显示桌宠", hint: "站在任务栏上的小女孩：点她摸头、按住拖动、双击打开控制面板" },
        h(Switch, { checked: s.enabled !== false, label: "显示桌宠", onChange: (v) => save("enabled", v) })),
      h(Row, { label: "大小" },
        h("select", { className: "aiwd-input", value: String(s.size || 1), onChange: (e) => save("size", Number(e.target.value)) },
          PET_SIZES.map((x) => h("option", { key: x[0], value: x[0] }, x[1])))),
      h(Row, { label: "时不时和你说句话" }, h(Switch, { checked: s.chatter !== false, label: "说话", onChange: (v) => save("chatter", v) })),
      h(Row, { label: "同步她在抖音上做的事", hint: "刷视频时多玩电脑、回私信时多听语音……" },
        h(Switch, { checked: s.sync !== false, label: "同步", onChange: (v) => save("sync", v) }))),
    h("div", { style: { display: "flex", flexDirection: "column", gap: "6px" } },
      h("h3", null, "让她做个动作"),
      running
        ? h("div", { className: "aiwd-actions" }, actions.map((a) => h(Button, { key: a.id, small: true, onClick: () => p.act("pet_action", [a.id]) }, a.id === "pat" ? "摸摸头" : (a.label || a.id))))
        : h("p", { className: "aiwd-hint" }, "桌宠没在显示。")));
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

// ---------- 整页 ----------

const TABS = [["dash", "仪表盘"], ["features", "功能开关"], ["pet", "桌宠"], ["env", "运行环境"]];

function makeSection(api) {
  return function DouyinHelperSection() {
    const [tab, setTab] = useState("dash");
    const [snap, setSnap] = useState(null);
    const [loadErr, setLoadErr] = useState("");
    const [busy, setBusy] = useState("");
    const [note, setNote] = useState(null);
    const [tick, setTick] = useState(0);
    const noteTimer = useRef(null);

    useEffect(() => {
      let alive = true;
      let timer = null;
      let fast = false;
      const load = async () => {
        try {
          const s = await api.snapshot();
          if (alive) { setSnap(s); setLoadErr(""); }
          fast = !!(s && s.move && s.move.state === "working");
        } catch (e) {
          if (alive) setLoadErr(errText(e));
        }
        if (alive) timer = setTimeout(load, fast ? POLL_FAST_MS : POLL_MS);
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

    const ready = !!(snap && snap.engine && snap.engine.running && snap.state);
    let body;
    if (!snap) body = loadErr ? h("div", { className: "aiwd-warn" }, h("span", null, loadErr)) : h("p", { className: "aiwd-hint" }, "正在读取…");
    else if (tab === "features") body = h(Features, { api, act, ready });
    else if (tab === "pet") body = h(Pet, { api, act, ready });
    else if (tab === "env") body = h(Env, { snap, api, act, busy: !!busy, refresh: () => setTick((t) => t + 1) });
    else body = h(React.Fragment, null,
      h(UpdateBanner, { snap, goEnv: () => setTab("env") }),
      h(Dashboard, { snap, act, busy: !!busy, goEnv: () => setTab("env") }));

    return h("div", { className: "aiwd" },
      h("h2", null, TITLE),
      h("p", { className: "aiwd-intro" }, "刷抖音的她：看看她在做什么，改改常用的开关。"),
      h("div", { className: "aiwd-tabs", role: "tablist", "aria-label": TITLE },
        TABS.map((t) => h("button", {
          key: t[0], type: "button", role: "tab", className: "aiwd-tab",
          "aria-selected": tab === t[0], "data-active": tab === t[0] ? "true" : undefined,
          onClick: () => setTab(t[0]),
        }, t[1]))),
      note ? h("div", { className: "aiwd-note", "data-kind": note.kind, role: "status" }, note.text) : null,
      snap && loadErr ? h("div", { className: "aiwd-warn" }, h("span", null, "刷新失败：" + loadErr)) : null,
      h("div", { className: "aiwd-panel" }, body));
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

exports.apply=apply;exports.inject=inject;exports.__test={makeApi,makeSection,Dashboard,Features,Pet,Env,DataCard,UpdateCard,UpdateBanner,failText,SetupCard,SectionIcon,FEATURE_GROUPS,remoteMessage};return module.exports}});
