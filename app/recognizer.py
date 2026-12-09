import re
import numpy as np
import cv2
from PIL import Image
import plate_engine as pe

DUAL = False
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
PLATE_RE = re.compile(r"^[A-Z]{3}\d{2,3}[A-Z]{2}$")

D2L = {"0":"O","1":"I","5":"S","8":"B","2":"Z","6":"G","4":"A","7":"T"}
L2D = {"O":"0","I":"1","S":"5","B":"8","Z":"2","G":"6","A":"4","T":"7","D":"0","Q":"0"}

def fix(p):
    if len(p) != 8: return p
    return ("".join(D2L.get(c, c) for c in p[:3])
          + "".join(L2D.get(c, c) for c in p[3:6])
          + "".join(D2L.get(c, c) for c in p[6:]))

def _to_pil(image):
    if isinstance(image, str):
        return Image.open(image)
    if isinstance(image, np.ndarray):
        if image.ndim == 3 and image.shape[2] == 4:
            image = image[:, :, :3]
        return Image.fromarray(image[:, :, ::-1].copy())  # camera gives BGR
    return image

def _probs(logits):
    e = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)

def _pad(im, s):
    W, H = im.size
    c = Image.new("RGB", (int(W*s), int(H*s)), (114, 114, 114))
    c.paste(im, ((c.width - W)//2, (c.height - H)//2))
    return c

def read_plate(image=None):
    empty = {"plate": "", "raw": "", "confidence": 0.0}
    if image is None:
        return empty
    im = _to_pil(image).convert("RGB")
    box = pe._detect(im)
    if box is None:
        im = _pad(im, 2.0)
        box = pe._detect(im)
    if box is None:
        return empty
    crop = pe._crop_box(im, box)
    if crop is None:
        return empty
    pr = _probs(pe._reader_logits(crop))
    if DUAL:
        g = _clahe.apply(np.asarray(crop.convert("L")))
        pr = (pr + _probs(pe._reader_logits(Image.fromarray(g)))) / 2
    idx = pr.argmax(-1)
    s, confs, prev = [], [], 0
    for t, k in enumerate(idx):
        if k != prev and k != 0:
            s.append(pe.CH[k - 1]); confs.append(pr[t, k])
        prev = k
    raw = "".join(s)
    conf = float(min(confs)) if confs else 0.0
    plate = fix(raw)
    if not PLATE_RE.match(plate):
        conf = min(conf, 0.3)
    return {"plate": plate, "raw": raw, "confidence": round(conf, 3)}