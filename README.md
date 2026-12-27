# ChessVision

Chinese chess perception for an autonomous competition robot. Jetson model pending, STM32 motion control, front and rear UVC cameras. Start with YOLO26n and compare YOLO26s after collecting official pieces.

## Windows development

Use Python 3.10.11 and the exact PyTorch and Ultralytics versions in requirements.txt. See docs/ENVIRONMENT.md for the verified machine.

    git clone https://github.com/aaaaaaaalh/ChessVision.git
    cd ChessVision
    py -3.10 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m pip check
    .venv\Scripts\python.exe scripts/predict.py

The smoke test downloads official weights and uses the bundled bus photo. It requires a CUDA GPU. Run commands from the repository root.

## Collaboration

Keep main stable. Branch from updated main with git switch -c feature/camera or the relevant branch. Push your branch and open a pull request.

- feature/camera owns capture
- feature/dataset owns data and annotations
- feature/training owns YOLO experiments
- feature/opencv owns classical vision

All three members must agree on class IDs in datasets/chess.yaml before changes. Keep images, videos and weights outside Git history. Evaluate Git LFS later. MIT covers project code. Review Ultralytics licensing separately.
