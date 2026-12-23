"""检查器：把「做完了」拆成可机读的断言。

每个检查返回 CheckResult。只有 kind 在 KINDS 里、参数齐了才允许进 spec。
所有检查都是只读的（cmd_exit0 除外，它跑外部命令）。
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from typing import Callable

MAX_READ_BYTES = 4 * 1024 * 1024
CMD_TIMEOUT = 60


@dataclass
class CheckResult:
    cid: str
    kind: str
    ok: bool
    detail: str
    path: str | None = None
    extra: dict = field(default_factory=dict)


class SpecError(ValueError):
    """spec 本身不成立（未知 kind、缺参、类型错）。"""


def _read(path: str) -> str:
    with open(path, "rb") as fh:
        raw = fh.read(MAX_READ_BYTES)
    return raw.decode("utf-8", errors="replace")


def _need_str(spec: dict, key: str = "value") -> str:
    v = spec.get(key)
    if not isinstance(v, str) or not v:
        raise SpecError(f"检查 {spec.get('id')!r} 需要非空字符串 {key!r}")
    return v


def _need_path(spec: dict) -> str:
    return _need_str(spec, "path")


# --- 各 kind 的实现 -------------------------------------------------------
# 约定：抛 SpecError = spec 有问题；返回 CheckResult = 判定有结论。


def k_exists(spec: dict, base) -> CheckResult:
    path = _need_path(spec)
    ok = (base / path).is_file()
    return CheckResult(spec["id"], "exists", ok, "存在" if ok else "文件不存在", path)


def k_min_chars(spec: dict, base) -> CheckResult:
    path = _need_path(spec)
    limit = spec.get("value")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise SpecError(f"检查 {spec['id']!r} 需要非负整数 value")
    n = len(_read(str(base / path)))
    ok = n >= limit
    return CheckResult(spec["id"], "min_chars", ok, f"{n} 字符, 门槛 {limit}", path)


def k_contains(spec: dict, base) -> CheckResult:
    path, needle = _need_path(spec), _need_str(spec)
    ok = needle in _read(str(base / path))
    return CheckResult(
        spec["id"], "contains", ok, f"{'含' if ok else '缺'} {needle[:40]!r}", path
    )


def k_not_contains(spec: dict, base) -> CheckResult:
    path, needle = _need_path(spec), _need_str(spec)
    hit = needle in _read(str(base / path))
    return CheckResult(
        spec["id"],
        "not_contains",
        not hit,
        f"{'仍含' if hit else '已无'} {needle[:40]!r}",
        path,
    )


def k_require_sections(spec: dict, base) -> CheckResult:
    path = _need_path(spec)
    need = spec.get("value")
    if (
        not isinstance(need, list)
        or not need
        or not all(isinstance(s, str) and s for s in need)
    ):
        raise SpecError(f"检查 {spec['id']!r} 需要非空字符串数组 value")
    txt = _read(str(base / path))
    missing = [s for s in need if s not in txt]
    return CheckResult(
        spec["id"],
        "require_sections",
        not missing,
        f"缺 {missing}" if missing else f"{len(need)} 节齐全",
        path,
    )


def _compile(spec: dict) -> re.Pattern:
    pat = _need_str(spec, "value")
    flags = 0 if not spec.get("ignore_case") else re.I
    try:
        return re.compile(pat, flags)
    except re.error as exc:
        raise SpecError(f"检查 {spec['id']!r} 正则非法: {exc}") from exc


def k_regex_absent(spec: dict, base) -> CheckResult:
    path = _need_path(spec)
    rx = _compile(spec)
    m = rx.search(_read(str(base / path)))
    detail = f"命中 {m.group(0)[:40]!r}" if m else "无命中"
    return CheckResult(spec["id"], "regex_absent", m is None, detail, path)


def k_regex_present(spec: dict, base) -> CheckResult:
    path = _need_path(spec)
    rx = _compile(spec)
    m = rx.search(_read(str(base / path)))
    detail = f"命中 {m.group(0)[:40]!r}" if m else "无命中"
    return CheckResult(spec["id"], "regex_present", m is not None, detail, path)


def k_cmd_exit0(spec: dict, base) -> CheckResult:
    cmd = spec.get("cmd")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(c, str) for c in cmd):
        raise SpecError(f"检查 {spec['id']!r} 需要字符串数组 cmd")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(base),
            capture_output=True,
            text=True,
            timeout=spec.get("timeout", CMD_TIMEOUT),
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:
        return CheckResult(spec["id"], "cmd_exit0", False, f"命令不存在: {cmd[0]}")
    except subprocess.TimeoutExpired:
        return CheckResult(spec["id"], "cmd_exit0", False, "超时")
    tail = (proc.stdout + proc.stderr).strip().splitlines()
    return CheckResult(
        spec["id"],
        "cmd_exit0",
        proc.returncode == 0,
        f"退出码 {proc.returncode}" + (f": {tail[-1][:60]}" if tail else ""),
    )


KINDS: dict[str, Callable[[dict, object], CheckResult]] = {
    "exists": k_exists,
    "min_chars": k_min_chars,
    "contains": k_contains,
    "not_contains": k_not_contains,
    "require_sections": k_require_sections,
    "regex_absent": k_regex_absent,
    "regex_present": k_regex_present,
    "cmd_exit0": k_cmd_exit0,
}
