"""ROS2 -> ROS1 bag conversion.

The RealSense wrapper records ROS2 bags, but Kalibr is ROS1-only, so steps 2
and 3 of the VIO pipeline need a converted .bag first. Doing that by hand is
the one part of the pipeline the GUI used to leave to the terminal.

Unlike the Allan/Kalibr modules this does NOT docker-exec: rosbags is pure
Python and ships in the GUI image, so the conversion runs right here. The
verify step does exec, into the kalibr container, because ROS1's own
``rosbag info`` is the authoritative view of what Kalibr will actually see.
"""
from __future__ import annotations

import os
import shutil
from typing import Callable, List

from app import config
from app.core import rosenv
from app.core.logger import get_logger
from app.core.process import ProcessRunner

log = get_logger(__name__)


def is_ros2_bag(name: str) -> bool:
    """A ROS2 bag is a directory with a metadata.yaml beside its data files."""
    return os.path.isfile(os.path.join(config.DATA_DIR, name, "metadata.yaml"))


def list_ros2_bags() -> List[str]:
    """Data-dir directories that are actually ROS2 bags."""
    return [d for d in rosenv.list_data(dirs_only=True) if is_ros2_bag(d)]


def suggest_output(src_name: str) -> str:
    """Default .bag filename for a given source folder."""
    return f"{src_name.strip('/')}.bag" if src_name else ""


def bag_topics(src_name: str) -> List[str]:
    """Topic names recorded in a ROS2 bag, read straight from metadata.yaml.

    A plain text scan, deliberately: it only needs the topic names for a
    pre-flight summary, and the GUI image has no YAML parser.
    """
    topics: List[str] = []
    path = os.path.join(config.DATA_DIR, src_name, "metadata.yaml")
    try:
        with open(path, "r", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("name:") and "/" in line:
                    topics.append(line.split(":", 1)[1].strip())
    except Exception as exc:
        log.debug("bag_topics(%s) failed: %s", src_name, exc)
    return topics


class BagConverter:
    def __init__(self):
        self.runner = ProcessRunner()

    def convert(self, src_name: str, dst_name: str, typestore: str = "",
                overwrite: bool = False,
                on_line: Callable[[str], None] = lambda s: None,
                on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        """Convert a ROS2 bag folder into a ROS1 .bag in the same data dir."""
        src = rosenv.data_path(src_name)
        dst = rosenv.data_path(dst_name)

        # rosbags refuses to write over an existing destination, and its error
        # for it is easy to miss in a long log, so handle it up front.
        if os.path.exists(dst):
            if not overwrite:
                on_line(f"ERROR: '{dst_name}' already exists in /data. "
                        "Tick 'Overwrite' or choose another name.")
                on_done(False, 1)
                return
            try:
                shutil.rmtree(dst) if os.path.isdir(dst) else os.remove(dst)
                on_line(f"Removed existing '{dst_name}'.")
            except Exception as exc:
                on_line(f"ERROR: could not remove '{dst_name}': {exc}")
                on_done(False, 1)
                return

        argv = ["rosbags-convert", "--src", src, "--dst", dst]
        # Only a fallback for bags that don't carry their own definitions;
        # "(auto)" means pass nothing and let rosbags decide.
        if typestore and typestore != config.BAG_TYPESTORE_AUTO:
            argv += ["--src-typestore", typestore]

        log.info("Converting ROS2 bag %s -> %s", src_name, dst_name)
        self.runner.run(argv, on_line=on_line, on_done=on_done)

    def verify(self, bag_name: str,
               on_line: Callable[[str], None] = lambda s: None,
               on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        """Run ROS1 `rosbag info` on a converted bag, inside the kalibr container."""
        cmd = f"rosbag info '{rosenv.data_path(bag_name)}'"
        argv = rosenv.exec_argv(config.KALIBR_CONTAINER, config.KALIBR_SETUP, cmd)
        self.runner.run(argv, on_line=on_line, on_done=on_done)

    def stop(self) -> None:
        self.runner.stop()

    def is_running(self) -> bool:
        return self.runner.is_running()
