#!/usr/bin/env bash
#
# Build all three images (gui + ROS1 kalibr + ROS2 allan), start the ROS
# service containers, and launch the GUI.
#
#   ./run.sh             build (cached) and run
#   ./run.sh --rebuild   force a clean rebuild of all images
#   ./run.sh --gui-only  skip rebuilding/starting ROS services (faster; on-chip
#                        + IMU + diagnostics only)
#
# Requires Docker (with the `docker compose` plugin), an X11 desktop session,
# and a RealSense camera on USB 3.0 for the on-device steps.
#
# Heads-up: the kalibr image is a large, slow first build (ROS1 + C++).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

REBUILD=0
GUI_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --rebuild)  REBUILD=1 ;;
    --gui-only) GUI_ONLY=1 ;;
    *) echo "Unknown option: $arg"; exit 1 ;;
  esac
done

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not installed."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "ERROR: 'docker compose' plugin not available."; exit 1; }
[ -n "${DISPLAY:-}" ] || { echo "ERROR: \$DISPLAY not set; run from a desktop session."; exit 1; }

mkdir -p "$HERE/data"

BUILD_ARGS=()
[ "$REBUILD" -eq 1 ] && BUILD_ARGS+=(--no-cache)

if [ "$GUI_ONLY" -eq 1 ]; then
  echo ">> Building GUI image only..."
  docker compose build "${BUILD_ARGS[@]}" gui
else
  echo ">> Building all images (kalibr is large; first build is slow)..."
  docker compose build "${BUILD_ARGS[@]}"
  echo ">> Starting ROS service containers..."
  docker compose up -d allan kalibr
fi

# Allow the container to reach the X server; revoke on exit.
xhost +local:root >/dev/null 2>&1 || true
cleanup() {
  xhost -local:root >/dev/null 2>&1 || true
  echo ">> Stopping containers..."
  docker compose down >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo ">> Launching GUI..."
# Run the GUI in the foreground; closing the window exits and triggers cleanup.
docker compose run --rm --name rscal-gui-run gui
