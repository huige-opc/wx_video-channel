---
name: wx-channel-transcribe-rule
description: "蝴蝶号转写引擎规则(辉哥2026-09-09拍板)=≤5分钟本地Whisper、>5分钟百度短语音;本地transcribe.py按时长分派;百度只需API_KEY+SECRET_KEY无AppID;百度识别中文夹英文AI→哎呀识别差"
metadata:
  type: project
---

# 蝴蝶号 转写引擎分派规则（辉哥 2026-09-09 拍板）

项目：`D:\AI_bian_cheng\trae\tools\wx_video-channel`（蝴蝶号下载助手）

## 规则（写在 config.yaml / transcribe.py）

**转写引擎按音频实测时长自动选：`≤300秒` 本地 Whisper，`>300秒` 百度短语音识别。**

- 触发背景：本地 Whisper `large-v3-turbo` 跑 27 分钟长音频，**CPU 满核数小时**（无 NVIDIA 独显，仅 Intel iGPU 2GB），观感像死循环。辉哥定此规则：短音频本地跑得快且准；**长音频必须走云端，别让 CPU 被绑架**。
- 代码：`transcribe.py` 的 `transcribe()` 先用 `get_duration_sec()`(ffprobe) 测时长 → `DURATION_SPLIT_SEC=300` 分界 → 调 `transcribe_baidu()` 或本地 Whisper。**>300s 绝不加载 Whisper 模型**（省内存/CPU）。
- **本地 Whisper 带超时强杀**（`transcribe_whisper_local`，辉哥 09-09 补的"怕死循环"保底）：本地转写放 **multiprocessing 子进程**，父进程 `join(timeout)`，超时上限 = 音频时长×2+60、封顶 420s，超时 `terminate()+kill()` 子进程——**普通线程杀不掉 Python 推理（仍在烧 CPU），必须进程级强杀**。实测 48s 音频 23s 转完，不误伤正常转写。
- ⚠️ multiprocessing 必须配 `if __name__=='__main__'` 保护（否则 Windows spawn 重新执行脚本顶层→嵌套报 "bootstrapping phase"）。Go 后端 `python transcribe.py --file` 已满足（末尾 main 保护）。

## 百度短语音引擎（transcribe_baidu）

- **接口**：`https://vop.baidu.com/server_api`，`dev_pid=1537`（普通话带标点）。**只需 `API_KEY + SECRET_KEY`，无需 AppID** —— token 用 `client_credentials` 拿（`client_id=API_KEY, client_secret=SECRET_KEY`）。
- **key 来源**：环境变量 `WX_CHANNEL_BAIDU_ASR_KEY/SECRET`（Go 后端 post_process_service.go 从 config.yaml 透传）；config.yaml 的 `baidu_asr_key/baidu_asr_secret` 就是这两值。
- **长音频切分**：ffmpeg 转 16k 单声道 pcm → 按 `55秒/块` 切 → 逐块识别（`result_type=1` 词级时间戳）→ 拼文本。27min ≈ 30 块，实测 ~2min 转完，几乎不占本地 CPU。
- **参考实现**：`tools/video/video-use-pro/helpers/baidu_transcribe.py`（现成可抄）。

## ⚠️ 质量折损（百度短语音固有短板）

**中文夹英文专有词识别差**，尤其高频核心词：
- `AI` → 整篇被识别成 `哎呀`（"学AI"→"学哎呀"、"AI能力"→"哎呀能力"）——最严重
- `飞书` → `飞输/飞狐/非疏` 多种同音变体
- `69元` → `69的爷爷`、`底层逻辑`→`底层罗`、`大变`→`大便`

这就是 transcribe.py 当初从百度换 Whisper 的原因（"Grooming 被听成考问我"）。**百度稿直接喂 AI 清洗会顺着错词继续错**。若某条长音频英文密集型多，清洗稿需人工复核，或考虑火山 ASR（见全局记忆 [[project-volc-asr-transcription]]）。

## ✅ 实测验证（2026-09-09）：百度稿 + 深度清洗 = 可用链路

用 27min 大圣视频实测：百度转出满篇"哎呀" → 跑 `clean.py`（deepseek-chat）后——
- **"哎呀"残留仅 2 处**（真实感叹词，如"哎呀，AI越来越强"，保留合理），其余全纠回"AI"
- "AI" 正确出现 96 次；还纠回"69的爷爷"→"69元"、"底层罗"→"底层逻辑"、"大便"→"大变"
- 清洗 prompt 第一行就写明「哎呀/ar/ai/Ai」→「AI」——**天生就是为纠百度稿准备的**，转写层用百度+清洗层纠错，整条链路质量达标。

**结论：不必为长音频换火山，百度引擎可放心保留**（转写快省CPU，清洗补齐英文词）。

## 现状
`auto_transcribe: false`（辉哥 09-09 因本地 Whisper 吃 CPU 关的）。**链路验证可用后，建议重新 `true`**——长音频走百度不耗 CPU、短音频本地，可放心自动转写。改 config 后需重启工具生效。

## 相关记忆
- [[wx-channel-decrypt-fix]] · [[wx-channel-original-url-strip-fix]] · [[wx-channel-build-env]]
