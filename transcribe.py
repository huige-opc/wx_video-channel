"""
把 wx_video-channel/downloads/**/*.mp3 用【本地 Whisper(large-v3-turbo)】识别转成同名 md（就地生成）。

替换原百度短语音识别 API——百度对"中文夹英文专有词"的识别太差（如 Grooming 被听成"考问我"、
Claude Code 被听成"口袋妖怪"），导致 AI 清洗稿顺着错反而更离谱。

引擎：openai-whisper 库 + large-v3-turbo 模型（~/.cache/whisper/large-v3-turbo.pt，已本地缓存）。
精准优先：模型慢、吃内存，但识别中文口播 + 英文专有词比百度稳得多。

两种模式：
  1) 无参数：批量扫描 downloads/ 下所有 mp3（原有行为）
  2) --file <mp3路径>：只处理单个音频，静默、无交互（供 Go 后端调用）

可通过环境变量覆盖：
  WHISPER_MODEL   默认 large-v3-turbo
  WHISPER_LANG    默认 zh（中文）
  WHISPER_PROMPT  默认给"中文夹英文专有词"的口播提示，让英文词保留原词不被中文化
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

# ============ 配置区（可被环境变量覆盖） ============
MODEL_NAME = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
LANG = os.environ.get("WHISPER_LANG", "zh")
# 通用英文保留指令：不写死具体英文词——每篇视频英文词不同、口述无标准，具体词交给 AI 修正兜底。
# 这里只告诉 whisper"遇到英文一律保留原词"，避免被中文化。
DEFAULT_PROMPT = (
    "以下是一段中文口播文稿，其中会穿插英文专有名词（如工具名、人名、产品名、术语）。"
    "遇到英文请输出保留英文原词，不要翻译成中文，也不要改写为中文同音词。"
)
PROMPT = os.environ.get("WHISPER_PROMPT", DEFAULT_PROMPT)
# ==================================================

_HERE = Path(__file__).resolve().parent
FFMPEG_DIR = _HERE / "bin"  # 随附 ffmpeg/ffprobe，加到 PATH 供 openai-whisper 内部加载音频
FFPROBE = FFMPEG_DIR / "ffprobe.exe"
INPUT_DIR = _HERE / "downloads"

# openai-whisper 靠 ffmpeg 转音频（shutil.which("ffmpeg")），工具自带 ffmpeg 前置进 PATH 避免找不到
os.environ["PATH"] = str(FFMPEG_DIR) + os.pathsep + os.environ.get("PATH", "")

# ============ 百度引擎（>5min 长音频走云端，避免本地 Whisper 吃满 CPU 数小时）============
# 辉哥 2026-09-09 规则：≤5分钟 走本地 Whisper，>5分钟 走百度短语音识别。
# 百度只需要 API_KEY + SECRET_KEY（无需 AppID），token 用 client_credentials 拿。
# 长音频按 55s/块 切分逐块识别再拼；短语音单次限 60s，取 55 留余量。
BAIDU_ASR_KEY = os.environ.get("WX_CHANNEL_BAIDU_ASR_KEY", "")
BAIDU_ASR_SECRET = os.environ.get("WX_CHANNEL_BAIDU_ASR_SECRET", "")
BAIDU_URL = "https://vop.baidu.com/server_api"
BAIDU_TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
BAIDU_CHUNK_SECONDS = 55
BAIDU_DEV_PID = 1537  # 普通话（有标点）
BAIDU_SAMPLE_RATE = 16000
BAIDU_BYTES_PER_SAMPLE = 2
DURATION_SPLIT_SEC = 300  # 分界：<=300 本地 Whisper；>300 百度


def get_baidu_token() -> str:
    """用 client_id/client_secret 拿百度 access_token（无需 AppID）。"""
    params = {
        "grant_type": "client_credentials",
        "client_id": BAIDU_ASR_KEY,
        "client_secret": BAIDU_ASR_SECRET,
    }
    url = f"{BAIDU_TOKEN_URL}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    if "access_token" not in data:
        raise RuntimeError(f"百度 token 获取失败: {data}")
    return data["access_token"]


def _baidu_recognize_chunk(chunk: Path, token: str, idx: int) -> str:
    """识别单块 55s pcm，返回文本。"""
    headers = {"Content-Type": f"audio/pcm;rate={BAIDU_SAMPLE_RATE}"}
    url = f"{BAIDU_URL}?dev_pid={BAIDU_DEV_PID}&cuid=wx_channel&token={token}"
    req = urllib.request.Request(url, data=chunk.read_bytes(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("err_no") == 0:
        result = data.get("result") or []
        if result and isinstance(result[0], dict):
            # result_type 词级时间戳，这里只取词文本拼成整句
            ws = result[0].get("words_result", [])
            return "".join(w.get("word", "") for w in ws)
        if result:
            return str(result[0])
    print(f"    [百度 chunk {idx}] err_no={data.get('err_no')} err_msg={data.get('err_msg','')}", file=sys.stderr, flush=True)
    return ""


def transcribe_baidu(audio: Path) -> str:
    """把 mp3 转 16k 单声道 pcm，按 55s 切块逐块识别，拼出整段文本。"""
    if not BAIDU_ASR_KEY or not BAIDU_ASR_SECRET:
        raise RuntimeError("未配置百度 key（WX_CHANNEL_BAIDU_ASR_KEY/SECRET）")
    token = get_baidu_token()
    ffmpeg = str(FFMPEG_DIR / "ffmpeg.exe")
    with tempfile.TemporaryDirectory(prefix="baidu_asr_") as tmp:
        tmp_dir = Path(tmp)
        pcm = tmp_dir / "full.pcm"
        subprocess.run(
            [ffmpeg, "-y", "-i", str(audio), "-vn", "-ac", "1", "-ar", str(BAIDU_SAMPLE_RATE),
             "-f", "s16le", "-acodec", "pcm_s16le", str(pcm)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        chunk_bytes = BAIDU_CHUNK_SECONDS * BAIDU_SAMPLE_RATE * BAIDU_BYTES_PER_SAMPLE
        texts = []
        idx = 0
        with open(pcm, "rb") as f:
            while True:
                data = f.read(chunk_bytes)
                if not data:
                    break
                if len(data) < BAIDU_SAMPLE_RATE * BAIDU_BYTES_PER_SAMPLE // 2:
                    break
                idx += 1
                out = tmp_dir / f"chunk_{idx:04d}.pcm"
                out.write_bytes(data)
                texts.append(_baidu_recognize_chunk(out, token, idx))
                time.sleep(0.3)
        return "\n".join(t for t in texts if t)


def get_duration_sec(media: Path) -> float:
    """用 ffprobe 测音频时长（秒）。"""
    try:
        out = subprocess.run(
            [str(FFPROBE), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(media)],
            capture_output=True, text=True, timeout=30,
        )
        return float(out.stdout.strip() or 0)
    except Exception:
        return 0


def _whisper_worker(audio_str: str, queue):
    """子进程内跑本地 Whisper 推理，结果经 queue 传回——可被父进程超时强杀。"""
    try:
        import whisper  # openai-whisper
        cache = Path.home() / ".cache" / "whisper" / f"{MODEL_NAME}.pt"
        if cache.exists():
            model = whisper.load_model(str(cache))
        else:
            model = whisper.load_model(MODEL_NAME)
        res = model.transcribe(
            audio_str,
            language=LANG,
            initial_prompt=PROMPT,  # 关键：让英文专有词按原词切分，避免被中文同音化
            fp16=False,             # 兼容 CPU / 稳定性优先（精准 > 速度）
            condition_on_previous_text=True,
            verbose=False,
        )
        queue.put(("ok", (res.get("text") or "").strip()))
    except Exception as e:
        queue.put(("err", repr(e)))


def transcribe_whisper_local(audio: Path, dur: float) -> str:
    """本地 Whisper 转写，带超时强杀：超时 terminate 子进程，绝不无限等待。

    普通线程杀不掉 Python 推理（会继续烧 CPU），所以放子进程由父进程 join(timeout)+terminate。
    短音频正常几十秒~2分钟；超时上限 = 音频时长×2+60，封顶 7 分钟，超时即强杀。
    """
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=_whisper_worker, args=(str(audio), q), daemon=True)
    p.start()
    timeout = min(max(dur * 2 + 60, 120), 420)
    p.join(timeout)
    if p.is_alive():
        p.terminate()
        try:
            p.join(5)
            if p.is_alive():
                p.kill()
                p.join(1)
        except Exception:
            pass
        print(f"[Whisper] ⏰ 本地转写超时(>{timeout:.0f}s)已强杀: {audio.name}", file=sys.stderr, flush=True)
        return ""
    try:
        status, payload = q.get(timeout=5)
    except Exception:
        return ""
    if status == "err":
        raise RuntimeError(payload)
    return payload


def transcribe(audio: Path, quiet: bool = False) -> str:
    dur = get_duration_sec(audio)
    engine = "baidu" if dur > DURATION_SPLIT_SEC else "whisper"
    if not quiet:
        print(f"[转写] {audio.name} | 时长 {dur:,.0f}s | 引擎：{'百度' if engine == 'baidu' else '本地Whisper'}", flush=True)
    if engine == "baidu":
        return transcribe_baidu(audio)
    if not quiet:
        print(f"[Whisper] 识别 {audio.name} | 模型 {MODEL_NAME}（带超时强杀保底）", flush=True)
    return transcribe_whisper_local(audio, dur)


def write_md(audio: Path, text: str) -> None:
    title = audio.stem
    author = audio.parent.name
    content = (
        f"# {title}\n\n"
        f"- **作者**：{author}\n"
        f"- **来源**：蝴蝶号\n"
        f"- **视频文件**：`{audio.with_suffix('.mp4').name}`\n\n"
        f"---\n\n"
        f"## 逐字稿\n\n"
        f"{text}\n"
    )
    audio.with_suffix(".md").write_text(content, encoding="utf-8")


def process_single(audio: Path) -> int:
    """处理单个 mp3，返回 exit code。供 Go 后端调用，静默。"""
    if not audio.exists():
        print(f"[错误] 音频不存在: {audio}", flush=True)
        return 1
    if not FFPROBE.exists():
        print(f"[错误] 找不到 ffprobe: {FFPROBE.parent}", flush=True)
        return 1
    out_md = audio.with_suffix(".md")
    if out_md.exists():
        print(f"[跳过] md 已存在: {out_md.name}", flush=True)
        return 0
    print(f"[转文字] {audio.name}", flush=True)
    try:
        text = transcribe(audio, quiet=True)
    except Exception as e:
        print(f"[转文字] [FAIL] 识别失败：{e}", flush=True)
        return 1
    if not text.strip():
        print(f"[转文字] [FAIL] 识别结果为空", flush=True)
        return 1
    write_md(audio, text)
    print(f"[转文字] [OK] 完成 ({len(text)} 字)", flush=True)
    return 0


def process_batch() -> None:
    """批量扫描模式，供用户手动双击运行。"""
    if not FFPROBE.exists():
        print(f"[错误] 找不到 ffprobe: {FFPROBE.parent}")
        sys.exit(1)
    if not INPUT_DIR.exists():
        print(f"[错误] 找不到输入目录: {INPUT_DIR}")
        sys.exit(1)
    mp3s = sorted(INPUT_DIR.rglob("*.mp3"))
    if not mp3s:
        print(f"[提示] {INPUT_DIR} 下没有 mp3")
        return
    print(f"找到 {len(mp3s)} 个音频")
    print("=" * 60)
    ok, skip, fail = 0, 0, 0
    for i, audio in enumerate(mp3s, 1):
        out_md = audio.with_suffix(".md")
        print(f"[{i}/{len(mp3s)}] {audio.parent.name}/{audio.name}")
        if out_md.exists():
            print("    已存在，跳过")
            skip += 1
            continue
        try:
            text = transcribe(audio, quiet=False)
        except Exception as e:
            print(f"    [FAIL] 失败：{e}")
            fail += 1
            continue
        if text.strip():
            write_md(audio, text)
            print(f"    [OK] 完成（{len(text)} 字）\n")
            ok += 1
        else:
            print(f"    [FAIL] 识别结果为空\n")
            fail += 1
    print("=" * 60)
    print(f"完成：{ok} 个成功, {skip} 个跳过, {fail} 个失败")


def main() -> None:
    parser = argparse.ArgumentParser(description="mp3 音频用本地 Whisper 转 md 逐字稿")
    parser.add_argument("--file", type=str, default=None, help="仅处理单个 mp3 文件（Go 后端调用用，静默无交互）")
    args = parser.parse_args()
    if args.file:
        sys.exit(process_single(Path(args.file)))
    else:
        try:
            process_batch()
        finally:
            input("\n按回车键关闭...")


if __name__ == "__main__":
    main()
