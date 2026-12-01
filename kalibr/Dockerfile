# Kalibr service (ROS1 Noetic / Ubuntu 20.04).
# Builds ethz-asl/kalibr into /kalibr_ws and idles so the GUI can `docker exec`
# kalibr_calibrate_* commands into it.
#
# NOTE: Noetic reached end-of-life (May 2025), but Kalibr is ROS1-only, so the
# Noetic base image remains the supported path. This build is LARGE and slow
# (Kalibr compiles a lot of C++); expect 20-40 min and a multi-GB image.
FROM ros:noetic

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]

ARG KALIBR_REF=master

# Dependencies per the official Kalibr install guide (Ubuntu 20.04), plus xvfb
# so the report/plot step runs headless, and catkin_tools.
#
# cv-bridge: the guide assumes desktop-full, but ros:noetic is ros-base and
# omits vision_opencv. It's a Python runtime dep, so the build succeeds without
# it and both kalibr_calibrate_* tools instead die at calibration time on
# "ModuleNotFoundError: No module named 'cv_bridge'".
RUN apt-get update && apt-get install -y --no-install-recommends \
        git wget \
        python3-dev python3-pip python3-scipy python3-matplotlib \
        ipython3 python3-wxgtk4.0 python3-tk python3-igraph \
        python3-catkin-tools python3-osrf-pycommon \
        ros-noetic-cv-bridge \
        libeigen3-dev libboost-all-dev libsuitesparse-dev \
        doxygen libopencv-dev libpoco-dev libtbb-dev \
        libblas-dev liblapack-dev libv4l-dev \
        xvfb \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /kalibr_ws/src \
    && git clone --branch ${KALIBR_REF} \
         https://github.com/ethz-asl/kalibr.git /kalibr_ws/src/kalibr \
    && source /opt/ros/noetic/setup.bash \
    && cd /kalibr_ws \
    && catkin init \
    && catkin config --extend /opt/ros/noetic \
    && catkin config --merge-devel \
    && catkin config --cmake-args -DCMAKE_BUILD_TYPE=Release \
    && catkin build -j"$(nproc)"

WORKDIR /data
CMD ["sleep", "infinity"]
