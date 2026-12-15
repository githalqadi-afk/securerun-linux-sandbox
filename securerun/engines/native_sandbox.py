
"""Native Linux sandbox execution engine using resource limits and subprocess isolation."""

from __future__ import annotations

import os
import pwd
import resource
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from securerun.policy import SandboxPolicy


@dataclass
class ExecutionResult:
    """Outcome of executing a command inside the native Linux sandbox."""

    exit_code: int

    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False
    killed_by_limit: bool = False
    reason: str = "completed"


def _demote_to_nobody() -> None:
    """Drop privileges to unprivileged 'nobody' user if running as root."""
    if os.geteuid() == 0:
        pw = pwd.getpwnam("nobody")
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)


def _apply_limits(policy: SandboxPolicy) -> None:
    """Apply process resource limits before executing child process."""
    if policy.run_as_non_root:
        _demote_to_nobody()

    # Virtual address space limit (bytes)

    mem_bytes = policy.max_memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))

    # CPU time limit (seconds)
    resource.setrlimit(
        resource.RLIMIT_CPU, (policy.max_cpu_seconds, policy.max_cpu_seconds)
    )

    # Number of processes / threads limit
    if hasattr(resource, "RLIMIT_NPROC"):
        try:
            resource.setrlimit(resource.RLIMIT_NPROC, (policy.max_pids, policy.max_pids))
        except (ValueError, OSError):
            pass

    # Prevent core dumps
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))



class NativeSandboxEngine:
    """Executes commands directly on Linux with resource and privilege constraints."""

    def __init__(self, policy: SandboxPolicy | None = None) -> None:
        self.policy = policy or SandboxPolicy()

    def run(
        self, command: Sequence[str], workspace: Path | None = None
    ) -> ExecutionResult:
        """Run command under the configured SandboxPolicy."""
        if not command:
            raise ValueError("Command must not be empty.")

        start = time.monotonic()
        temp_dir: tempfile.TemporaryDirectory[str] | None = None

        try:
            if workspace is not None:
                work_dir = Path(workspace)
                work_dir.mkdir(parents=True, exist_ok=True)
            else:
                temp_dir = tempfile.TemporaryDirectory(prefix="securerun_")
                work_dir = Path(temp_dir.name)

            if self.policy.run_as_non_root and os.geteuid() == 0:
                os.chown(work_dir, pwd.getpwnam("nobody").pw_uid, -1)

            clean_env = {
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "TERM": "xterm",
                "TMPDIR": str(work_dir),
            }

            proc = subprocess.run(
                list(command),

                cwd=str(work_dir),
                env=clean_env,
                capture_output=True,
                text=True,
                timeout=self.policy.timeout_seconds,
                preexec_fn=lambda: _apply_limits(self.policy),
            )
            elapsed = time.monotonic() - start
            killed = proc.returncode < 0
            return ExecutionResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_seconds=round(elapsed, 4),
                timed_out=False,
                killed_by_limit=killed,
                reason="killed_by_signal" if killed else "completed",
            )

        except subprocess.TimeoutExpired as exc:
            elapsed = time.monotonic() - start
            out = exc.stdout.decode(errors="replace") 

if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return ExecutionResult(
                exit_code=124,
                stdout=out,
                stderr=err,
                duration_seconds=round(elapsed, 4),
                timed_out=True,
                killed_by_limit=True,
                reason="timeout_exceeded",
            )
        finally:
            if temp_dir is not None:
                temp_dir.cleanup()
