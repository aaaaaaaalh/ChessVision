"""Adapter for a loaded Ultralytics model. Class IDs depend on the trained weights."""


from math import hypot

from vision.localization import pixel_to_robot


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


def find_pieces(frame, matrix=None, *, digits=False, model=None, classes=None, min_area=80):
    """Detect dark discs or use YOLO. Unmapped classes never get invented scores."""
    import cv2
    from vision.image_utils import character_mask, synthetic_score

    pieces = []
    if model is not None:
        for hit in detect(model, frame):
            meta = (classes or {}).get(hit["class_id"])
            if not meta:
                continue
            team, score = meta
            if team not in ("red", "white") or score not in (1, 2, 3, 5, 10):
                raise ValueError("Invalid YOLO class mapping")
            pieces.append(dict(hit, team=team, score=score))
    else:
        black = cv2.inRange(frame, (0, 0, 0), (85, 85, 85))
        for contour in cv2.findContours(black, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            area = cv2.contourArea(contour)
            x, y, w, h = cv2.boundingRect(contour)
            if area < min_area or min(w, h) < 0.34 * max(w, h) or not 0.52 < area/(w*h) < 0.9:
                continue
            team, mask = character_mask(frame[y:y+h, x:x+w])
            if team is None:
                continue
            pieces.append(dict(u=x+(w-1)/2, v=y+(h-1)/2, team=team,
                               score=synthetic_score(mask) if digits else None))
    if matrix is not None:
        for p in pieces:
            p["x"], p["y"] = pixel_to_robot(p["u"], p["v"], matrix)
    return pieces


class Tracker:
    """One-to-one, nearest compatible match. Only current detections are returned."""
    def __init__(self, gate_mm=85):
        self.gate = gate_mm
        self.previous = {}
        self.counter = 0

    def update(self, pieces):
        current = [p.copy() for p in pieces]
        pairs = []
        for i, p in enumerate(current):
            for key, old in self.previous.items():
                if (p["team"], p["score"]) != (old["team"], old["score"]):
                    continue
                distance = hypot(old["x"] - p["x"], old["y"] - p["y"])
                if distance < self.gate:
                    pairs.append((distance, i, key))
        used = set()
        for _, i, key in sorted(pairs):
            if key not in used and "id" not in current[i]:
                current[i]["id"] = key
                used.add(key)
        for p in current:
            if "id" not in p:
                p["id"] = self.counter
                self.counter += 1
        self.previous = {p["id"]: p for p in current}
        return current
