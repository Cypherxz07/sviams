import numpy as np
from PIL import Image
import plate_engine as pe

def _to_pil(image):
    if isinstance(image, str):
        return Image.open(image)
    if isinstance(image, np.ndarray):
        if image.ndim == 3 and image.shape[2] == 4:
            image = image[:, :, :3]
        return Image.fromarray(image[:, :, ::-1].copy())  # camera gives BGR
    return image

def read_plate(image=None):
    """Returns plate, raw model text, confidence."""
    if image is None:
        return {"plate": "", "raw": "", "confidence": 0.0}
    im = _to_pil(image).convert("RGB")
    box = pe._detect(im)
    if box is None:
        return {"plate": "", "raw": "", "confidence": 0.0}
    crop = pe._crop_box(im, box)
    if crop is None:
        return {"plate": "", "raw": "", "confidence": 0.0}
    logits = pe._reader_logits(crop)
    shifted = logits - logits.max(axis=-1, keepdims=True)
    exp_logits = np.exp(shifted)
    pr = exp_logits / exp_logits.sum(axis=-1, keepdims=True)
    idx = pr.argmax(-1)
    s, confs, prev = [], [], 0
    for t, k in enumerate(idx):
        if k != prev and k != 0:
            s.append(pe.CH[k - 1]); confs.append(pr[t, k])
        prev = k
    raw = "".join(s)
    conf = float(min(confs)) if confs else 0.0
    return {"plate": raw, "raw": raw, "confidence": round(conf, 3)}
