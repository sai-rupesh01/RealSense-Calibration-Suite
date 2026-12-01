"""Kalibr calibrations (ROS1 Noetic, in the kalibr container).

Two routines:
  * intrinsic:  kalibr_calibrate_cameras  -> camchain yaml + report pdf
  * extrinsic:  kalibr_calibrate_imu_camera -> camchain-imucam yaml + report

Both are wrapped in ``xvfb-run -a`` (Kalibr imports wx / renders plots even
with --dont-show-report) and run with cwd=/data so all outputs land in the
shared folder.
"""
from __future__ import annotations

from typing import Callable

from app import config
from app.core import rosenv
from app.core.logger import get_logger
from app.core.process import ProcessRunner

log = get_logger(__name__)


class Kalibr:
    def __init__(self):
        self.runner = ProcessRunner()

    # -- camera intrinsics --------------------------------------------------
    def run_intrinsic(self, bag_name: str, target_name: str, models: str,
                      topics: str, bag_freq: str,
                      on_line: Callable[[str], None] = lambda s: None,
                      on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        bag = rosenv.data_path(bag_name)
        target = rosenv.data_path(target_name)
        cmd = (
            f"cd {config.DATA_DIR} && xvfb-run -a "
            f"rosrun kalibr kalibr_calibrate_cameras "
            f"--target '{target}' --models {models} "
            f"--topics {topics} --bag '{bag}' --bag-freq {bag_freq} "
            f"--dont-show-report"
        )
        argv = rosenv.exec_argv(config.KALIBR_CONTAINER, config.KALIBR_SETUP, cmd)
        self.runner.run(argv, on_line=on_line, on_done=on_done)

    # -- camera <-> IMU extrinsics -----------------------------------------
    def run_extrinsic(self, bag_name: str, cam_name: str, imu_name: str,
                      target_name: str,
                      on_line: Callable[[str], None] = lambda s: None,
                      on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        bag = rosenv.data_path(bag_name)
        cam = rosenv.data_path(cam_name)
        imu = rosenv.data_path(imu_name)
        target = rosenv.data_path(target_name)
        cmd = (
            f"cd {config.DATA_DIR} && xvfb-run -a "
            f"rosrun kalibr kalibr_calibrate_imu_camera "
            f"--bag '{bag}' --cam '{cam}' --imu '{imu}' --target '{target}' "
            f"--dont-show-report"
        )
        argv = rosenv.exec_argv(config.KALIBR_CONTAINER, config.KALIBR_SETUP, cmd)
        self.runner.run(argv, on_line=on_line, on_done=on_done)

    def stop(self) -> None:
        self.runner.stop()

    def is_running(self) -> bool:
        return self.runner.is_running()


def write_aprilgrid(values: dict, filename: str = "target.yaml") -> str:
    """Generate an AprilGrid target.yaml in the data dir; return its path."""
    import os
    path = os.path.join(config.DATA_DIR, filename)
    lines = [
        "target_type: 'aprilgrid'",
        f"tagCols: {int(values['tagCols'])}",
        f"tagRows: {int(values['tagRows'])}",
        f"tagSize: {float(values['tagSize'])}",
        f"tagSpacing: {float(values['tagSpacing'])}",
        "",
    ]
    with open(path, "w") as f:
        f.write("\n".join(lines))
    log.info("Wrote AprilGrid target -> %s", path)
    return path
