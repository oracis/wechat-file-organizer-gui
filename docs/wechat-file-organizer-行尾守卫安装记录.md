# 行尾守卫（--install-hook）安装记录

- 仓库：`D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui`（origin `git@github.com:oracis/wechat-file-organizer-gui.git`，分支 `main`）
- 引入提交：`27d36f0`「工具：新增行尾守卫 check_eol.py + .editorconfig，根治 CRLF 漂移」
- 安装时间：2027-01-01 01:32（首次）／01:38／01:39（两次复跑确认）
- 记录人：WorkBuddy

## 一、目的

把仓库文本文件的行尾漂移拦在提交之前：

1. 工作区文件被带 CRLF 的编辑器或脚本写入后，git 索引仍是 LF，`git status` 显示干净（add 时静默归一，只留 warning），漂移要到打包逐字节核验或双端一致性检查才暴露；
2. `.git/hooks/pre-commit` 调 `scripts/check_eol.py` 直接扫工作区字节，发现含 CR 的受管文本文件即 `exit 1` 拦截提交；
3. 配合本地 `core.safecrlf=true`，`git add` 带 CRLF 的文本文件直接 `fatal`。

## 二、安装前前提（缺一不可）

| # | 前提 | 当前状态 | 是否入库 |
|---|------|----------|----------|
| 1 | `.gitattributes` 规定 `* text=auto eol=lf`、`*.bat -text` | 已有 | 入库 |
| 2 | `scripts/check_eol.py`（仅标准库，含 `--fix` / `--install-hook`） | 已有，144 行 | 入库（27d36f0） |
| 3 | `.editorconfig`（编辑器层 `end_of_line=lf`，`*.bat` 为 `crlf`） | 已有 | 入库（27d36f0） |
| 4 | 本地 `core.autocrlf=false`、`core.safecrlf=true` | 已设 | **不入库**（`.git/config`） |
| 5 | `.git/hooks/pre-commit` 行尾闸门 | 本次安装 | **不入库**（`.git/hooks/`） |

## 三、安装步骤与实跑输出

在仓库根目录执行：

```bash
cd D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui
python scripts/check_eol.py --install-hook
```

首次安装（01:32）输出：

```
[OK] 已安装 pre-commit 行尾闸门：D:\WorkBuddy\2026-12-09-15-17-24\wechat-file-organizer-gui\.git\hooks\pre-commit
```

脚本做四件事：定位 `git rev-parse --git-path hooks` → 若已有不含 `check_eol.py` 的陌生 pre-commit 则拒绝覆盖并报错 → 用 `open(..., encoding="utf-8", newline="\n")` 写入钩子（显式 LF，避免 Windows 文本模式把 shebang 写成 `#!/bin/sh\r`）→ `chmod 0o755`。

钩子内容（494 B）：

```sh
#!/bin/sh
# 行尾闸门（由 scripts/check_eol.py --install-hook 生成）：工作区文本文件出现
# CRLF 漂移即拦截提交，先跑 python scripts/check_eol.py --fix 归一后再提交。
PYTHON=$(command -v python || command -v python3)
if ! "$PYTHON" scripts/check_eol.py; then
    echo "[pre-commit] 提交被拦截：工作区存在 CRLF 漂移文件。"
    echo "[pre-commit] 请先执行 python scripts/check_eol.py --fix 归一，再重新 git add 提交。"
    exit 1
fi
```

## 四、安装结果与复核

### 4.1 三次运行结果（幂等）

| 运行 | 时间 | 输出 | rc | 钩子文件 | check_eol.py |
|------|------|------|----|----------|--------------|
| 第 1 次 | 01:32（首次安装） | `[OK] 已安装 pre-commit 行尾闸门：…\.git\hooks\pre-commit` | 0 | `-rwxr-xr-x` 494 B | `[OK] 92 个受管文本文件均为 LF` |
| 第 2 次 | 01:38（复跑） | 同上 | 0 | `-rwxr-xr-x` 494 B | 同上，rc=0 |
| 第 3 次 | 01:39（复跑） | 同上 | 0 | `-rwxr-xr-x` 494 B | 同上，rc=0 |

