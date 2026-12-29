"""Run explicitly with a reviewed local dataset. No automatic downloads."""
import argparse
from pathlib import Path

import yaml


def run(mode):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    parser.add_argument("--data", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--device")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch", type=int, default=2)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--check", action="store_true", help="check inputs without loading torch")
    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    data = args.data or Path(cfg["data"])
    weights = args.weights or Path(cfg["model"])
    spec = yaml.safe_load(data.read_text(encoding="utf-8"))
    if not spec.get("names") or not spec.get("path"):
        parser.error("Agree on class IDs and provide a dataset YAML with names and absolute path")
    root = Path(spec["path"])
    if not root.is_absolute() or not all((root / spec[s]).is_dir() for s in ("train", "val")):
        parser.error("Use an absolute dataset root with train and val image directories")
    if mode == "val" and not args.weights:
        parser.error("Supply --weights trained_chess.pt for validation")
    if not weights.is_file() or min(args.batch, args.epochs, args.imgsz) < 1:
        parser.error("Provide local weights and positive training parameters")
    if args.check:
        print("Configuration and input paths OK")
        return

    from ultralytics import YOLO
    model = YOLO(str(weights))
    options = dict(data=str(data.resolve()), device=args.device or cfg["device"], workers=0,
                   batch=args.batch, imgsz=args.imgsz, plots=False, project=str(Path("runs").resolve()))
    if mode == "train":
        model.train(**options, epochs=args.epochs, cache=False, amp=False)
    else:
        model.val(**options, save_json=False)


if __name__ == "__main__":
    run("train")
