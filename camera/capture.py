"""Compatibility entry point for python camera/capture.py --side front."""
if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from vision.camera import main

    main()
