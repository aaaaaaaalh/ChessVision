import argparse
from pathlib import Path
import time
import cv2
import yaml

parser = argparse.ArgumentParser()
parser.add_argument('--side', choices=['front', 'rear'], required=True)
side = parser.parse_args().side
index = yaml.safe_load(Path('configs/camera.yaml').read_text())[side]
cap = cv2.VideoCapture(index)
try:
    ok, frame = cap.read()
    if not ok or not cv2.imwrite(f'runs/{side}-{time.time_ns()}.jpg', frame):
        raise RuntimeError('Capture failed')
finally:
    cap.release()
