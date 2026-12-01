"""Central configuration. Tweak values here rather than scattering magic
numbers across the codebase."""
import os

APP_NAME = "RealSense Calibration Suite"
VERSION = "0.1.0"

# --- Paths -----------------------------------------------------------------
# The official Intel IMU calibration script. Baked into the image by the
# Dockerfile, but overridable via env var for local development.
IMU_SCRIPT = os.environ.get("IMU_SCRIPT", "/opt/realsense/rs-imu-calibration.py")

# Shared folder bind-mounted into EVERY container at the same path. The user
# drops bags + yaml inputs here; tools write outputs back here.
DATA_DIR = os.environ.get("RS_DATA_DIR", "/data")

# Where the on-chip / python-IMU steps save artifacts (kept in the shared dir).
OUTPUT_DIR = os.environ.get("RS_OUTPUT_DIR", DATA_DIR)

# Shell used by the embedded debug terminal.
SHELL = os.environ.get("SHELL", "/bin/bash")

# --- ROS sibling containers ------------------------------------------------
# The GUI runs ROS tools by `docker exec`-ing into these long-running
# containers (started by docker compose). Names match docker-compose.yml.
ALLAN_CONTAINER = os.environ.get("RS_ALLAN_CONTAINER", "rscal-allan")
KALIBR_CONTAINER = os.environ.get("RS_KALIBR_CONTAINER", "rscal-kalibr")

# Lines sourced before each tool runs inside its container.
ALLAN_SETUP = ("source /opt/ros/humble/setup.bash && "
               "source /allan_ws/install/setup.bash")
KALIBR_SETUP = ("source /opt/ros/noetic/setup.bash && "
                "source /kalibr_ws/devel/setup.bash")

# Path to the Allan analysis script inside the allan container (the repo nests
# its scripts one level deeper than the workspace src dir).
ALLAN_ANALYSIS = ("/allan_ws/src/allan_variance_ros2/"
                  "src/allan_variance_ros2/scripts/analysis.py")

# --- Live preview ----------------------------------------------------------
PREVIEW_WIDTH = 640
PREVIEW_HEIGHT = 480
PREVIEW_FPS = 30

# --- On-chip calibration ---------------------------------------------------
# Health metric: |health| must be below this to be considered a good
# calibration (matches the "0.25 metric" in the on-chip README).
ONCHIP_HEALTH_PASS = 0.25
# Depth stream format required by the on-chip self-calibration routine.
ONCHIP_DEPTH = (256, 144, 90)  # width, height, fps

# --- IMU calibration -------------------------------------------------------
# Human-readable guidance per position. The LABEL of each entry must match the
# label the Intel script prints in its "Align to direction: [...] <label>"
# prompts (that string is how the GUI maps output to the visual). The hints are
# our own, describing the physical orientation. Order matches the script's
# bucket order: -Y, +X, +Y, -X, -Z, +Z gravity.
IMU_POSITIONS = [
    ("Mounting screw pointing down, device facing out",
     "Camera upright in its natural position, tripod/screw mount to the ground, lens facing you."),
    ("Mounting screw pointing left, device facing out",
     "Rotate 90\u00b0 about the lens axis so the mount points left (USB cable up)."),
    ("Mounting screw pointing up, device facing out",
     "Rotate another 90\u00b0 \u2014 camera upside down, mount/screw facing up."),
    ("Mounting screw pointing right, device facing out",
     "Rotate another 90\u00b0 so the mount points right (USB cable down)."),
    ("Viewing direction facing down",
     "Lay the camera lens-down on the table, RealSense logo facing up."),
    ("Viewing direction facing up",
     "Flip 180\u00b0 \u2014 lens facing up, RealSense logo face down."),
]
IMU_HOLD_SECONDS = 4  # how long to stay still per position
GRAVITY = 9.80665     # a good accel calibration norm sits near this


# --- Allan Variance (ROS2) -------------------------------------------------
# Defaults for the generated d455_imu_config.yaml.
ALLAN_DEFAULTS = {
    "imu_topic": "/camera/camera/imu",
    "imu_rate": 200,
    "measure_rate": 200,
    "sequence_duration": 43200,   # ~12 h
    "sequence_offset": 0,
}

# --- Kalibr (ROS1 Noetic) --------------------------------------------------
KALIBR_DEFAULTS = {
    # two-camera intrinsic (D455 infra1 + infra2)
    "models": "pinhole-radtan pinhole-radtan",
    "topics": "/camera/camera/infra1/image_rect_raw /camera/camera/infra2/image_rect_raw",
    "bag_freq": "10.0",
}

# --- ROS2 -> ROS1 bag conversion -------------------------------------------
# The RealSense wrapper records ROS2 bags (a folder), but Kalibr is ROS1-only
# and wants a single .bag file, so steps 2 and 3 need a conversion first.
#
# The typestore below is only a FALLBACK, used when the source bag doesn't
# embed its own message definitions; rosbags ignores it otherwise. Its built-in
# default is ros2_foxy, so naming the distro you actually recorded on is the
# safer choice. "(auto)" passes no flag at all.
BAG_TYPESTORE_AUTO = "(auto)"
BAG_TYPESTORES = (BAG_TYPESTORE_AUTO, "ros2_humble", "ros2_iron", "ros2_jazzy",
                  "ros2_galactic", "ros2_foxy", "ros2_eloquent", "ros2_dashing")
BAG_TYPESTORE_DEFAULT = "ros2_humble"

# AprilGrid target.yaml defaults (for the optional generator).
APRILGRID_DEFAULTS = {
    "tagRows": 6,
    "tagCols": 8,
    "tagSize": 0.07,
    "tagSpacing": 0.3,
}
