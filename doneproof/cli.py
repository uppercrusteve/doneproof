"""CLI。退出码是对脚本的接口，别乱改。

0  断言全过 / 印章有效
1  断言失败
2  spec 不成立
3  拒绝盖章（检查期间产物被写）
4  无印章或已 stale
"""

from __future__ import annotations

import argparse
import sys

from . import seal as sealmod
from .checks import SpecError
from .spec import load


def _emit(line: str, quiet: bool) -> None:
    if not quiet:
        print(line, flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="doneproof", description="完工断言与产物印章")
    ap.add_argument("command", choices=("check", "seal", "status", "reset"))
    ap.add_argument("spec")
    ap.add_argument("--allow-live", action="store_true", help="允许检查期间产物被写过")
    ap.add_argument("--quiet", action="store_true", help="只给退出码（status 用）")
    args = ap.parse_args(argv)

    try:
        spec = load(args.spec)
    except SpecError as exc:
        print(f"spec: {exc}", file=sys.stderr)
        return 2

    try:
        if args.command == "check":
            results = sealmod.run_checks(spec)
            for r in results:
                _emit(
                    f"{'PASS' if r.ok else 'FAIL'} {r.cid} [{r.kind}] {r.detail}"
                    + (f" ({r.path})" if r.path else ""),
                    args.quiet,
                )
            bad = sum(1 for r in results if not r.ok)
            _emit(f"--- {len(results) - bad}/{len(results)} 通过", args.quiet)
            return 1 if bad else 0

        if args.command == "seal":
            marker = sealmod.seal(spec, allow_live=args.allow_live)
            _emit(
                f"sealed {marker['stage']} ({len(marker['checks'])} 断言, "
                f"{len(marker['artifacts'])} 产物)",
                args.quiet,
            )
            return 0

        if args.command == "status":
            v = sealmod.status(spec)
            _emit(v.state if v.ok else f"{v.state}: {v.reason}", args.quiet)
            return 0 if v.ok else 4

        removed = sealmod.reset(spec)
        _emit("removed" if removed else "nothing", args.quiet)
        return 0

    except sealmod.Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    except SpecError as exc:
        print(f"spec: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"io: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
