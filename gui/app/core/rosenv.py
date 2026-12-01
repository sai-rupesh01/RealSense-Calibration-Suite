"""ROS container helpers.

The GUI doesn't run ROS itself; ROS1 (Kalibr) and ROS2 (Allan) live in sibling
containers started by docker compose. We reach them with ``docker exec``,
sourcing the right setup files first. The shared /data bind mount means a path
like ``/data/foo.bag`` is valid in every container, so the GUI can hand paths
straight through.

Requires the docker CLI + /var/run/docker.sock in the GUI container (provided
by docker-compose.yml).
"""
from __future__ import annotations

import os
import subprocess
from typing import List

from app import config
from app.core.logger import get_logger

log = get_logger(__name__)


def exec_argv(container: str, setup: str, command: str) -> List[str]:
    """Build the argv to run ``command`` inside ``container`` with ROS sourced.

    A login bash runs: ``<setup> && <command>``. ``-t`` allocates a TTY in the
    container so ROS tools flush output live.
    """
    inner = f"{setup} && {command}"
    return ["docker", "exec", "-t", container, "bash", "-lc", inner]


def container_up(container: str, timeout: float = 5.0) -> bool:
    """True if we can exec a trivial command in the container."""
    try:
        r = subprocess.run(
            ["docker", "exec", container, "true"],
            capture_output=True, timeout=timeout,
        )
        return r.returncode == 0
    except Exception:
        return False


def list_data(patterns: tuple = (), dirs_only: bool = False) -> List[str]:
    """List entries in the shared data dir (names only).

    ``patterns`` are filename suffixes to keep (e.g. ('.bag',)). Empty keeps
    all. ``dirs_only`` keeps only directories (ROS2 bags are folders).
    """
    out: List[str] = []
    d = config.DATA_DIR
    if not os.path.isdir(d):
        return out
    try:
        for name in sorted(os.listdir(d)):
            if name.startswith("."):
                continue
            full = os.path.join(d, name)
            if dirs_only and not os.path.isdir(full):
                continue
            if patterns and not any(name.endswith(p) for p in patterns):
                continue
            out.append(name)
    except Exception as exc:
        log.error("list_data failed: %s", exc)
    return out


def data_path(name: str) -> str:
    """Container-side absolute path for a data entry."""
    return os.path.join(config.DATA_DIR, name)


def yaml_top_keys(name: str) -> set:
    """Top-level keys of a YAML file in the data dir.

    A deliberately cheap scan rather than a PyYAML parse: the GUI image ships
    only pyrealsense2/numpy/pillow, and all we need is "does this file declare
    the key that identifies it". Lines starting with whitespace are nested and
    lines starting with '#' are comments, so both are skipped.
    """
    keys = set()
    try:
        with open(data_path(name), "r", errors="replace") as f:
            for line in f:
                if not line[:1].strip():        # blank, or indented = nested
                    continue
                if line.lstrip().startswith("#"):
                    continue
                if ":" in line:
                    keys.add(line.split(":", 1)[0].strip())
    except Exception as exc:
        log.debug("yaml_top_keys(%s) failed: %s", name, exc)
    return keys
