# skill 文档同步变更记录（2027-01-01）

- 仓库：`D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui`（`main`）
- 同步时间：2027-01-01 12:19
- 同步内容：仓库 `skill/SKILL.md`、`skill/manifest.yaml` → 本机已安装技能包 `C:/Users/DELL/.workbuddy/skills/wechat-file-organizer/`
- 触发：核查「需要更新 skill 吗」时发现已安装包文档滞后于仓库

## 一、核查结论

1. **功能 / 脚本无需更新**：本轮改动 `27d36f0`（行尾守卫）、`6d17474`（build_wheel）、`069edf9`（main.py 无 Tk 启动修复）、`5ba22a3`（PRD 口径）、`0a8ddf8`（一页说明）均未触及 14 个共享模块；`main.py` 修复属 GUI 入口，无头 skill 不经过。
2. **脚本已一致**：`web-manager/` 14 个共享模块与已安装 `scripts/` 逐字节一致（14/14）：alias、invoice、monthly_close、pathguard、pdfocr、pdfout、reimburse_templates、share、v2strings、vault、web_app、web_app_v2、web_style、wechat_manager；`i18n.py`、`web_ui.py` 按设计各端独有，`make_launcher.py`、`organize.py` 为 skill 独有。
3. **文档滞后**：已安装 `SKILL.md`、`manifest.yaml` 仍停在 **713 例**旧口径（00:15 版本），仓库 `skill/` 已在 `8f38f68`（01:24）升到 **740 例**并补三件套描述——此前 `8f38f68` 只同步了 scripts，漏了两份文档。

## 二、本次同步内容

| 文件 | 变更前（已安装） | 变更后（= 仓库 `skill/`） |
|------|------------------|---------------------------|
| `SKILL.md` | 41,384 B，713 例；缺三件套 | 41,464 B，740 例；SHA-256 `363a938d…` |
| `manifest.yaml` | 8,196 B，713 例；缺三件套 | 8,292 B，740 例；SHA-256 `129b4113…` |

- `SKILL.md` 两处：第 36 行测试口径 713→740；第 148 行「自带测试套件（740 例…）」补「检索命中页定位、报销包图片附件并入与汇总 PDF 财务口径」。
- `manifest.yaml` 第 8 行 description 末段：713→740，补「检索命中页定位、报销包图片附件并入与汇总 PDF 金额大写/附件清单页」。
- 方式：`shutil.copyfile` 二进制复制，未改动 scripts。

## 三、复核

- `diff -q` 两份文档：与仓库 `skill/` 完全一致（SHA-256 相同：`363a938db67f1e3ea3443b6827fd5c8a63ea7ad31cca1c50dd88bcb5a6155c9a` / `129b4113c2325d20c87e63f4f1ce40174acdb8af819dac5057722a8fddf1dfd3`）。
- 共享模块 14/14 逐字节一致未受影响。
- 仓库无文件改动、无新提交需求；本次同步仅发生在本地已安装目录（该目录不是 git 仓库，不入库）。

## 四、备注

- 已安装技能包升级时，除同步 `scripts/` 外需一并同步 `SKILL.md`、`manifest.yaml`，避免再次出现脚本 740 / 文档 713 的漂移。
- 本记录为纯文档留痕，后续版本口径变更以仓库 `skill/` 为源头。
