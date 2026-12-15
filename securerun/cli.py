
"""Command-line interface for SecureRun."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from securerun import __version__
from securerun.engines.native_sandbox import NativeSandboxEngine
from securerun.policy import SandboxPolicy


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for SecureRun."""
    parser = argparse.ArgumentParser(
        prog="securerun",
        description="Run untrusted commands inside a constrained Linux sandbox.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%

(prog)s {__version__}"
    )

    subparsers = parser.add_subparsers(dest="subcommand", required=True)
    run_parser = subparsers.add_parser(
        "run", help="Execute a command using the native Linux sandbox engine."
    )
    run_parser.add_argument(
        "--timeout",
        type=int,
        default=5,
        help="Maximum execution time in seconds (default: 5).",
    )
    run_parser.add_argument(
        "--memory-mb",
        type=int,
        default=128,
        help="Maximum virtual memory in MB (default: 128).",
    )

    run_parser.add_argument(
        "--cpu-seconds",
        type=int,
        default=2,
        help="Maximum CPU time in seconds (default: 2).",
    )
    run_parser.add_argument(
        "--max-pids",
        type=int,
        default=32,
        help="Maximum processes/threads limit (default: 32).",
    )
    run_parser.add_argument(
        "--allow-root",
        action="store_true",
        help="Allow running as root instead of dropping privileges to nobody.",
    )
    run_parser.add_argument(
        "--workspace",
        type=Path,
        default=None,

        help="Optional working directory path.",
    )
    run_parser.add_argument(
        "--json",
        action="store_true",
        help="Output execution result as JSON.",
    )
    run_parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Command and arguments to execute (use '--' before command).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the SecureRun CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.subcommand == "run":
        cmd = list(args.command)
        if cmd and cmd[0] == "--":

            cmd = cmd[1:]
        if not cmd:
            parser.error("Please provide a command after '--'.")

        policy = SandboxPolicy(
            timeout_seconds=args.timeout,
            max_memory_mb=args.memory_mb,
            max_cpu_seconds=args.cpu_seconds,
            max_pids=args.max_pids,
            run_as_non_root=not args.allow_root,
        )
        engine = NativeSandboxEngine(policy=policy)
        result = engine.run(cmd, workspace=args.workspace)

        if args.json:
            print(
                json.dumps(
                    {
                        "exit_code": result.exit_code,
                        "stdout": result.stdout,
                        "stderr": result.stderr,

                        "duration_seconds": result.duration_seconds,
                        "timed_out": result.timed_out,
                        "killed_by_limit": result.killed_by_limit,
                        "reason": result.reason,
                    },
                    indent=2,
                )
            )
        else:
            if result.stdout:
                sys.stdout.write(result.stdout)
            if result.stderr:
                sys.stderr.write(result.stderr)
            print(
                f"[securerun] exit_code={result.exit_code} "
                f"duration={result.duration_seconds}s reason={result.reason}"
            )
        return result.exit_code

    return 1



if __name__ == "__main__":
    raise SystemExit(main())
