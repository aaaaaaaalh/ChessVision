"""ChessVision entry point. Hardware stays closed unless a camera is requested."""
import argparse
from pathlib import Path
import time

from simulation.simulator import DT, Match


def inspect_source(args):
    import cv2
    import yaml
    from vision.camera import read_frames, streams
    from vision.detector import find_pieces, Tracker
    from vision.localization import calibrate

    config = yaml.safe_load(args.calibration.read_text(encoding="utf-8")) if args.calibration else {}
    matrix = None
    if "pixels" in config:
        matrix, error = calibrate(config["pixels"], config["points_mm"])
        print(f"Calibration residual: {error:.2f} mm")
    classes = {int(k): v for k, v in config.get("classes", {}).items()}
    model = None
    if args.weights:
        if not args.weights.is_file() or not classes:
            raise SystemExit("Supply local chess weights and a classes mapping in --calibration")
        from ultralytics import YOLO
        model = YOLO(str(args.weights))
    tracker = Tracker()

    def process(frame):
        if "size" in config and list(frame.shape[1::-1]) != config["size"]:
            raise ValueError("Calibration resolution mismatch")
        if "camera_matrix" in config:
            import numpy as np
            frame = cv2.undistort(frame, np.array(config["camera_matrix"], float),
                                  np.array(config["distortion"], float))
        hits = find_pieces(frame, matrix, model=model, classes=classes)
        if matrix is not None:
            hits = tracker.update(hits)
        if args.show:
            for p in hits:
                pt = round(p["u"]), round(p["v"])
                cv2.circle(frame, pt, 5, (0, 255, 255), 2)
                cv2.putText(frame, f"{p['team']} {p['score'] or '?'}", pt, 0, 0.5, (0, 200, 255))
            cv2.imshow("ChessVision", frame)
        return hits

    if args.source in ("front", "rear"):
        with streams([args.source]) as cameras:
            for _ in range(args.frames):
                hits = process(read_frames(cameras)[args.source])
                if args.show and cv2.waitKey(1) & 255 in (27, ord("q")):
                    break
    else:
        frame = cv2.imread(args.source)
        if frame is None:
            raise SystemExit("Cannot read image")
        hits = process(frame)
        if args.show:
            cv2.waitKey(0)
    print(f"{len(hits)} detections", hits)


def run(args):
    def reset():
        return Match(args.seed, args.team, args.golden, args.visual)

    game = reset()
    paused = False
    while not game.done and game.elapsed < args.seconds:
        start = time.monotonic()
        if not paused:
            game.step()
        if args.show:
            import cv2
            cv2.imshow("ChessVision", game.render(paused))
            delay = 80 if paused else max(1, round((DT - time.monotonic() + start) * 1000))
            key = cv2.waitKey(delay) & 255
            if key in (27, ord("q")) or cv2.getWindowProperty("ChessVision", cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord(" "):
                paused = not paused
            if key == ord("r"):
                game, paused = reset(), False
    complete = game.done
    game.stop()
    print("FINAL" if complete else "PREVIEW", f"{game.elapsed:.2f}s", game.scores(),
          "source:", "image" if args.visual else "ideal", "motors: STOP")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--team", choices=["red", "white", "both"], default="both")
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--golden", action="store_true", help="60 s, stop on first goal")
    parser.add_argument("--show", action="store_true", help="display OpenCV window")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--visual", action="store_true", help="use synthetic image observations")
    source.add_argument("--source", help="image file or front/rear camera (observation only)")
    parser.add_argument("--frames", type=int, default=1, help="camera frame limit")
    parser.add_argument("--calibration", type=Path, help="per-camera YAML")
    parser.add_argument("--weights", type=Path, help="local chess YOLO weights")
    args = parser.parse_args()
    if not 0 < args.seconds <= 120 or not 1 <= args.frames <= 10000:
        parser.error("Use 0 < seconds <= 120 and 1 <= frames <= 10000")
    if (args.weights or args.calibration) and not args.source:
        parser.error("Use --source to inspect images with calibration or weights")
    if args.visual or args.show or args.source:
        import cv2
        cv2.setNumThreads(1)
    try:
        if args.source:
            inspect_source(args)
        else:
            run(args)
    finally:
        if args.show:
            cv2.destroyAllWindows()
