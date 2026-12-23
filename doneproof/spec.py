"""spec 的装载与校验。spec 是「什么算做完」的唯一出处，所以它的哈希也进了印章。"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .checks import KINDS, SpecError

STAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


@dataclass
class Spec:
    path: Path
    stage: str
    checks: list[dict]
    raw: bytes

    @property
    def base(self) -> Path:
        return self.path.parent

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.raw).hexdigest()

    def artifacts(self) -> list[str]:
        """spec 里引用过的所有相对路径，按出现顺序去重。"""
        seen: dict[str, None] = {}
        for c in self.checks:
            p = c.get("path")
            if isinstance(p, str) and p:
                seen.setdefault(p, None)
        return list(seen)


def load(spec_path: str | Path) -> Spec:
    path = Path(spec_path).resolve()
    if not path.is_file():
        raise SpecError(f"spec 不存在: {spec_path}")
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpecError(f"spec 不是合法 UTF-8 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SpecError("spec 顶层必须是对象")

    stage = data.get("stage")
    if not isinstance(stage, str) or not STAGE_RE.match(stage):
        raise SpecError("stage 必须是 1-64 位 [A-Za-z0-9._-]，且不以符号开头")

    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        raise SpecError("checks 必须是非空数组")

    ids: set[str] = set()
    for i, c in enumerate(checks):
        if not isinstance(c, dict):
            raise SpecError(f"checks[{i}] 必须是对象")
        cid, kind = c.get("id"), c.get("kind")
        if not isinstance(cid, str) or not STAGE_RE.match(cid):
            raise SpecError(f"checks[{i}].id 非法")
        if cid in ids:
            raise SpecError(f"id 重复: {cid}")
        ids.add(cid)
        if kind not in KINDS:
            raise SpecError(f"未知 kind: {kind!r}（可用: {', '.join(sorted(KINDS))}）")
        # 用一次空跑把参数错误提前暴露出来，别等半路才炸
        _validate_args(c)

    if not any(isinstance(c.get("path"), str) and c.get("path") for c in checks):
        raise SpecError("至少要有一条带 path 的断言，否则印章里没有可复查的产物")

    return Spec(path=path, stage=stage, checks=checks, raw=raw)


def _validate_args(check: dict) -> None:
    """只验形状，不碰文件系统。"""
    kind = check["kind"]
    if kind == "cmd_exit0":
        cmd = check.get("cmd")
        if (
            not isinstance(cmd, list)
            or not cmd
            or not all(isinstance(x, str) for x in cmd)
        ):
            raise SpecError(f"检查 {check['id']!r} 需要字符串数组 cmd")
        return
    p = check.get("path")
    if not isinstance(p, str) or not p:
        raise SpecError(f"检查 {check['id']!r} 需要非空 path")
    if kind in ("contains", "not_contains", "regex_absent", "regex_present"):
        if not isinstance(check.get("value"), str) or not check["value"]:
            raise SpecError(f"检查 {check['id']!r} 需要非空字符串 value")
    if kind == "min_chars":
        v = check.get("value")
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise SpecError(f"检查 {check['id']!r} 需要非负整数 value")
    if kind == "require_sections":
        v = check.get("value")
        if (
            not isinstance(v, list)
            or not v
            or not all(isinstance(s, str) and s for s in v)
        ):
            raise SpecError(f"检查 {check['id']!r} 需要非空字符串数组 value")
