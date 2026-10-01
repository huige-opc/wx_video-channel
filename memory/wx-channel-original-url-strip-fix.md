---
name: wx-channel-original-url-strip-fix
description: "蝴蝶号原始视频下载 0% 'download task failed' 根因=前端 build_original_video_url__ 砍掉 CDN 签名参数(basedata/sign/extg/svrbypass);分辨率档能下原始档不能,先对比两条下载 URL 完整性,别误判成解密问题"
metadata:
  type: project
---

# 蝴蝶号 原始视频下载 0% 失败（URL 被砍 CDN 签名参数）

项目：`D:\AI_bian_cheng\trae\tools\wx_video-channel`（蝴蝶号下载助手）

## 症状（判据：先看这个，别急着查解密）

**同一条视频：点"分辨率/画质档"能下成功；点"原始视频" 0% 就失败**，日志：
```
[视频下载] 使用 Gopeed 引擎: ...
[视频下载] 原始视频使用单连接模式
[视频下载] 进度: 0.00% (0.00/0.00 MB)
ERR ❌ [视频下载] 下载失败: download task failed   ← 下载阶段，根本没到解密
```

⚠️ **关键辨误区**：这也是一条"原始视频下载失败"，但**它不是解密失败**（`decrypt-fix` 记忆那个是 `header validation failed`，能下满 100% 才在解密挂）。这条是**下载 0% 就被拒**，两者根因完全独立，别混。

## 根因（铁证，2026-09-09）

**前端注入脚本 `download.js` 拼"原始视频"URL 时砍掉了 CDN 签名参数。**

- `internal/assets/inject/download.js` 的 `__wx_channels_build_original_video_url__`（约 L276）原来只保留 `encfilekey` + `token`，把 `basedata/sign/web/extg/svrbypass/svrnonce` 等**微信 CDN 签名校验参数全删**，重建 origin+pathname URL。
- CDN 校验这些签名 → 参数丢了 → **拒绝请求 → Gopeed 0% 失败**。
- 对比：**分辨率档**走 `__wx_channels_append_query_param__`（specUrl 完整 + `X-snsvideoflag=xWT111`）→ URL 完整 → 能下。**批量路径** `batch_download.js` 归一化时保留全部参数 → 也能下（02:43 曾下满 396MB）。

**判据（下次一眼定位）**：抓日志里同一次下载的 `[视频信息]`(完整 URL) 和 `[视频链接]`(实际下载 URL) 对比——
- `[视频链接]` 里如果**没了** `basedata=.../sign=.../extg=.../web=1/svrbypass=` → 就是被前端砍参了 → 下载必 0% 失败。
- 完整 URL（含这些参数）才能下。

## 修复（download.js，go:embed 烧死需重编译）

`__wx_channels_build_original_video_url__` 改为：**保留全部原参数，仅删 `X-snsvideoflag` 档位标记**（与后端 `internal/handlers/upload.go` 的 `normalizeOriginalVideoURL` 逻辑对齐——后端那条本来就是"仅移除 original 标记，其余参数全部保留"）。

```js
var parsed = new URL(source);
parsed.searchParams.delete('X-snsvideoflag');   // 其余 basedata/sign/extg/svrbypass... 全保留
return parsed.toString();
```

- 改动 JS 后**必须重编译**（JS 是 go:embed 烧进 exe），配方见 [[wx-channel-build-env]]。
- 编译前先 `stop.vbs` 停（会先杀 guard.vbs 再提权杀主 exe），exe 先备份 `.trash/`。

## 验证成功（2026-09-09 实测）

单文件"原始视频"下载日志全程成功：
```
[视频链接] URL=...encfilekey=...&token=...&basedata=CAMSBn...&sign=...&web=1&extg=4f0000&svrbypass=...  ← 参数完整
进度: 100.00% (396.01/396.01 MB)
🔐 [视频下载] 开始解密...
✓ [视频下载] 解密完成
✓ [视频下载] 视频已保存 [已解密]
```
ffprobe 验证：`h264 1920x1080 + aac`，415MB 原始档。

## 相关记忆
- [[wx-channel-decrypt-fix]]（同症状另一根因：能下满但解密 header 校验失败，decodeKey/decryptKey）
- [[wx-channel-build-env]]（编译配方/停启）
