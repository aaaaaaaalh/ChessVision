"""Validate local chess weights with the same inputs as training."""
if __package__:
    from .train import run
else:
    from train import run


if __name__ == "__main__":
    run("val")
