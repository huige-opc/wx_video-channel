# CLAUDE.md — 蝴蝶号下载助手 (wx_video-channel) 项目规则

本项目：`D:\AI_bian_cheng\trae\tools\wx_video-channel`。一个微信视频号/蝴蝶号下载+转录工具。

## 编译（改源码后必须重编译才生效）

- **JS 注入脚本是 `go:embed` 烧死在 exe 里**，改磁盘 `internal/assets/inject/*.js` **不会生效**，必须重编译 `蝴蝶号下载助手.exe`。
- **唯一能编译成功的命令**（源码 go.mod 自带 mattn + crawshaw 两套 C sqlite 冲突，裸 `go build` 会链接报错）：

```bash
export PATH="/c/Users/LH/sdk/go1.26.2/bin:/c/Users/LH/winlibs/mingw64/bin:$PATH"
export CGO_ENABLED=1
export CC="/c/Users/LH/winlibs/mingw64/bin/gcc.exe"
cd /d/AI_bian_cheng/trae/tools/wx_video-channel
go build -mod=mod "-ldflags=-s -w -extldflags -Wl,--allow-multiple-definition" -o 蝴蝶号下载助手.exe .
```

- `-Wl,--allow-multiple-definition` 是关键：让两套 sqlite 共用同一实现，绕过符号冲突。实测不破坏下载功能。
- 编译环境：Go `C:\Users\LH\sdk\go1.26.2`；gcc `C:\Users\LH\winlibs\mingw64\bin\gcc.exe`；CGO_ENABLED=1。系统 PATH 无 Go/gcc，需手动 export。

## 原始视频"下载0%失败"判据（先于解密排查）

**同视频分辨率能下、原始档 0% 就 `download task failed`** → 大概率是前端砍了 CDN 签名参数，**不是解密**。判据见 `memory/wx-channel-original-url-strip-fix.md`：对比日志 `[视频信息]`(完整URL) vs `[视频链接]`(实际下载URL)，若后者丢了 `basedata/sign/web/extg/svrbypass` → 是 `download.js __wx_channels_build_original_video_url__` 砍参。修法：保留全部参数只删 `X-snsvideoflag`。

## 原始视频解密（重要）

- **原始视频（原始档）**：微信加密，需解密。**分辨率/画质档**：明文不需解密。
- feed 里有两个 key：`media.decodeKey`（老/常无效）vs `media.decryptKey`（真实）。**必须用 `decryptKey`**。
- 单视频路径：`internal/assets/inject/utils.js` format_feed type===4，改 `key: media.decodeKey || media.decryptKey || ""`。
- 批量路径（batch_download.js）原本已对，含 `decodeKey || decryptKey`。

## 微信升级加密协议判据（再遇解密失败先看这个）

- 看日志 `[视频信息]` 行 URL 里的 **`extg=`**：`8f0000`（老）vs `10f0000`（新协议）。
- 看 **`basedata=`** 内嵌的 `xWTxxx` 规格：出现新规格（如 xWT113）即协议升级。
- 若又报 `解密失败: header validation failed` 且 `extg` 比上次更高 → **微信又升协议**，不是代码问题，需重新抓 `decryptKey`。

## 权限坑

- `start.vbs` 用 runas **提权管理员启动** exe → 普通权限 `Stop-Process` 杀不掉，需提权。
- `guard.vbs` 是守护进程（微信活着→下载助手死→自动重启）。**不先杀 guard 就杀主进程会死循环重启**。
- 用户注销/退出微信后，提权进程随之退出，文件锁释放，普通 `cp -f` 即可替换。
- 替换/删除 exe 前**必先备份**到 `.trash/`。

## 完整经验备份

详见项目 `memory/` 下的记忆文件（编译/解密/根因/判据），重点见：
- 编译环境与配方：`memory/wx-channel-build-env.md`
- 解密机制与修复根因：`memory/wx-channel-decrypt-fix.md`
- 通用教训（先找构建配方）：`memory/rebuild-go-project-find-build-recipe-first.md`
