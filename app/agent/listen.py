"""听视频里的声音：把人说的话 / 唱的词转成文字（Whisper，本机运行），和画面、文案一起给模型判断。

- 浏览器一直是静音在后台播放的（启动参数 --mute-audio），不会吵到正在用电脑的你；
  这里不录电脑的声音，而是直接取抖音网页自己加载的视频地址，下载开头一小段，在本机转成文字。
- 用的是 faster-whisper（CTranslate2 版的 OpenAI Whisper）。安装包里自带 base 模型（约 145MB，打包时下载好），
  装完就能用、不用联网；换成 tiny / small 时才在第一次用时下载到 data/models/whisper。
- 没装 faster-whisper、模型下载不下来、或者这个视频拿不到地址：就当没听到，照常按画面和文案判断，不报错。
- 把视频里的声音解出来这一步用软件自带的 ffmpeg（imageio-ffmpeg），不走 faster-whisper 自己的解码：
  它的解码依赖 PyAV，PyAV 新版本去掉了一个参数（metadata_errors），会让每个视频都报
  “open() got an unexpected keyword argument 'metadata_errors'”。ffmpeg 用不了时才退回它自己的解码。
- **先在另一个进程里试一下**：语音组件（CTranslate2 等）是 C++ 写的，个别电脑、个别版本一加载就直接崩溃，
  连错误都来不及报，整个软件跟着闪退（2026-11-19：新装的 ctranslate2 4.9.0 在打包测试里一加载模型进程就没了）。
  所以第一次用之前，先开一个小进程加载模型、转一小段声音试试：没问题才在软件里加载；int8 崩了就换 float32 再试；
  都不行就这次不听（照常按画面和文案判断），软件不会闪退。试的结果按组件版本记在 data/listen_probe.json，
  同样的版本只试一次。
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from ..paths import ASSETS_DIR, DATA_DIR, MODELS_DIR, ROOT

log = logging.getLogger(__name__)

WHISPER_DIR = MODELS_DIR / "whisper"                 # 第一次用时下载的模型放这里
BUNDLED_DIR = ASSETS_DIR / "models" / "whisper"      # 安装包里自带的模型（打包时由 tools/fetch_whisper.py 下载）
SIZES = ("tiny", "base", "small")
MAX_BYTES = 5 * 1024 * 1024      # 只下载视频开头这么多（大约前 30～60 秒）
SAMPLE_RATE = 16000              # Whisper 要的采样率
MAX_SECONDS = 90                 # 最多听这么长
SAME_ERROR_LIMIT = 3             # 同一个“程序 / 组件”类的错连着出现这么多次：这次运行不再试（不是视频的问题）
HF_MIRROR = "https://hf-mirror.com"
PROBE = True                     # 第一次加载前先在另一个进程里试（测试里可以关掉）
PROBE_FILE = DATA_DIR / "listen_probe.json"
COMPUTE_TYPES = ("int8", "float32")   # int8 最快；个别电脑 int8 会崩，就退回 float32
PROBE_PKGS = ("faster-whisper", "ctranslate2", "av", "onnxruntime", "numpy", "tokenizers")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def decode_audio(path: str, seconds: int = MAX_SECONDS):
    """用自带的 ffmpeg 把视频 / 音频文件里的声音解成 16kHz 单声道的一串数（Whisper 直接能用）。

    只下载了视频开头一段，文件结尾是断的：ffmpeg 会报错但已经解出来的部分照样能用，所以不看返回码，只看有没有解出声音。
    ffmpeg 用不了返回 None（调用的地方再退回 faster-whisper 自己的解码）；
    ffmpeg 能用、但这个文件一点声音都解不出来（没有声音，或者开头这一段不完整），返回空的一串数。"""
    import subprocess
    import sys

    try:
        import numpy as np
        from ..publish.narrate import ffmpeg_exe
        exe = ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None
    flags = 0x08000000 if sys.platform == "win32" else 0      # 不弹黑色的命令行窗口
    args = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-t", str(int(seconds)), "-i", str(path),
            "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"]
    try:
        # 整段转文字时视频可能很长：按长度放宽时间（以前固定 2 分钟，长视频会超时）
        r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=max(120, int(seconds) // 15),
                           creationflags=flags)
    except Exception:  # noqa: BLE001
        return None
    raw = r.stdout or b""
    if len(raw) < SAMPLE_RATE:           # 不到半秒：当没有声音
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw[: len(raw) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0


def has_audio(path: str) -> bool | None:
    """文件里有没有声音轨道（用 ffmpeg 看一眼文件信息，不解码）。ffmpeg 用不了返回 None（不知道）。"""
    import subprocess
    import sys
    try:
        from ..publish.narrate import ffmpeg_exe
        exe = ffmpeg_exe()
        r = subprocess.run([exe, "-nostdin", "-hide_banner", "-i", str(path)], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception:  # noqa: BLE001
        return None
    info = (r.stderr or b"").decode("utf-8", "replace")
    return "Audio:" in info


def installed() -> bool:
    """装没装 faster-whisper：只看找不找得到，不真的导入（导入时就可能崩）。"""
    import importlib.util
    try:
        return importlib.util.find_spec("faster_whisper") is not None
    except (ValueError, ImportError):      # 已经导入过了（或者测试里放了一个假的）
        return sys.modules.get("faster_whisper") is not None


def _pkg_versions() -> str:
    from importlib import metadata
    out = []
    for p in PROBE_PKGS:
        try:
            out.append(f"{p}={metadata.version(p)}")
        except Exception:  # noqa: BLE001 —— 打包后的程序里不一定读得到
            pass
    return ",".join(out)


def probe_key(size: str) -> str:
    """同样的软件版本 + 组件版本 + 模型大小 + 电脑上的 VC++ 运行库，只试一次（更新了运行库会自动再试）。"""
    from .. import APP_VERSION
    from ..native_probe import exe_stamp, runtime_stamp
    return f"{APP_VERSION}|{size}|{_pkg_versions()}|{runtime_stamp()}|{exe_stamp()}"


def probe_command(size: str, compute: str, out: Path) -> list[str]:
    """试加载用的命令：打包后的程序就是它自己（加 --probe-listen），源码运行时是 run.py。"""
    from ..native_probe import command
    return command(["--probe-listen", size, compute, str(out)])


def probe_main(argv: list[str]) -> int:
    """（在另一个进程里运行）加载模型、转 2 秒的声音试试。结果写进 out（JSON）；崩溃时的调用栈写进 out.trace。"""
    import faulthandler
    size, compute, out = argv[0], argv[1], Path(argv[2])
    was_on = faulthandler.is_enabled()      # 测试里在本进程调用：用完要还原成原来的样子
    trace = open(out.with_suffix(".trace"), "w", encoding="utf-8")   # noqa: SIM115 —— 进程结束前一直开着
    faulthandler.enable(file=trace, all_threads=True)

    def done(d: dict) -> None:
        out.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    ls = Listener()
    ls.probe = False
    ls.compute = compute
    try:
        model = ls._load(size)
        if model is None:
            done({"ok": False, "reason": ls._broken, "transient": True})
            return 2
        import numpy as np
        t = np.arange(SAMPLE_RATE * 2) / SAMPLE_RATE
        audio = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        segments, _info = model.transcribe(audio, language="zh", beam_size=1, vad_filter=True,
                                           condition_on_previous_text=False)
        list(segments)
    except Exception as e:  # noqa: BLE001
        done({"ok": False, "reason": f"{type(e).__name__}: {str(e).splitlines()[0][:150] if str(e) else ''}"})
        return 3
    finally:                                  # 没崩：关掉调用栈文件（测试里在本进程调用时也不留着）
        if was_on and sys.stderr is not None:
            faulthandler.enable(file=sys.stderr, all_threads=True)
        else:
            faulthandler.disable()
        trace.close()
    done({"ok": True, "compute": compute})
    return 0


PROBE_TIMEOUT = 120             # 模型已经下好了，试加载只是读文件 + 转 2 秒声音：一般十几秒，2 分钟足够
# 试加载之外，在软件（剪映服务）里正式加载模型最多等多久。以前没有上限：2026-12-03 那台电脑上一直停在
# “检查语音组件能不能在这台电脑上用”，等满 30 分钟才被剪映服务的“卡住了”检查叫停
LOAD_WAIT_S = 120
PROBE_TIMEOUT_DOWNLOAD = 1800   # 模型还没下（刷视频时顺便听的那条路）：小进程里自己下，给足时间


def _run_probe(cmd: list[str], timeout: float, cancelled=lambda: False):
    """开小进程试加载；等的时候每秒看一眼要不要取消。返回 CompletedProcess（和 subprocess.run 一样）。"""
    # stdin 一定要给 DEVNULL：剪映服务（MCP）的标准输入是一根管道，主线程一直卡在读它上面。小进程如果继承了这根管道，
    # Python 一启动就要查一下标准输入是不是控制台——在 Windows 上，这个查询要等那边“读”完才轮得到，
    # 而那边要等这件活做完才会再收到消息：两边互相等，小进程永远起不来（这就是 2026-12-03 卡在“检查语音组件”的原因）
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=NO_WINDOW)
    end = time.time() + timeout
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=1.0)
                return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                if cancelled():
                    raise ModelCancelled("取消了") from None
                if time.time() > end:
                    raise
    finally:
        if proc.poll() is None:
            proc.kill()
            try:
                proc.communicate(timeout=5)
            except Exception:  # noqa: BLE001
                pass


def _read_probes() -> dict:
    try:
        d = json.loads(PROBE_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_probe(key: str, res: dict) -> None:
    d = _read_probes()
    d[key] = {**res, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    d = dict(list(d.items())[-6:])          # 只留最近几次
    try:
        PROBE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PROBE_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def bundled_model(size: str) -> Path | None:
    """安装包里自带的这个大小的模型；没有返回 None。"""
    d = BUNDLED_DIR / f"faster-whisper-{size}"
    return d if (d / "model.bin").is_file() and (d / "config.json").is_file() else None


# ---------- 模型下载（自己下，带进度，能取消） ----------
# 以前交给 faster-whisper 自己下载：下载没有任何进度，网络慢的时候界面一直停在“听素材里说的话 5%”，
# 看起来像卡死了（2026-11-30 剪视频一直卡在 5%）；而且是在“试加载”的小进程里下载的，最长要等 30 分钟。
MODEL_REPO = "Systran/faster-whisper-{size}"
MODEL_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")   # model.bin 最大，放最后
MODEL_OPTIONAL = frozenset({"vocabulary.txt"})
MODEL_MB = {"tiny": 75, "base": 145, "small": 484}
CHUNK = 256 * 1024


class ModelCancelled(RuntimeError):
    """下载模型的时候你点了取消。"""


def model_dir(size: str) -> Path:
    return WHISPER_DIR / f"faster-whisper-{size}"


def _complete(d: Path) -> bool:
    return all((d / n).is_file() and (d / n).stat().st_size > 0 for n in ("model.bin", "config.json", "tokenizer.json"))


def local_model(size: str) -> Path | None:
    """这台电脑上已经有的模型：安装包自带的 → 我们自己下好的 → 以前 faster-whisper 下载到缓存里的。没有返回 None。"""
    got = bundled_model(size)
    if got is not None:
        return got
    d = model_dir(size)
    if _complete(d):
        return d
    snaps = WHISPER_DIR / f"models--Systran--faster-whisper-{size}" / "snapshots"
    try:
        for snap in sorted(snaps.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if _complete(snap):
                return snap
    except OSError:
        pass
    return None


def model_endpoints() -> list[str]:
    """先问国内镜像（或者你自己设的 HF_ENDPOINT），再问 huggingface.co。"""
    out = []
    for ep in (os.environ.get("HF_ENDPOINT") or HF_MIRROR, HF_MIRROR, "https://huggingface.co"):
        ep = ep.rstrip("/")
        if ep and ep not in out:
            out.append(ep)
    return out


def _fetch(url: str, dest: Path, report, cancelled, optional: bool = False) -> bool:
    """下载一个文件（断了能接着下）。report(已下载字节, 总字节)。optional 的文件 404 就算了。"""
    import requests
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "aiWannaTikTok"}
    if have:
        headers["Range"] = f"bytes={have}-"
    with requests.get(url, headers=headers, stream=True, timeout=(15, 60), allow_redirects=True) as r:
        if r.status_code == 404 and optional:
            return False
        if r.status_code == 416:                     # 已经下完了
            part.replace(dest)
            return True
        r.raise_for_status()
        if have and r.status_code != 206:            # 服务器不支持接着下：从头来
            have = 0
        total = int(r.headers.get("Content-Length") or 0) + have
        mode = "ab" if have else "wb"
        last = 0.0
        with open(part, mode) as f:
            done = have
            for chunk in r.iter_content(CHUNK):
                if cancelled():
                    raise ModelCancelled("取消了")
                if not chunk:
                    continue
                f.write(chunk)
                done += len(chunk)
                now = time.time()
                if now - last > 0.5:
                    last = now
                    report(done, total)
        report(done, total or done)
    part.replace(dest)
    return True


def download_model(size: str, progress=None, cancelled=lambda: False) -> Path:
    """把模型下载到 data/models/whisper/faster-whisper-<size>。progress(说明, 0～1)。下不下来抛 RuntimeError（写清楚原因）。"""
    dest = model_dir(size)
    dest.mkdir(parents=True, exist_ok=True)
    repo = MODEL_REPO.format(size=size)
    mb = MODEL_MB.get(size, 145)
    errors = []
    for ep in model_endpoints():
        host = ep.split("//", 1)[-1]
        try:
            for name in MODEL_FILES:
                target = dest / name
                if target.is_file() and target.stat().st_size > 0:
                    continue

                def report(done, total, name=name):
                    if progress is None:
                        return
                    if name == "model.bin" and total:
                        progress(f"下载语音识别模型（第一次要下约 {mb} MB）：{done / 1048576:.0f} / {total / 1048576:.0f} MB",
                                 min(1.0, done / total))
                    else:
                        progress(f"下载语音识别模型（第一次要下约 {mb} MB）：准备文件 {name}", 0.0)

                _fetch(f"{ep}/{repo}/resolve/main/{name}", target, report, cancelled, optional=name in MODEL_OPTIONAL)
            if _complete(dest):
                log.info("语音模型 %s 下载好了（%s）", size, host)
                return dest
            errors.append(f"{host}：文件不全")
        except ModelCancelled:
            raise
        except Exception as e:  # noqa: BLE001
            errors.append(f"{host}：{type(e).__name__} {str(e).splitlines()[0][:100] if str(e) else ''}")
            log.info("从 %s 下载语音模型没成功：%s", host, errors[-1])
    raise RuntimeError("语音识别模型下载不下来（" + "；".join(errors)[:300] + "）。检查一下网络或代理，"
                       "也可以把模型文件夹 faster-whisper-" + size + " 放到 " + str(WHISPER_DIR) + " 里")


class Listener:
    def __init__(self):
        self._model = None
        self._size = ""
        self._broken = ""        # 这次运行里已经确认用不了的原因（不再反复尝试）
        self.last_error = ""
        self._same_error = ("", 0)   # （上一次的错，连着出现了几次）
        self.probe = PROBE           # 第一次加载前先在另一个进程里试
        self.compute = ""            # 用哪种精度（试出来的；空 = 还没试）

    # ---------- 模型 ----------
    def status(self) -> dict:
        bundled = [s for s in SIZES if bundled_model(s)]
        have = [s for s in SIZES if local_model(s) is not None]      # 下了一半的不算
        return {"installed": installed(), "models": have, "bundled": bundled, "broken": self._broken}

    def _probe(self, size: str, cancelled=lambda: False) -> str:
        """在另一个进程里试着加载模型。返回空字符串 = 可以放心加载（self.compute 设成试出来的精度），否则返回原因。"""
        key = probe_key(size)
        hit = _read_probes().get(key)
        if hit:
            if hit.get("ok"):
                self.compute = hit.get("compute") or COMPUTE_TYPES[0]
                return ""
            return hit.get("reason") or "语音组件在这台电脑上用不了"
        from ..native_probe import crash_hint
        crashes, hint = [], ""
        for compute in COMPUTE_TYPES:
            out = Path(tempfile.gettempdir()) / f"aiwtt_probe_{os.getpid()}_{size}_{compute}.json"
            trace = out.with_suffix(".trace")
            for f in (out, trace):
                try:
                    f.unlink()
                except OSError:
                    pass
            t0 = time.time()
            try:
                r = _run_probe(probe_command(size, compute, out),
                               PROBE_TIMEOUT if local_model(size) is not None else PROBE_TIMEOUT_DOWNLOAD, cancelled)
                code = r.returncode
            except subprocess.TimeoutExpired:
                return "试着加载语音模型太久没反应（这次先不听，下次启动再试）"
            except ModelCancelled:
                return "取消了"
            except Exception as e:  # noqa: BLE001 —— 连小进程都开不了：不试了，直接在软件里加载（和以前一样）
                log.info("没能开小进程试语音模型（%s），直接加载", e)
                self.compute = COMPUTE_TYPES[0]
                return ""
            res = {}
            try:
                res = json.loads(out.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            if res.get("ok"):
                self.compute = res.get("compute") or compute
                _save_probe(key, {"ok": True, "compute": self.compute})
                log.info("语音模型试过了（%s，%.1f 秒）：可以用", self.compute, time.time() - t0)
                return ""
            if res.get("transient"):           # 模型没下载下来之类：下次再试，不记下来
                return res.get("reason") or "语音模型没准备好"
            tail = ""
            try:
                tail = "\n".join(trace.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-12:])
            except OSError:
                pass
            if not tail:
                tail = (r.stderr or b"").decode("utf-8", errors="replace").strip()[-800:]
            detail = res.get("reason") or f"进程直接退出了（退出码 {code}）"
            crashes.append(f"{compute}：{detail}")
            hint = hint or crash_hint(code)
            log.warning("语音模型用 %s 试加载失败：%s\n%s", compute, detail, tail)
        reason = ("语音组件在这台电脑上一加载就出错（" + "；".join(crashes)[:200] + "）。"
                  + (hint + "。" if hint else "")
                  + "这次先不听视频的声音，软件照常用；更新软件、组件或 VC++ 运行库后会自动再试")
        _save_probe(key, {"ok": False, "reason": reason})
        return reason

    def prepare(self, size: str = "base", progress=None, cancelled=lambda: False):
        """剪视频 / 导出文案之前：把语音模型准备好，每一步都报进度（progress(说明, 0～1)），能取消。
        返回加载好的模型；用不了抛 RuntimeError（写清楚原因）。"""
        say = progress or (lambda text, frac: None)
        size = size if size in SIZES else "base"
        if self._model is not None and self._size == size:
            return self._model
        if not installed():
            raise RuntimeError("没装语音识别组件 faster-whisper：在 DeepSeek 设置 → AI也要刷抖音 → 运行环境里点“重新启动软件”，"
                               "或者重装插件让它补装")
        if local_model(size) is None:
            say(f"下载语音识别模型（第一次要下约 {MODEL_MB.get(size, 145)} MB）", 0.0)
            try:
                download_model(size, say, cancelled)
            except ModelCancelled:
                raise RuntimeError("取消了") from None
        say("检查语音组件能不能在这台电脑上用（第一次要十几秒）", 0.9)
        model = self._load_guarded(size, cancelled)
        if model is None:
            raise RuntimeError(self._broken or "语音模型没准备好")
        say("语音识别模型准备好了", 1.0)
        return model

    stuck = False                   # 加载语音组件卡住了（见 _load_guarded）：这个进程别再往下做了

    def _load_guarded(self, size: str, cancelled=lambda: False):
        """加载模型（含先在小进程里试一下），但最多等这么久：卡住了就报清楚原因，不再一直等下去。
        卡住的那个线程停不下来，留在后台（之后加载好了也照样能用）。"""
        if self._model is not None and self._size == size:
            return self._model
        box: dict = {}

        def work():
            try:
                box["model"] = self._load(size, cancelled=cancelled)
            except BaseException as e:  # noqa: BLE001
                box["error"] = e

        t = threading.Thread(target=work, name="load-whisper", daemon=True)
        t.start()
        limit = PROBE_TIMEOUT * len(COMPUTE_TYPES) + LOAD_WAIT_S
        end = time.time() + limit
        while t.is_alive():
            t.join(1.0)
            if not t.is_alive():
                break
            if cancelled():
                raise RuntimeError("取消了")
            if time.time() > end:
                # 卡在加载组件里的线程停不下来，而且很可能正拿着系统的“加载 DLL”的锁：这个进程之后再加载什么都会跟着卡住
                # （12-03：语音这里卡住以后，接着在“在剪映里摆好时间线”又卡了 30 分钟）。记下来，调用的地方别再往下做了
                self.stuck = True
                self._broken = (f"语音组件加载了 {limit // 60} 分钟还没好，卡住了。再做一次就行（每次都是新开的剪映服务）；"
                                "还是这样就把 logs 里的 app.log 和 mcp-jianying.log 发给开发者")
                log.warning("听不了素材里的声音：%s", self._broken)
                return None
        if "error" in box:
            raise box["error"]
        return box.get("model")

    def _load(self, size: str, cancelled=lambda: False):
        size = size if size in SIZES else "base"
        if self._model is not None and self._size == size:
            return self._model
        if self._broken:
            return None
        if self.probe and "faster_whisper" not in sys.modules and installed():
            # 剪视频、导出文案会先用 prepare() 带进度把模型下好；刷视频时顺便听的那条路还是让小进程自己下（后台的，没人看着）
            reason = self._probe(size, cancelled)
            if reason:
                self._broken = reason
                log.warning("听不了视频的声音：%s", reason)
                return None
        compute = self.compute or COMPUTE_TYPES[0]
        try:
            # 国内直连 huggingface.co 经常连不上：没指定地址时用镜像
            os.environ.setdefault("HF_ENDPOINT", HF_MIRROR)
            from faster_whisper import WhisperModel
        except Exception as e:  # noqa: BLE001
            self._broken = f"没装听声音的组件 faster-whisper（{type(e).__name__}）"
            log.warning("听不了视频的声音：%s。用 pip install faster-whisper 安装后重启软件", self._broken)
            return None
        try:
            WHISPER_DIR.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            local = local_model(size)
            if local is not None:
                # 安装包里自带 / 已经下好了：直接用，不联网
                self._model = WhisperModel(str(local), device="cpu", compute_type=compute, local_files_only=True)
            else:
                self._model = WhisperModel(size, device="cpu", compute_type=compute, download_root=str(WHISPER_DIR))
            self._size = size
            log.info("语音模型 %s 准备好了（%s，%.1f 秒）", size, "软件自带" if bundled_model(size) is not None else "已下载",
                     time.time() - t0)
        except Exception as e:  # noqa: BLE001
            self._broken = f"语音模型 {size} 没准备好：{str(e).splitlines()[0][:120]}"
            log.warning("听不了视频的声音：%s（模型要从网上下载，检查网络或代理后重启软件再试）", self._broken)
            return None
        return self._model

    # ---------- 听 ----------
    def transcribe_file(self, path: str, size: str = "base", max_chars: int = 400) -> str:
        model = self._load(size)
        if model is None:
            return ""
        audio = decode_audio(path)       # 自带的 ffmpeg 解出来的声音；ffmpeg 用不了才把文件交给 faster-whisper 自己解
        if audio is not None and len(audio) == 0:
            return ""                    # 这个视频没有声音，或者下载的这一段解不出来：当没听到
        segments, _info = model.transcribe(audio if audio is not None else path, language="zh", beam_size=1,
                                           vad_filter=True, condition_on_previous_text=False)
        out, n = [], 0
        for seg in segments:
            t = (seg.text or "").strip()
            if not t:
                continue
            out.append(t)
            n += len(t)
            if n >= max_chars:
                break
        return " ".join(out)[:max_chars]

    def _count_error(self, e: Exception, reason: str) -> None:
        """同一个“程序 / 组件”类的错（参数不对、缺东西）连着出现几次：不是哪个视频的问题，
        这次运行不再一个个视频试下去（以前会每个视频报一遍，日志里刷出一百多行）。"""
        if not isinstance(e, (TypeError, AttributeError, ImportError, NameError)):
            self._same_error = ("", 0)
            return
        last, n = self._same_error
        n = n + 1 if last == reason else 1
        self._same_error = (reason, n)
        if n >= SAME_ERROR_LIMIT:
            self._broken = f"听声音的组件出错了：{reason}"
            log.warning("听不了视频的声音：%s。连着 %d 个视频都是这个错，这次运行先不听了（照常按画面和文案判断）；"
                        "把这行日志发给开发者", self._broken, n)

    def listen(self, browser, video_id: str, size: str = "base") -> str:
        """听这个视频开头的一段，返回转出来的文字；听不了返回空字符串。"""
        self.last_error = ""
        if self._broken:
            return ""
        urls = browser.media_urls(video_id) if hasattr(browser, "media_urls") else []
        # 只认真的地址列表（测试里的假浏览器会返回别的东西：那样不能去加载真的语音模型）
        urls = [u for u in urls if isinstance(u, str) and u] if isinstance(urls, (list, tuple)) else []
        if not urls:
            self.last_error = "没拿到这个视频的地址"
            return ""
        if self._load(size) is None:
            return ""
        data = b""
        for url in urls[:3]:
            try:
                resp = browser.ctx.request.get(url, headers={"Referer": "https://www.douyin.com/",
                                                             "Range": f"bytes=0-{MAX_BYTES - 1}"}, timeout=20000)
                if resp.status in (200, 206):
                    data = resp.body()[:MAX_BYTES]
                    if len(data) > 20000:
                        break
            except Exception as e:  # noqa: BLE001
                self.last_error = f"视频下载失败：{str(e).splitlines()[0][:100]}"
        if len(data) <= 20000:
            self.last_error = self.last_error or "视频没下载下来"
            return ""
        tmp = Path(tempfile.gettempdir()) / f"aiwtt_listen_{os.getpid()}.mp4"
        try:
            tmp.write_bytes(data)
            t0 = time.time()
            text = self.transcribe_file(str(tmp), size)
            log.info("听了视频的声音（%.1f 秒）：%s", time.time() - t0, text[:40] or "（没有人说话）")
            self._same_error = ("", 0)
            return text
        except Exception as e:  # noqa: BLE001 —— 只下载了开头一段，个别视频解不出来：当没听到
            reason = str(e).splitlines()[0][:100] if str(e) else type(e).__name__
            self.last_error = f"声音没转出来：{reason}"
            log.info("这个视频的声音没转出来：%s", reason)
            self._count_error(e, reason)
            return ""
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
