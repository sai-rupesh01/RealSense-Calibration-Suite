"""Entry point. Run with:  python3 -m app.main"""
import logging

from app.core.logger import configure, get_logger


def main():
    configure(logging.INFO)
    log = get_logger(__name__)
    log.info("Starting RealSense Calibration Suite\u2026")

    # Import after logging is configured so module-load warnings are captured.
    from app.ui.main_window import App

    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
