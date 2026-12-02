"""挂在 DeepSeek Harness 里运行时，直接用 DeepSeek Harness 自己的 DeepSeek API Key，不用再填一遍。

插件那边（index.mjs）经 DeepSeek Harness 的凭据服务读出 DEEPSEEK_API_KEY（就是“设置 → 模型”里存的那把），
启动软件时用环境变量 AIW_DSH_DEEPSEEK_KEY 交过来；之后换了 Key，插件经本机接口（dsh_key）再告诉软件。
这里一拿到就把环境变量删掉：她的浏览器等子进程不会带上它；剪映服务要用时显式传过去（mcp/client.py）。

只在插件版里生效：桌面版（单独运行的 exe）还是在“模型与 API Key”里自己填。
自己在 DeepSeek 那一家填了 Key 的，优先用自己填的。
"""
from __future__ import annotations

import os
import threading

ENV = "AIW_DSH_DEEPSEEK_KEY"
DEEPSEEK_ID = "deepseek"
DEFAULT_MODEL = "deepseek-flash"

_lock = threading.Lock()
_key = (os.environ.pop(ENV, "") or "").strip()


def in_dsh() -> bool:
    return os.environ.get("AIW_DSH") == "1"


def get() -> str:
    with _lock:
        return _key if in_dsh() else ""


def set_key(value: str) -> bool:
    """插件告诉软件新的 Key（空字符串 = DeepSeek 里删掉了）。返回有没有变。"""
    global _key
    value = (value or "").strip()
    with _lock:
        changed = value != _key
        _key = value
    return changed


def child_env(env: dict | None = None) -> dict:
    """给要用模型的子进程（剪映服务）的环境变量：带上这把 Key。"""
    out = dict(os.environ if env is None else env)
    k = get()
    if k:
        out[ENV] = k
    return out


def is_deepseek(p: dict | None) -> bool:
    if not p:
        return False
    return p.get("id") == DEEPSEEK_ID or "api.deepseek.com" in str(p.get("base_url") or "")


def own_key(p: dict | None) -> str:
    from .. import crypto
    if not p:
        return ""
    try:
        return crypto.decrypt(p.get("api_key_enc", "") or "")
    except Exception:  # noqa: BLE001 —— 换了电脑 / 换了用户，解不开
        return ""


def provider_key(p: dict | None) -> str:
    """这一家调用时用哪把 Key：自己填的优先；DeepSeek 没填就用 DeepSeek Harness 的。"""
    k = own_key(p)
    if k:
        return k
    return get() if is_deepseek(p) else ""


def uses_dsh(p: dict | None) -> bool:
    return bool(is_deepseek(p) and not own_key(p) and get())


def fill_default_tasks(db) -> bool:
    """插件版、拿到了 DeepSeek Harness 的 Key、任务还没分配模型：先都交给 DeepSeek（之后可以在界面上改）。"""
    if not get():
        return False
    p = db.provider(DEEPSEEK_ID)
    if not p:
        return False
    models = list(p.get("models") or []) or [DEFAULT_MODEL]
    model = models[0]
    tasks = db.tasks()
    changed = False
    for k in ("vision", "write", "safety"):
        cur = tasks.get(k) or {}
        if not cur.get("provider") or not cur.get("model"):
            tasks[k] = {"provider": DEEPSEEK_ID, "model": model}
            changed = True
    if changed:
        db.set_json("tasks", tasks)
    return changed
