# RealSense Calibration Suite

A Dockerized, GUI-driven calibration suite for Intel RealSense and a full VIO/SLAM
calibration pipeline. One GUI, one launch command, three containers running behind
the scenes — because the tools involved span both ROS1 and ROS2.

## Overview

The suite covers two kinds of calibration:

**On-device (RealSense, no ROS)**
- **On-Chip Depth** — librealsense self-calibration, health < 0.25 pass rule.
- **IMU Intrinsic** — Intel's 6-position accel/gyro routine, with a visual guide.

**VIO pipeline (ROS)**
1. **Allan Variance -> imu.yaml** (ROS2) — IMU noise model from a long stationary
   bag, via `allan_variance_ros2`.
2. **Kalibr Camera Intrinsics -> camchain.yaml** (ROS1) — from an AprilGrid bag.
3. **Kalibr Camera-IMU Extrinsics** (ROS1) — uses `camchain.yaml` + `imu.yaml`.

On-chip and IMU intrinsic calibrate the camera itself. Allan and Kalibr produce
`imu.yaml` / `camchain.yaml` / camera-IMU extrinsics for a ROS VIO/SLAM stack.

There's also a live preview panel and a diagnostics window (live logs + an
in-container shell).

## Architecture

The GUI never runs ROS itself. It builds a command and `docker exec`s it into
the long-running `rscal-allan` / `rscal-kalibr` containers, streaming output
back into the window log via a PTY. All three containers mount the same host
`./data` directory, so a path like `/data/foo.bag` is valid everywhere — no
path translation needed. The GUI reaches its sibling containers by mounting
the host docker socket (docker-out-of-docker — see the security note below).

```mermaid
flowchart TB
    subgraph Host["Host machine"]
        X11["X11 display ($DISPLAY)"]
        USB["RealSense camera (USB 3.0)"]
        SOCK["Host docker socket"]
    end

    subgraph GUI["gui container (Ubuntu 22.04)<br/>Tkinter + pyrealsense2 + docker CLI"]
    end

    subgraph ALLAN["allan container (ROS2 Humble)<br/>allan_variance_ros2"]
    end

    subgraph KALIBR["kalibr container (ROS1 Noetic)<br/>Kalibr"]
    end

    DATA[("./data<br/>shared bind mount -> /data")]

    X11 --> GUI
    USB --> GUI
    SOCK -. mounted into .-> GUI

    GUI -- "docker exec (PTY)" --> ALLAN
    GUI -- "docker exec (PTY)" --> KALIBR

    GUI --- DATA
    ALLAN --- DATA
    KALIBR --- DATA
```

- `gui` — Ubuntu 22.04, Tkinter + pyrealsense2 + docker CLI, talks to X11 and
  the RealSense device over USB.
- `allan` — ROS2 Humble + `allan_variance`, driven entirely by `docker exec`.
- `kalibr` — ROS1 Noetic + Kalibr, driven entirely by `docker exec`.
- `./data` — bind-mounted into every container at `/data`, the only channel
  these containers use to exchange files.

### Code layout

```
gui/app/
  core/   hardware + logic, no Tk
    device.py / onchip.py / imu.py     RealSense
    process.py                         generic PTY command runner
    rosenv.py                          docker-exec + /data helpers
    allan.py                           Allan Variance pipeline
    kalibr.py                          Kalibr intrinsic + extrinsic
  ui/     Tk windows, no hardware imports
    data_picker.py                     reusable /data file picker
    allan_window.py
    kalibr_intrinsic_window.py
    kalibr_extrinsic_window.py
    main_window.py                     dashboard + dispatcher + registry
```

Adding a calibration is a three-step drill: a core module, a window, and one
`_action(...)` row plus `open_*` in `main_window.py`. Nothing else changes.

## Prerequisites (host)

- Docker with the `docker compose` plugin
- An X11 desktop session (`$DISPLAY`)
- RealSense camera on USB 3.0 (for the on-device steps)

## Setup & run

```bash
chmod +x run.sh
./run.sh
```

This builds all three images, starts the ROS service containers, and opens
the GUI.

**First build is slow** — the Kalibr (ROS1) image compiles a lot of C++
(20-40 min, multi-GB). The Allan (ROS2) image is moderate; the GUI image is
small.

```bash
./run.sh --rebuild    # clean rebuild of everything
./run.sh --gui-only   # skip ROS images: on-chip + IMU + diagnostics only (fast)
```

## Data flow — the shared `data/` folder

Everything goes through `./data`, bind-mounted into every container at
`/data`. Drop your inputs there; the GUI pickers list them by name; outputs
are written back there.

```
data/
  imu_recording_for_allan_variance/   (ROS2 bag folder, ~11 h stationary)
  target.yaml                          (AprilGrid; or generate it in the GUI)
  d455_calibration_8x6.bag             (ROS1 camera bag)
  d455_camera_imu_extrinsic_2.bag      (ROS1 motion bag)
```

Typical end-to-end flow:

1. **Allan Variance** -> writes `d455_imu_config.yaml` (from the form) and
   `allan_variance.csv`, then `imu.yaml`.
2. **Kalibr Intrinsics** -> `camchain-*.yaml` + report PDF.
3. **Kalibr Extrinsics** -> pick motion bag + camchain + `imu.yaml` +
   `target.yaml`.

> ## Security note
>
> The GUI container runs `--privileged`, on the host network, with `/dev` and
> the docker socket mounted. The socket is what lets it drive the ROS
> containers, but socket access is effectively host-root. Fine for a local
> dev tool on your own machine; **do not expose it on shared or untrusted
> hosts.**

## Troubleshooting

- **GUI won't appear** — run from a desktop session; `xhost +local:root` if
  needed.
- **"allan: down" / "kalibr: down" in the dashboard** — the service
  containers aren't running. Re-run `./run.sh` (without `--gui-only`), or
  `docker compose up -d allan kalibr`.
- **No RealSense device** — USB 3.0, not a hub; check Diagnostics ->
  Enumerate / `lsusb`.
- **Kalibr build fails** — heavy ROS1 build; ensure disk space and retry.
  Pin a known-good ref with `--build-arg KALIBR_REF=<tag>`.
- **Allan `imu.yaml` not produced** — stage 2 (analysis) runs after stage 1
  (CSV); both write into `data/`.
- **Why no Intel apt repo?** — Their Debian repo is signed with a key
  missing from their published keyfile (broken since early 2026), so the GUI
  image installs the SDK from the `pyrealsense2` pip wheel instead.
