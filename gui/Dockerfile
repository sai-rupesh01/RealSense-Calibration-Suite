# RealSense Calibration Suite
# Ubuntu 22.04 + pyrealsense2 (bundled SDK) + Python GUI (Tkinter).
#
# NOTE: We intentionally do NOT use Intel's apt repo. As of early 2026 that
# repo is signed with a key (FB0B24895113F120) that is not in their published
# key file or on any public keyserver, so `apt-get update` fails for everyone.
# The pip `pyrealsense2` wheel bundles its own copy of librealsense (including
# the on-chip auto-calibration API), so the apt packages aren't needed at all.
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Which librealsense ref to pull the official IMU script from.
ARG LIBRS_REF=master

# --- System: GUI (Tkinter) + X11 + USB runtime libs + docker CLI -----------
# The docker CLI lets the GUI run ROS tools inside the sibling allan/kalibr
# containers via `docker exec` (the host docker socket is mounted at runtime).
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl \
        python3 python3-pip python3-tk \
        libgl1 libglu1-mesa libusb-1.0-0 libudev1 \
        usbutils fonts-dejavu \
        docker.io \
        bash less procps \
    && rm -rf /var/lib/apt/lists/*

# --- Python packages (the wheel statically bundles the native SDK) ---------
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --no-cache-dir --upgrade pip \
    && python3 -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && python3 -c "import pyrealsense2 as rs; print('pyrealsense2 import OK')"

# --- Official Intel IMU calibration script (org-rename fallback) -----------
RUN mkdir -p /opt/realsense \
    && ( curl -fsSL "https://raw.githubusercontent.com/IntelRealSense/librealsense/${LIBRS_REF}/tools/rs-imu-calibration/rs-imu-calibration.py" \
            -o /opt/realsense/rs-imu-calibration.py \
       || curl -fsSL "https://raw.githubusercontent.com/realsenseai/librealsense/${LIBRS_REF}/tools/rs-imu-calibration/rs-imu-calibration.py" \
            -o /opt/realsense/rs-imu-calibration.py ) \
    && test -s /opt/realsense/rs-imu-calibration.py

# --- Application -----------------------------------------------------------
WORKDIR /workspace
COPY app /workspace/app
# Outputs and ROS inputs share the bind-mounted /data folder.
ENV IMU_SCRIPT=/opt/realsense/rs-imu-calibration.py \
    RS_DATA_DIR=/data \
    RS_OUTPUT_DIR=/data
RUN mkdir -p /data

CMD ["python3", "-m", "app.main"]
