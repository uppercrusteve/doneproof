# doneproof

「做完了」是这套东西里最便宜的一句话：一行 `grep`、一句自评、一个勾选框，都能让它成立。
但日志里写 `done` 的那一刻，产物长什么样、后来有没有被改过，没有任何凭据。
doneproof 把 done 变成**印章**：先过断言，再给产物算哈希，事后随时复查。

## 做什么

一个阶段要标 done，得先写一份 spec，用断言把「做完」说清楚，然后：

```bash
python -m doneproof check  examples/digest.spec.json   # 只判定，不盖章
python -m doneproof seal   examples/digest.spec.json   # 全过才写印章
python -m doneproof status examples/digest.spec.json   # 复查印章还算不算数
python -m doneproof reset  examples/digest.spec.json   # 撤销
```

印章落在 `.doneproof/<stage>.json`，里面是 spec 哈希、每条断言的结果、每个产物的 sha256 和 mtime。
`status` 会重新算哈希，出现三种情况就翻成 `stale`，并指名道姓：

- `artifact-drift:<path>` —— 产物盖完章又被改了
- `artifact-missing:<path>` —— 产物没了
- `spec-changed` —— 判定标准被改了（放宽门槛也算改）

这是关键设计：**印章锁的是产物，不是计划**。计划里写 full 了不算数，产物得真是那一份。

八种断言：`exists`、`min_chars`、`contains`、`not_contains`、`require_sections`、`regex_present`、`regex_absent`、`cmd_exit0`。
所有路径相对 spec 所在目录，`cmd_exit0` 也在那里跑。spec 里至少要有一条带 `path` 的断言，
否则印章里没有可复查的东西。

退出码：`0` 过 / 有效，`1` 断言失败，`2` spec 不成立，`3` 拒绝盖章，`4` 无印章或已 stale。
`status --quiet` 只给退出码，方便塞进 shell 的 `if`。

还有一个反半成品的小机关：检查期间产物被写过（mtime 落在这次运行里），默认拒绝盖章，
确认是成品再用 `--allow-live` 放行。

## 怎么跑

只要 Python 3.10+，没有第三方依赖。在仓库根跑（`python -m` 靠当前目录找包；
断言里的路径一律相对 spec 所在目录，所以 spec 参数要带 `examples/`）：

```bash
python -m unittest discover -s . -t .                       # 32 个测试
python -m doneproof check examples/digest.spec.json         # 只判定，不盖章
python -m doneproof seal  examples/digest.spec.json         # 全过才盖章
python -m doneproof status examples/digest.spec.json        # 复查（4 = 无章/已 stale）
```

接进 CI 或夜班流水线时，用这个形状：

```bash
python -m doneproof seal "$SPEC" || exit 1
```

下次开工先 `status`，`4` 就重跑这个阶段，别信日志里的旧 done。

## 上游

见 [upstream.md](upstream.md)。主要借鉴 OthmanAdi/planning-with-files 的「计划落盘 + 确定性完工门禁」
与 `attest-plan.sh` 的哈希锁定，另外参照 elementalsouls/Claude-BugHunter 把判据挂在实物上的做法。

## 许可

本项目 MIT，见 [LICENSE](LICENSE)。
借鉴的上游均为 MIT；**没有搬任何一行上游代码**，全部重写，所以不带上游 LICENSE 文件。

## 原创

上游锁的是**计划文件**（计划被改就告警 `PLAN TAMPERED`）、判的是计划里的阶段勾选；
doneproof 锁的是**证明工作成果的产物**，断言是结构化的，复查走哈希漂移，还多一层「检查期间被写就拒绝盖章」的竞态闸。
一句话：上游只保证「计划没被偷偷改」，我们往前走到「盖过章的那份产物现在还在、还一模一样」。
