"""Capture one UVC frame. Use python -m vision.camera --side front."""
import argparse
from contextlib import ExitStack, contextmanager
from pathlib import Path
import time

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def streams(sides=("front", "rear")):
    """Open one or both cameras; hold no frame history."""
    config = yaml.safe_load((ROOT / "configs/camera.yaml").read_text(encoding="utf-8"))
    with ExitStack() as stack:
        devices = {}
        for side in sides:
            camera = cv2.VideoCapture(config[side])
            stack.callback(camera.release)
            if not camera.isOpened():
                raise RuntimeError(f"Cannot open {side}")
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            devices[side] = camera
        yield devices


def read_frames(devices):
    frames = {}
    for side, camera in devices.items():
        if not camera.grab():
            raise RuntimeError(f"Cannot grab {side}")
    for side, camera in devices.items():
        ok, image = camera.retrieve()
        if not ok:
            raise RuntimeError(f"Cannot retrieve {side}")
        frames[side] = image
    return frames


def capture(side):
    with streams([side]) as devices:
        return read_frames(devices)[side]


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
