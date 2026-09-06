---
name: wx-channel-build-env
description: 蝴蝶号下载助手(wx_video-channel)项目的 Go 编译环境路径、权限坑、sqlite冲突绕过配方与原始档解密修复
metadata:
  type: project
---

# 蝴蝶号下载助手 (wx_video-channel) 编译环境 & 原始档解密

项目根：`D:\AI_bian_cheng\trae\tools\wx_video-channel`（源码+go.mod+主入口 main.go 都在此）
产物：`蝴蝶号下载助手.exe`（46MB）

## 编译环境（路径全部实测确认，2026-09-06）

- **Go 编译器**：`C:\Users\LH\sdk\go1.26.2`（go 命令在 `/c/Users/LH/sdk/go1.26.2/bin/go`）
  - GOROOT=`C:\Users\LH\sdk\go1.26.2`
  - GOMODCACHE=`C:\Users\LH\go\pkg\mod`
  - GOCACHE=`C:\Users\LH\AppData\Local\go-build`
- **gcc / MinGW-W64**：`C:\Users\LH\winlibs\mingw64\bin\gcc.exe`（v16.1.0, x86_64-ucrt-posix-seh）
- **注意**：用户系统 PATH 里**没有** Go 和 gcc，编译时需手动 `export PATH="/c/Users/LH/sdk/go1.26.2/bin:/c/Users/LH/winlibs/mingw64/bin:$PATH"`
- **必须 CGO_ENABLED=1**（SunnyNet 的 nfapi/iphlpapi/CrossCompiled 子包靠 CGO，不开会报 build constraints exclude all Go files）
- 每次编译前设 `export CC="/c/Users/LH/winlibs/mingw64/bin/gcc.exe"`
- `go mod tidy` 会失败（`asr_7pm20quv` 目录权限错误，7-13 遗留），但**不影响 go build**

## 编译命令（唯一能成功的配方）

⚠️ 项目 go.mod **自带两套 C sqlite 冲突**：`mattn/go-sqlite3`（工具自己的数据库 internal/database 用）+ `go-llsqlite/crawshaw`（经 gopeed→torrent/storage 传递引入）。两套都定义 `sqlite3_*` C 符号 → 裸 `go build` 链接报重复定义。

**绕过方案：GNU ld 允许重复定义，让两套共用同一份 sqlite 实现：**

```bash
export PATH="/c/Users/LH/sdk/go1.26.2/bin:/c/Users/LH/winlibs/mingw64/bin:$PATH"
export CGO_ENABLED=1
export CC="/c/Users/LH/winlibs/mingw64/bin/gcc.exe"
cd /d/AI_bian_cheng/trae/tools/wx_video-channel
go build -mod=mod "-ldflags=-s -w -extldflags -Wl,--allow-multiple-definition" -o 蝴蝶号下载助手.exe .
```

- `-ldflags=-s -w`：去符号表+调试信息（作者 BUILD.md 推荐，省 30-40% 体积）
- `-Wl,--allow-multiple-definition`：**关键**，绕过双 sqlite 符号冲突。实测编译+下载+解密+ffprobe 全正常，不破坏 gopeed 下载功能。
- 原作者 `build-variants.ps1` 用 `-mod=vendor -extldflags '-static'`，但**项目无 vendor/ 目录**，此配方在本机跑不了（会报 go.mod has no vendor）。

## 权限坑（重要！）

- `start.vbs` 用 `ShellExecute ... "runas"` **提权管理员启动** exe → 进程是管理员权限，**普通权限 `Stop-Process` 杀不掉**
- `guard.vbs` 是守护进程：微信活着→下载助手死了→自动重启。**不先杀 guard 就杀主进程会死循环重启**
- 杀守护：`Stop-Process -Id <guard的wscript PID>`；停主进程需管理员。
- 分类器(Claude Code auto mode)会拦截"提权杀用户进程+覆盖exe"，需用户明确授权或手动停。
- 用户注销/退出微信后，提权进程随之退出，文件锁释放，普通 `cp -f` 即可替换。

## 备份习惯
- 旧 exe 三重备份在 `.trash/`：`蝴蝶号下载助手.exe.bak-20260906_143100`(14:31)、`.bak-running-20260906_144934`(14:49)、`.bak_20260906_134201`(13:42)。含跑起来的运行版原样备份。
- 删除/替换 exe 前必先备份；备份整个目录恢复。

## 相关记忆
- [[wx-channel-decrypt-fix]]（解密根因）
- [[rebuild-go-project-find-build-recipe-first]]（通用教训）
