"""Adapter for a loaded Ultralytics model. Class IDs depend on the trained weights."""


def detect(model, frame, confidence=0.5):
    """Return pixel centers, class IDs and confidences without guessing team or score."""
    result = model.predict(source=frame, conf=confidence, verbose=False)[0]
    boxes = result.boxes
    if boxes is None:
        return []
    return [
        {"u": u, "v": v, "class_id": int(label), "confidence": prob}
        for (u, v, _, _), label, prob in zip(
            boxes.xywh.tolist(), boxes.cls.tolist(), boxes.conf.tolist()
        )
    ]
