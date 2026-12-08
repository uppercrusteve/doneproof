# 上游

## OthmanAdi/planning-with-files

- 仓库: https://github.com/OthmanAdi/planning-with-files
- 许可: MIT（`gh api repos/OthmanAdi/planning-with-files` 返回 `license.spdx_id = MIT`，核对于 2026-12-09）
- 借鉴了什么:
  - 「完工判定必须是确定性的、不靠模型自评」这个立场，来自 `scripts/check-complete.sh` 的 `--gate` 分支
  - 用 SHA-256 锁文件内容、内容一变就报警的形状，来自 `scripts/attest-plan.sh`（它对 `task_plan.md` 做这件事，并对 hooks 输出 `[PLAN TAMPERED]`）
  - 判定条件要显式声明、opt-in 才生效（上游用 `<plan-dir>/.mode` 里的 `gate`）
- 没借鉴: 计划文件的多端注入、Stop hook 的 block 计数、phase 状态机、`PWF_*` 环境变量族。
- 是否搬代码: 否。上游是 POSIX sh，本项目是 Python；只沿用概念与命名习惯。

## elementalsouls/Claude-BugHunter

- 仓库: https://github.com/elementalsouls/Claude-BugHunter
- 许可: MIT（同上核对于 2026-12-09）
- 借鉴了什么: 判据挂在真实、可指认的实物上（它按漏洞类目挂已披露报告，README 自称 633 条「individually cited & auditable」）；
  本项目的对应做法是断言必须指向具体路径，且路径进印章。
- 没借鉴: 24 类漏洞分类学、165 个 skill、Burp MCP、报告模板。
- 是否搬代码: 否。

## 与已发布同批产物的分工

- `citecheck`（2026-12-02）核的是 `upstream.md` 里写到的上游文件指不指得开，走 `gh api`，管**外部来源真伪**。
- `doneproof` 核的是本地产物在断言通过后有没有变，走本地哈希，管**完工凭据**。两者不重叠。

## 命名与避让

与本机已装的 huashu-design、archify 无重名；与 `verify.py` 的职责分界是：
`verify.py` 是「开源前的一次性体检」，doneproof 是「任何阶段都能挂的完工凭据」，可独立用于别的流水线。
