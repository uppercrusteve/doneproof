"""印章的写、查、撤。

印章 = 一份密码学上可复查的「做完」凭据：spec 哈希 + 每个产物的哈希 + 每条断言的结果。
写完以后产物被改动、spec 被改动，status 都会翻成 stale，而不是继续报 done。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from .checks import KINDS, CheckResult, SpecError
from .spec import Spec

TOOL = "doneproof/0.1"
MARKER_DIR = ".doneproof"


class Refused(Exception):
    """断言全过，但环境不满足盖章条件（比如检查过程中产物还在被写）。"""


def marker_path(spec: Spec) -> Path:
    return spec.base / MARKER_DIR / f"{spec.stage}.json"


def run_checks(spec: Spec) -> list[CheckResult]:
    results: list[CheckResult] = []
    for c in spec.checks:
        try:
            results.append(KINDS[c["kind"]](c, spec.base))
        except FileNotFoundError:
            results.append(
                CheckResult(c["id"], c["kind"], False, "文件不存在", c.get("path"))
            )
        except SpecError:
            raise
    return results


def _digest(path: Path) -> dict:
    st = path.stat()
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return {"sha256": h.hexdigest(), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def seal(spec: Spec, allow_live: bool = False) -> dict:
    started_ns = time.time_ns()
    results = run_checks(spec)
    failed = [r for r in results if not r.ok]
    if failed:
        raise SpecError(
            "断言未全过: " + "; ".join(f"{r.cid}={r.detail}" for r in failed)
        )

    burned = []
    artifacts: dict[str, dict] = {}
    for rel in spec.artifacts():
        p = spec.base / rel
        if not p.is_file():  # 只有 cmd_exit0 能不带 path，走到这儿必然存在过
            raise SpecError(f"产物在检查后消失: {rel}")
        info = _digest(p)
        artifacts[rel] = info
        if info["mtime_ns"] >= started_ns:
            burned.append(rel)

    if burned and not allow_live:
        raise Refused("检查期间产物被写过（可能是半成品）: " + ", ".join(burned))

    marker = {
        "tool": TOOL,
        "stage": spec.stage,
        "spec": str(spec.path.name),
        "spec_sha256": spec.sha256,
        "sealed_ns": time.time_ns(),
        "sealed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "checks": [r.__dict__ for r in results],
        "artifacts": artifacts,
    }
    out = marker_path(spec)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp, out)
    return marker


@dataclass
class Verdict:
    state: str  # valid | stale | absent
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.state == "valid"


def status(spec: Spec) -> Verdict:
    mp = marker_path(spec)
    if not mp.is_file():
        return Verdict("absent", "无印章")
    try:
        marker = json.loads(mp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return Verdict("stale", f"印章损坏: {exc}")

    if marker.get("spec_sha256") != spec.sha256:
        return Verdict("stale", "spec-changed")
    if marker.get("tool") != TOOL:
        return Verdict("stale", "tool-changed")

    for rel, info in (marker.get("artifacts") or {}).items():
        p = spec.base / rel
        if not p.is_file():
            return Verdict("stale", f"artifact-missing:{rel}")
        try:
            now = _digest(p)
        except OSError as exc:
            return Verdict("stale", f"artifact-unreadable:{rel} ({exc})")
        if now["sha256"] != info.get("sha256"):
            return Verdict("stale", f"artifact-drift:{rel}")
    return Verdict("valid")


def reset(spec: Spec) -> bool:
    mp = marker_path(spec)
    if mp.is_file():
        mp.unlink()
        return True
    return False
