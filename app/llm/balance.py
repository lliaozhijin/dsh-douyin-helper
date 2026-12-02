"""DeepSeek 账户余额：单击桌宠时她报一下还剩多少钱。

插件版用 DeepSeek Harness 自己的那把 Key（见 dshkey.py），报的就是 DeepSeek Harness 的余额；
桌面版用“模型与 API Key”里 DeepSeek 那一家填的 Key（没填就不报，单击照常摸头）。
接口是 DeepSeek 官方的“查询余额”：GET https://api.deepseek.com/user/balance（只读，不花钱）。
查一次记 30 秒，连着点不会一直去查。
"""
from __future__ import annotations

import threading
import time

import requests

from . import dshkey

URL_PATH = "/user/balance"
CACHE_S = 30.0
SYMBOL = {"CNY": "¥", "USD": "$"}

_lock = threading.Lock()
_cache: tuple[float, str] = (0.0, "")


def _provider(db) -> dict | None:
    try:
        return db.provider(dshkey.DEEPSEEK_ID)
    except Exception:  # noqa: BLE001
        return None


def wanted(db) -> bool:
    """单击她要不要报余额：插件版总是报（没 Key 也告诉你一声）；桌面版填了 DeepSeek 的 Key 才报。"""
    return dshkey.in_dsh() or bool(dshkey.provider_key(_provider(db)))


def cached_line() -> str:
    with _lock:
        at, text = _cache
    return text if text and time.time() - at < CACHE_S else ""


def _base(p: dict | None) -> str:
    base = str((p or {}).get("base_url") or "https://api.deepseek.com").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return base if "api.deepseek.com" in base else "https://api.deepseek.com"


def fetch(db, timeout: float = 10.0) -> dict:
    """查余额：{"ok", "available", "currency", "total", "granted", "topped", "error"}。"""
    p = _provider(db)
    key = dshkey.provider_key(p)
    if not key:
        return {"ok": False, "error": "no_key"}
    proxy = str((p or {}).get("proxy") or "").strip()
    try:
        r = requests.get(_base(p) + URL_PATH, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
                         timeout=timeout, proxies={"http": proxy, "https": proxy} if proxy else None)
    except requests.RequestException as e:
        return {"ok": False, "error": "network", "detail": str(e)[:120]}
    if r.status_code in (401, 403):
        return {"ok": False, "error": "bad_key"}
    if r.status_code >= 400:
        return {"ok": False, "error": f"http_{r.status_code}"}
    try:
        data = r.json()
    except ValueError:
        return {"ok": False, "error": "bad_reply"}
    infos = [i for i in (data.get("balance_infos") or []) if isinstance(i, dict)]
    if not infos:
        return {"ok": True, "available": bool(data.get("is_available")), "currency": "CNY", "total": 0.0,
                "granted": 0.0, "topped": 0.0}
    info = next((i for i in infos if i.get("currency") == "CNY"), infos[0])

    def num(k):
        try:
            return float(info.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0

    return {"ok": True, "available": bool(data.get("is_available")), "currency": str(info.get("currency") or "CNY"),
            "total": num("total_balance"), "granted": num("granted_balance"), "topped": num("topped_up_balance")}


def describe(res: dict, dsh: bool) -> str:
    """查到的结果 → 她说的那句话。"""
    who = "DeepSeek Harness" if dsh else "DeepSeek"
    if not res.get("ok"):
        err = res.get("error")
        if err == "no_key":
            return (f"没读到 {who} 的 API Key，查不了余额～（在 DeepSeek 的“设置 → 模型”里存好 Key 就行）" if dsh
                    else "还没填 DeepSeek 的 API Key，查不了余额～")
        if err == "bad_key":
            return f"{who} 的 API Key 好像不对，余额没查到"
        if err == "network":
            return "余额没查到：网络有点问题，等一下再点我～"
        return "余额没查到，等一下再点我试试～"
    money = f"{SYMBOL.get(res.get('currency'), '')}{res.get('total', 0):.2f}"
    if res.get("currency") not in SYMBOL:
        money += f" {res.get('currency')}"
    if not res.get("available") or res.get("total", 0) <= 0:
        return f"{who} 余额不够啦（还剩 {money}），记得去充值哦～"
    extra = f"（其中赠送 {SYMBOL.get(res.get('currency'), '')}{res['granted']:.2f}）" if res.get("granted", 0) > 0 else ""
    return f"{who} 余额还剩 {money}{extra}"


def line(db) -> str:
    global _cache
    res = fetch(db)
    text = describe(res, dshkey.in_dsh())
    if res.get("ok"):
        with _lock:
            _cache = (time.time(), text)
    return text
