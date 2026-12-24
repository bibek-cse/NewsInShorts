"""Turn a photograph into a moving shot.

Depth Anything V2 Small (Apache-2.0) estimates how far every point is, once per photo. The renderer
then moves near things more than far ones, which looks like a real camera gliding past the scene.
Without the model, a simple floor-to-horizon depth is used, so an edition never stops for it."""
import os
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from . import DATA

URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx"
NAME = "depth-anything-v2-small.onnx"


@lru_cache(1)
def _session():
    import httpx
    import onnxruntime
    folder = Path(os.environ.get("KOKORO_DIR", DATA / "models"))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / NAME
    if not path.exists():
        print("Downloading the depth model (first run only)")
        tmp = path.with_suffix(".part")
        with httpx.stream("GET", URL, follow_redirects=True, timeout=300) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for part in r.iter_bytes(1 << 20):
                    f.write(part)
        tmp.rename(path)
    return onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])


def floor(h, w):
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    return np.repeat(np.clip((y - .35) / .65, 0, 1), w, axis=1)


def near(img):
    """0 for the farthest point, 1 for the nearest, softened so that edges do not tear."""
    h, w = img.shape[:2]
    if os.environ.get("NIS_DEPTH") == "off":
        return floor(h, w)
    try:
        k = 518 / min(h, w)
        nh, nw = (max(14, round(x * k / 14) * 14) for x in (h, w))
        x = cv2.cvtColor(cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
        x = ((x - [.485, .456, .406]) / [.229, .224, .225]).astype(np.float32).transpose(2, 0, 1)[None]
        s = _session()
        d = np.squeeze(s.run(None, {s.get_inputs()[0].name: x})[0]).astype(np.float32)
        lo, hi = np.percentile(d, [2, 98])
        if hi - lo < 1e-3:
            return floor(h, w)
        d = np.clip((d - lo) / (hi - lo), 0, 1)
        d = cv2.dilate(d, np.ones((7, 7), np.uint8))                  # keep the stretch behind near things, not on them
        d = cv2.GaussianBlur(d, (0, 0), 5)
        return cv2.resize(d, (w, h), interpolation=cv2.INTER_LINEAR)
    except Exception as exc:
        print("Depth model unavailable, using a simple floor:", type(exc).__name__)
        return floor(h, w)
