---
name: rebuild-go-project-find-build-recipe-first
description: "改需重编译的Go项目前,先找原作者构建脚本/配方(docs/BUILD.md,scripts/*.ps1),别裸go build瞎撞;更别删能用的exe"
metadata:
  type: feedback
---

# 改需要重编译的 Go 项目：先找构建配方，再动手

**教训来源**：蝴蝶号下载助手（wx_video-channel）项目。要修"原始视频解密"，JS 修复已写好，但因为 JS 是 `go:embed` 烧死进 exe，必须重编译。当时我**没先找原作者的构建配方就裸 `go build`**，撞上 sqlite 冲突编不出来，然后**错误地把原来能用的 exe 删了**，导致工具一度没法用,折腾很久才恢复。

**Why**：
1. Go 项目的编译往往有**特定配方**（`-ldflags`、`-mod=vendor`、`-tags`、CGO、Mingw 路径、`-extldflags`）。裸 `go build` 用默认参数，经常触发依赖/链接冲突。
2. 作者通常把配方放在 **`docs/BUILD.md`**、**`Makefile`、`scripts/build-*.ps1`/`build.sh`**、`.github/workflows/`。下手前 30 秒翻一下，能省几十分钟。
3. **删能用的 exe 是最大错误**。重编译不确定能成功时，绝不删/覆盖现有产物；先备份到 `.trash/`（三份），确认编译成功再替换。

**How to apply**：
- 动 Go 项目源码前：先 `ls docs/BUILD.md scripts/*.sh *.ps1 Makefile .github/workflows/`，读构建文档 + 构建脚本的 `go build` 命令，**照它的参数编**。
- 编完全不确定能否成功时，**先编到临时名如 `/tmp/xxx.exe`**，验证产物体积/功能 OK 再替换正式名，绝不先删正式产物。
- 替换 exe 前备份；涉及正在运行的 exe，先确认进程身份（是否提权 protected、是否有守护脚本自动重启），别急着 kill。
- 编译环境路径（Go/gcc 很可能不在系统 PATH）：先 `which go`、`go env GOMODCACHE/GOCACHE`、找 gcc；没有就查 `~/sdk`、`~/winlibs` 等用户级安装目录。
- 具体配方见 [[wx-channel-build-env]]。

## 相关记忆
- [[wx-channel-build-env]]（编译配方）
- [[wx-channel-decrypt-fix]]（解密根因）
