FROM ros:humble-ros-base

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]

ARG ALLAN_REF=master

RUN apt-get update && apt-get install -y --no-install-recommends \
        git python3-pip python3-colcon-common-extensions \
        python3-matplotlib python3-numpy python3-scipy python3-yaml \
        ros-humble-rosbag2 ros-humble-rosbag2-storage-mcap \
        libyaml-cpp-dev \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /allan_ws/src \
    && git clone --branch ${ALLAN_REF} \
         https://github.com/Autoliv-Research/allan_variance_ros2.git \
         /allan_ws/src/allan_variance_ros2 \
    && sed -i '/add_executable(plot_imu/,$d' /allan_ws/src/allan_variance_ros2/src/allan_variance_ros2/CMakeLists.txt \
    && printf "\ninstall(TARGETS allan_variance DESTINATION lib/\${PROJECT_NAME})\ninstall(DIRECTORY launch DESTINATION share/\${PROJECT_NAME} OPTIONAL)\nament_package()\n" >> /allan_ws/src/allan_variance_ros2/src/allan_variance_ros2/CMakeLists.txt \
    && source /opt/ros/humble/setup.bash \
    && cd /allan_ws \
    && rosdep update \
    && apt-get update \
    && rosdep install --from-paths src -y --ignore-src \
    && colcon build --symlink-install

WORKDIR /data
CMD ["sleep", "infinity"]
