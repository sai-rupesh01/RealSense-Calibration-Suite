"""Which pipeline artifacts already exist in the shared data dir.

The VIO steps feed each other, so the common question mid-calibration is
"what do I still need before the next step will run". This answers it by
identifying files by their CONTENT rather than their name: users rename
things, and a yaml called camchain.yaml that has no cam0 key would fail
inside Kalibr with a far less obvious message.
"""
from __future__ import annotations

import os
from typing import List, Tuple

from app import config, guides
from app.core import rosenv
from app.core.logger import get_logger

log = get_logger(__name__)

# Top-level yaml key that identifies each kind of file.
_YAML_SIGNATURE = {
    "target": "target_type",
    "imu_yaml": "accelerometer_noise_density",
    "camchain": "cam0",
}


def find(kind: str) -> List[str]:
    """Data-dir entries matching ``kind``, newest-looking first."""
    try:
        if kind == "ros2_bag":
            return [d for d in rosenv.list_data(dirs_only=True)
                    if os.path.isfile(os.path.join(config.DATA_DIR, d,
                                                   "metadata.yaml"))]
        if kind == "ros1_bag":
            return rosenv.list_data((".bag",))
        signature = _YAML_SIGNATURE.get(kind)
        if signature is None:
            return []
        return [f for f in rosenv.list_data((".yaml", ".yml"))
                if signature in rosenv.yaml_top_keys(f)]
    except Exception as exc:
        log.debug("pipeline.find(%s) failed: %s", kind, exc)
        return []


def status() -> List[Tuple[str, str, bool, List[str], str]]:
    """(label, kind, present, matches, hint) for every tracked artifact."""
    out = []
    for label, kind, hint in guides.ARTIFACTS:
        matches = find(kind)
        out.append((label, kind, bool(matches), matches, hint))
    return out


def next_step() -> str:
    """One line naming what to do next, based on what's on disk."""
    have = {kind: bool(find(kind)) for _label, kind, _hint in guides.ARTIFACTS}
    if not have["ros2_bag"] and not have["ros1_bag"]:
        return ("Nothing recorded yet — record a ROS2 bag and drop the folder "
                "into data/.")
    if not have["imu_yaml"]:
        return ("Next: run Allan Variance (step 1) on a long stationary IMU "
                "bag to produce imu.yaml.")
    if not have["ros1_bag"]:
        return ("Next: convert your ROS2 bag to a ROS1 .bag — Kalibr cannot "
                "read ROS2 recordings.")
    if not have["target"]:
        return ("Next: add or generate a target.yaml describing the AprilGrid "
                "you filmed.")
    if not have["camchain"]:
        return ("Next: run Kalibr Camera Intrinsics (step 2) to produce "
                "camchain.yaml.")
    return ("All inputs are present — you can run Kalibr Camera–IMU "
            "Extrinsics (step 3).")
