
"""Execution policy and resource limits for SecureRun."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SandboxPolicy:
    """Defines safety and resource constraints for running an untrusted script."""

    timeout_seconds: int = 5
    max_memory_mb: int = 128
    max_cpu_seconds: int = 2
    max_pids: int = 32
    allow_network: bool = False
    read_only_workspace: bool = False
    run_as_non_root: bool = True
