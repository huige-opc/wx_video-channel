---
name: wx-channel-decrypt-fix
description: "蝴蝶号原始视频解密失败根因=单视频路径用错decodeKey,应优先decryptKey;微信加密协议升级判据;修复方式与验证链路"
metadata:
  type: project
---

# 蝴蝶号 原始视频解密修复（decodeKey vs decryptKey）

项目：`D:\AI_bian_cheng\trae\tools\wx_video-channel`（蝴蝶号下载助手）

## 下载档位机制（分清）

- **原始视频（原始档）**：微信加密的，需要解密。下载菜单"原始视频" → 走这个。
- **分辨率/画质档**：明文，不需要解密。菜单里的"画质"选项。
- 工具里"原始视频使用单连接模式"=`downloadVideoModeOriginal`。

## 根因（结论）

微信 feed 响应里**有两个 key 字段**：
- `media.decodeKey`（值如 809270577）——**错的**
- `media.decryptKey`（真实解密 key）——**对的**

**单视频下载路径只用了 `decodeKey`，漏掉了 `decryptKey`** → feeding 错 seed 给 WASM/后端 → XOR 出乱码 → header 校验失败："decrypted header validation failed: header does not look like a valid media stream"。

**证实：** 用 `decodeKey=809270577` 喂微信官方 `wasm_video_decode.wasm`（WxIsaac64），解 `enc_test.mp4` 得到 ftyp/moov/mdat 全找不到 = 乱码。真正的 key 是 `decryptKey`。

## 为什么是"今天才开始失败"——微信加密协议升级了（重要判据）

**不是从第一天就不能下载。** 日志对比（同是原始档解密）：

| | URL 里 `extg` | `basedata` 里的规格 | `decodeKey` | 结果 |
|---|---|---|---|---|
| 7-10 ~ 7-11（旧exe） | `8f0000`（老） | xWT156/xWT157/xWT158 | 350588265 | ✅ 解密成功 |
| 9-6（新exe前） | `10f0000`（新） | xWT111/xWT112/**xWT113** | 809270577 | ❌ header validation failed |

**结论：微信在 9-6 前把视频加密协议升级了**（`extg` 8f0000→10f0000，新增 xWT113 等规格），老 exe 用固定 `decodeKey`（如 809270577）解不动新型视频。真正解 key 是跟着每次 feed 动态返回的 `media.decryptKey`。

**判据（下次一眼判断是否微信又升级了协议）——对比日志里 `[视频信息]` 行的 URL：**
- 看 `extg=8f0000`（老，decodeKey 或可用）vs `extg=10f0000`（新，必须 decryptKey）
- 看 `basedata=` 里内嵌的 `xWTxxx` 规格：老视频偏高版本号，新视频出现 xWT113 这类新规格即升级
- 若又出现 `解密失败: header validation failed` 且 URL `extg` 比上次更高 → 不是代码问题，是微信又升协议，需重新抓 `decryptKey`（或重新读 feed 确认 key 字段）

## 修复点（git 37cddb7）

1. `internal/assets/inject/utils.js`（format_feed type===4 分支）：`key: media.decodeKey || media.decryptKey || ""`，并加 `decryptKey` 字段 + 上报 `__wx_log('🧩 [decrypt] decodeKey<...> decryptKey<...>')`
2. `internal/assets/inject/profile.js`（live_replay 分支）：同样 `media.decodeKey || media.decryptKey`
3. `internal/assets/inject/decrypt.js`：加 hook `window.Module.WxIsaac64` 抓微信播放真实 seed（`__wx_real_decrypt_seed`），上报 `🔑 [seed_hook]`
4. `batch_download.js` 已原本用 `decodeKey || decryptKey`（多视频路径本来就对），单视频路径补齐即可

## 下载→解密链路（代码位置）

- `internal/handlers/upload.go:1353` `needDecrypt := req.Key != ""`（带 Key 就解密）
- `upload.go:1401` 起 goroutine：`1410` Gopeed 下载 → `1447` `gopeedService.DownloadSync` → **`1480 if needDecrypt` → `1482` `utils.DecryptFileInPlace(actualPath, req.Key,...)`**
- `internal/utils/crypto_helper.go`：`DecryptFileInPlace` 只 XOR 前 131072 字节再验 header；`ParseKey` 用 `strconv.ParseUint(key,10,64)`
- `internal/handlers/batch.go:776` 批量下载 `needDecrypt := task.Key != "" || (DecryptorPrefix...`，`batch.go:683` 原始档单连接
- JS 是 `go:embed` 烧死在 exe 里（`script.go:204` `string(h.utilsJS)`），**改磁盘 JS 无效，必须重编译**

## 验证成功（2026-09-06 实测）

批量下载一条原始档，日志全程成功：
```
📊 进度: 100.0% (27.57/27.57 MB)
🔐 [批量下载] 开始解密视频...
✓ [批量下载] 解密完成        ← 无 header validation 报错
✅ [Worker 0] 完成
```
ffprobe 验证：`format_name=mov,mp4,m4a`、`duration=220.5s`、文件头 `ftyp isom` @ offset 0 = **真 MP4**，抽音频+转文字成功。

## 排除的干扰项

- `download task failed`（某个视频报这错）= gopeed 对该链接/防盗链失败，**不是解密问题**，与修复无关（另一条白板视频案例）
- 新 exe 用 `--allow-multiple-definition` 编译**没有**破坏下载功能

## 编译配方

见 [[wx-channel-build-env]]：`-Wl,--allow-multiple-definition` 绕过双 sqlite 冲突。

## 相关记忆
- [[wx-channel-build-env]]（编译环境路径）
