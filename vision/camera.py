"""Capture one UVC frame. Use python -m vision.camera --side front."""
import argparse
from pathlib import Path
import time

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[1]


def capture(side):
    config = yaml.safe_load((ROOT / "configs/camera.yaml").read_text(encoding="utf-8"))
    cap = cv2.VideoCapture(config[side])
    try:
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"Capture failed for {side} camera")
        return frame
    finally:
        cap.release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=["front", "rear"], required=True)
    side = parser.parse_args().side
    out = ROOT / "runs" / f"{side}-{time.time_ns()}.jpg"
    out.parent.mkdir(exist_ok=True)
    if not cv2.imwrite(str(out), capture(side)):
        raise RuntimeError(f"Failed to write {out}")
    print(out)


if __name__ == "__main__":
    main()
