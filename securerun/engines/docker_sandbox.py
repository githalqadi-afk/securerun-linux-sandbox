
"""Docker sandbox execution engine for SecureRun."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Sequence

from securerun.engines.native_sandbox import ExecutionResult
from securerun.policy import SandboxPolicy


class DockerSandboxEngine:
    """Executes commands inside a constrained Docker container."""

    def __init__(
        self,
        policy: SandboxPolicy | None = None,
        image: str = "python:3.11-slim",
    ) -> None:

        self.policy = policy or SandboxPolicy()
        self.image = image

    def build_docker_command(
        self, command: Sequence[str], workspace: Path | None = None
    ) -> list[str]:
        """Build the docker run command enforcing policy constraints."""
        cmd: list[str] = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            f"{self.policy.max_memory_mb}m",
            "--cpus",
            str(self.policy.max_cpu_seconds),
            "--pids-limit",

            str(self.policy.max_pids),
        ]

        if self.policy.run_as_non_root:
            cmd.extend(["--user", "65534:65534"])

        if workspace is not None:
            resolved_ws = str(Path(workspace).resolve())
            cmd.extend(["-v", f"{resolved_ws}:/workspace", "-w", "/workspace"])

        cmd.append(self.image)
        cmd.extend(command)
        return cmd

    def run(
        self, command: Sequence[str], workspace: Path | None = None
    ) -> ExecutionResult:
        """Run command inside Docker under the configured SandboxPolicy."""
        if not command:
            raise ValueError("Command must not be 

empty.")

        docker_cmd = self.build_docker_command(command, workspace=workspace)
        start = time.monotonic()

        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=self.policy.timeout_seconds,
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
                reason="killed_by_signal" if killed else 

"completed",
            )
        except subprocess.TimeoutExpired as exc:
            elapsed = time.monotonic() - start
            out = (
                exc.stdout.decode(errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            err = (
                exc.stderr.decode(errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            return ExecutionResult(
                exit_code=124,
                stdout=out,
                stderr=err,
                duration_seconds=round(elapsed, 4),
                timed_out=True,
                killed_by_limit=True,
                reason="timeout_exceeded",
            )
