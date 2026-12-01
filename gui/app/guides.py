"""Human-facing explanations of every calibration step.

Kept in one place so the per-window "How this works" panels and the
Calibration Guide window cannot drift apart, and so the wording can be
improved without touching UI code.

Each entry: what the step does, what you must have before running it, what it
writes into /data, and the mistakes that actually cost people a re-run.
"""

STEPS = {
    "onchip": {
        "title": "On-Chip Depth Calibration",
        "stage": "On-device",
        "what": "Runs the camera's own depth self-calibration on its internal "
                "processor and, if the result is good enough, writes the new "
                "depth table into the camera. Nothing is computed on the host "
                "and no ROS is involved.",
        "needs": ["A RealSense camera on USB 3.0 (not through a hub)",
                  "A plain white wall, at least 1 m away, evenly lit and free "
                  "of glare",
                  "The camera square to the wall, not tilted"],
        "produces": ["A health score. Below 0.25 it passes and is written to "
                     "the camera; at 0.25 or above nothing is written."],
        "tips": ["'Slow' is the most accurate preset and is worth the extra "
                 "seconds.",
                 "A textured, shadowed or off-white wall is the usual cause "
                 "of a failing score.",
                 "This fixes depth accuracy only — it has nothing to do with "
                 "the IMU or the VIO pipeline below."],
    },
    "imu": {
        "title": "IMU Intrinsic Calibration",
        "stage": "On-device",
        "what": "Runs Intel's official 6-position accelerometer/gyroscope "
                "routine and, on success, stores the result in the camera's "
                "onboard memory. The window shows which orientation to hold "
                "next and advances on its own once each one is captured.",
        "needs": ["A RealSense model that has an IMU (D435i, D455, T265)",
                  "A flat, stable surface — not hand-held",
                  "About 4 s held still in each of 6 orientations"],
        "produces": ["Accelerometer/gyroscope intrinsics written to the "
                     "camera when 'Write result to device EEPROM' is ticked",
                     "Optional raw accel/gyro text files in /data"],
        "tips": ["Let the USB cable hang free — its weight alone can tilt the "
                 "camera enough to fail a position.",
                 "This measures the IMU's scale and bias. Allan Variance "
                 "(step 1) measures its noise; they are different things and "
                 "both are useful."],
    },
    "allan": {
        "title": "Allan Variance → imu.yaml",
        "stage": "1 · VIO pipeline",
        "what": "Measures the IMU's noise characteristics from a long, "
                "completely stationary recording and writes the imu.yaml that "
                "Kalibr needs in order to weigh the IMU against the camera.",
        "needs": ["A ROS2 bag of the IMU recorded while the camera sat "
                  "perfectly still — several hours is normal",
                  "The IMU topic name (e.g. /camera/camera/imu) and its rate"],
        "produces": ["allan_variance.csv, then imu.yaml plus accel/gyro plots, "
                     "all in /data"],
        "tips": ["Two stages: 'Compute CSV' reads the whole bag and is slow, "
                 "then 'Analyze' turns it into imu.yaml. Run both — imu.yaml "
                 "does not appear until the second one finishes.",
                 "Any movement during the recording, even a bumped desk, "
                 "invalidates the noise model.",
                 "This step reads a ROS2 bag directly and needs no conversion."],
    },
    "bagconvert": {
        "title": "ROS2 → ROS1 Bag Converter",
        "stage": "·  Between steps 1 and 2",
        "what": "Rewrites a ROS2 recording as a ROS1 .bag. Kalibr is ROS1-only "
                "while the RealSense wrapper records ROS2, so both Kalibr "
                "steps need this conversion first.",
        "needs": ["A ROS2 bag folder — the one that contains metadata.yaml"],
        "produces": ["A .bag file in /data, which the two Kalibr windows will "
                     "then list"],
        "tips": ["Check the topic list shown above before converting: the "
                 "topic named in your imu.yaml has to actually be in the bag.",
                 "'typestore' only matters for bags that don't carry their own "
                 "message definitions — set it to the distro you recorded on.",
                 "'Verify' runs ROS1's own rosbag info, so it shows exactly "
                 "what Kalibr will see."],
    },
    "kalibr_intrinsic": {
        "title": "Kalibr Camera Intrinsics → camchain.yaml",
        "stage": "2 · VIO pipeline",
        "what": "Solves each camera's lens model — focal length, principal "
                "point and distortion — from a recording of the cameras "
                "viewing an AprilGrid, and writes the camchain that the "
                "extrinsic step consumes.",
        "needs": ["A ROS1 .bag of the cameras viewing the AprilGrid (convert "
                  "one first if you recorded in ROS2)",
                  "A target.yaml describing the exact grid you filmed",
                  "The image topic names and camera/distortion models"],
        "produces": ["camchain-<bag>.yaml and a PDF report in /data"],
        "tips": ["Fill the frame from many angles and distances, keeping the "
                 "whole grid visible in both cameras.",
                 "tagSpacing is a fraction of tagSize, not a distance in "
                 "metres.",
                 "Show the grid large and evenly lit — a TV or projector beats "
                 "a small print."],
    },
    "kalibr_extrinsic": {
        "title": "Kalibr Camera–IMU Extrinsics",
        "stage": "3 · VIO pipeline",
        "what": "Finds the rigid transform between the camera and IMU frames, "
                "plus the time offset between their clocks, using the camchain "
                "and imu.yaml produced by the earlier steps.",
        "needs": ["A ROS1 .bag of the rig moving in front of the AprilGrid",
                  "camchain.yaml from step 2",
                  "imu.yaml from step 1",
                  "The same target.yaml used for the intrinsics"],
        "produces": ["A camchain-imucam yaml, an imu result yaml and a PDF "
                     "report in /data"],
        "tips": ["Excite all six axes — three rotations and three "
                 "translations. Gentle panning is not enough for the solver.",
                 "A good result looks like sub-pixel mean reprojection error "
                 "and a baseline matching your camera's spec sheet.",
                 "The topic named inside imu.yaml must exist in this bag."],
    },
}

# Dashboard / guide ordering. On-device steps are independent of the VIO
# pipeline; within the pipeline the order is a real dependency chain.
ON_DEVICE = ["onchip", "imu"]
PIPELINE = ["allan", "bagconvert", "kalibr_intrinsic", "kalibr_extrinsic"]

OVERVIEW = (
    "Two independent tracks. The on-device steps calibrate the camera "
    "hardware itself and need nothing but the camera and a wall. The VIO "
    "pipeline turns recordings into the yaml files a visual-inertial SLAM "
    "stack expects, and its steps feed each other in order: Allan Variance "
    "produces imu.yaml, Kalibr Intrinsics produces camchain.yaml, and the "
    "extrinsic step needs both. Everything is read from and written to the "
    "shared data/ folder."
)

# Artifacts the pipeline produces, in dependency order. Each entry is
# (label, kind, hint) where `kind` is resolved by core/pipeline.py.
ARTIFACTS = [
    ("ROS2 bag (recording)", "ros2_bag",
     "Recorded with the RealSense ROS2 wrapper; drop the folder in data/."),
    ("target.yaml (AprilGrid)", "target",
     "Describes the grid you filmed. Generate one in the Intrinsics window."),
    ("imu.yaml (IMU noise)", "imu_yaml",
     "From Allan Variance, stage 2. Needed by the extrinsic step."),
    ("ROS1 .bag (converted)", "ros1_bag",
     "From the bag converter. Needed by both Kalibr steps."),
    ("camchain.yaml (intrinsics)", "camchain",
     "From Kalibr Camera Intrinsics. Needed by the extrinsic step."),
]