复跑幂等：已有钩子内容含 `check_eol.py` 时直接覆盖为同一份内容，不重复追加、不影响其他钩子。

### 4.2 钩子目录现状（`ls -la .git/hooks/ | grep -v sample`）

```
-rwxr-xr-x 1 DELL 197121 1474 Dec 31 17:18 post-commit   ← 原有：自动推送 + 版本变更自动打包，未改动
-rwxr-xr-x 1 DELL 197121  494 Jan  1 01:39 pre-commit    ← 本次安装：行尾闸门
```

### 4.3 Shebang 字节检查

```
$ head -1 .git/hooks/pre-commit | od -c | head -2
0000000   #   !   /   b   i   n   /   s   h  \n
```

首行以 LF 结尾，未被写成 CRLF。

### 4.4 行尾基线

```
$ python scripts/check_eol.py
[OK] 行尾检查通过：92 个受管文本文件均为 LF
```

（`git ls-files --eol`：91 个 `i/lf w/lf` + 3 个 `.bat` 的 `i/crlf w/crlf`（`-text` 设计如此）+ 1 个二进制；零漂移。）

## 五、闸门有效性验证（安装前后已实测）

| 场景 | 操作 | 预期 | 实测结果 |
|------|------|------|----------|
| 新增 CRLF 文本文件 | `printf 'x = 1\r\n' > _eol_probe.py && git add _eol_probe.py` | 被 `core.safecrlf=true` 拒绝 | `fatal: CRLF would be replaced by LF in _eol_probe.py`，rc=128，探针随后删除 |
| 工作区漂移提交 | 临时把 `README.md` 全量转 CRLF 后 `git commit` | 被 pre-commit 拦截 | 输出 `[FAIL] 发现 1 个文本文件工作区含 CR…README.md` + `[pre-commit] 提交被拦截…`，rc=1 |
| 漂移修复 | `python scripts/check_eol.py --fix` | 归一后放行 | `[FIX] README.md -> LF`，`[OK] 已归一 1 个文件…均为 LF`；`git add README.md` 后 `git status` 干净，提交正常通过 |

## 六、换机 / 重新 clone 后的重装清单

1. `python scripts/check_eol.py --install-hook`
2. `git config core.autocrlf false`
3. `git config core.safecrlf true`
4. `python scripts/check_eol.py` 确认输出 `[OK]` 且退出码 0

## 七、回滚方式

- 卸钩子：删除 `.git/hooks/pre-commit`（不影响 `post-commit` 的自动推送/自动打包）；
- 退本地配置：`git config --unset core.safecrlf`、`git config --unset core.autocrlf`；
- 若需连脚本一并撤掉：`git revert 27d36f0`（会同时撤掉 `.editorconfig`，按需）。

## 八、日常使用备忘

- 提交被拦时：`python scripts/check_eol.py --fix` → 重新 `git add` → 再提交；
- 写文件约定：Python 写文本/钩子/清单必须 `newline="\n"`；复制文件用 `shutil.copyfile` / `copy2`（二进制不转换）；
- 临时绕过闸门：`git commit --no-verify`（不建议；仅用于明确知情的紧急场景）。

## 附：2027-01-01 `.bat` 编码统一 UTF-8（行尾仍 CRLF）

- 按「中文文件按 UTF-8 写」约定，3 个 `.bat` 现全部 UTF-8（无 BOM）+ CRLF + `chcp 65001`；`build.bat` 原本即 UTF-8 + CRLF，另两个由 GBK + `chcp 936` 转换；`make_launcher.py`（仓库与已安装技能包两处）生成 UTF-8/CRLF；`test_08_frontend.py` 规范断言同步为 UTF-8 + 纯 CRLF + `chcp 65001`。
- 行尾不变：cmd.exe 解析「LF + 多字节中文」会截断崩坏，故含中文 `.bat` 必须保留 CRLF；所有非 `.bat` 文本文件仍为 UTF-8 + LF。
