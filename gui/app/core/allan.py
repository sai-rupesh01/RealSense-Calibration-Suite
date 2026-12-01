"""Allan Variance pipeline (ROS2, in the allan container).

Two stages:
  1. ``ros2 run allan_variance_ros2 allan_variance <bag_folder> <config>``
     -> writes allan_variance.csv into the data dir.
  2. ``analysis.py --data allan_variance.csv``
     -> writes imu.yaml (+ acceleration.png, gyro.png) into the data dir.

We generate the d455_imu_config.yaml from the GUI fields and write it into the
shared data dir so both the GUI and the allan container see it.
"""
from __future__ import annotations

import os
from typing import Callable, Dict

from app import config
from app.core import rosenv
from app.core.logger import get_logger
from app.core.process import ProcessRunner

log = get_logger(__name__)


class AllanVariance:
    def __init__(self):
        self.runner = ProcessRunner()

    # -- config generation --------------------------------------------------
    @staticmethod
    def write_config(values: Dict, filename: str = "d455_imu_config.yaml") -> str:
        """Write the imu config yaml into the data dir; return its data path."""
        path = os.path.join(config.DATA_DIR, filename)
        lines = [
            f'imu_topic: "{values["imu_topic"]}"',
            f'imu_rate: {int(values["imu_rate"])}',
            f'measure_rate: {int(values["measure_rate"])}',
            f'sequence_duration: {int(values["sequence_duration"])}',
            f'sequence_offset: {int(values["sequence_offset"])}',
            "",
        ]
        with open(path, "w") as f:
            f.write("\n".join(lines))
        log.info("Wrote Allan config -> %s", path)
        return path

    # -- stage 1: compute CSV ----------------------------------------------
   # def run_allan(self, bag_name: str, config_name: str,
   #               on_line: Callable[[str], None] = lambda s: None,
   #               on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
    #    bag = rosenv.data_path(bag_name)
   #     cfg = rosenv.data_path(config_name)
   #     # cd into data so allan_variance.csv lands in the shared folder.
    #    cmd = (f"cd {config.DATA_DIR} && "
    #           f"ros2 run allan_variance_ros2 allan_variance '{bag}' '{cfg}'")
    #    argv = rosenv.exec_argv(config.ALLAN_CONTAINER, config.ALLAN_SETUP, cmd)
    #    self.runner.run(argv, on_line=on_line, on_done=on_done)

    def run_allan(self, bag_name: str, config_name: str,
                  on_line: Callable[[str], None] = lambda s: None,
                  on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        bag = rosenv.data_path(bag_name)
        cfg = rosenv.data_path(config_name)
        
        # Keep the command simple so the shell parser doesn't break
        cmd = f"ros2 run allan_variance_ros2 allan_variance '{bag}' '{cfg}'"
        argv = rosenv.exec_argv(config.ALLAN_CONTAINER, config.ALLAN_SETUP, cmd)

        # We intercept the finished event to pull the file manually
        def handle_done(success: bool, exit_code: int):
            if success:
                log.info("ROS2 node completed. Rescuing csv file to volume mount...")
                # Forcefully copy the csv out of the container's active workspace into /data
                import subprocess
                rescue_cmd = (
                    f"docker exec {config.ALLAN_CONTAINER} /bin/bash -c "
                    f"\"find / -maxdepth 4 -name 'allan_variance.csv' -exec cp {{}} {config.DATA_DIR}/ \\;\""
                )
                subprocess.run(rescue_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            # Pass execution back to the GUI's original callback
            on_done(success, exit_code)

        self.runner.run(argv, on_line=on_line, on_done=handle_done)

    # -- stage 2: analysis -> imu.yaml -------------------------------------
    def run_analysis(self, csv_name: str = "allan_variance.csv",
                     on_line: Callable[[str], None] = lambda s: None,
                     on_done: Callable[[bool, int], None] = lambda ok, c: None) -> None:
        csv = rosenv.data_path(csv_name)
        # MPLBACKEND=Agg keeps analysis.py headless (its waitforbuttonpress has
        # a 5 s timeout, so it won't block); imu.yaml + pngs land in /data.
        cmd = (f"cd {config.DATA_DIR} && MPLBACKEND=Agg "
               f"python3 {config.ALLAN_ANALYSIS} --data '{csv}'")
        argv = rosenv.exec_argv(config.ALLAN_CONTAINER, config.ALLAN_SETUP, cmd)
        self.runner.run(argv, on_line=on_line, on_done=on_done)

    def stop(self) -> None:
        self.runner.stop()

    def is_running(self) -> bool:
        return self.runner.is_running()
