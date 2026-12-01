import numpy as np
from PIL import Image
import plate_engine as pe

D2L = {"0":"O","1":"I","5":"S","8":"B","2":"Z","6":"G","4":"A","7":"T"}
L2D = {"O":"0","I":"1","S":"5","B":"8","Z":"2","G":"6","A":"4","T":"7","D":"0","Q":"0"}

# (letters, digits, letters)
FORMATS = {8: (3, 3, 2)}

def fix(p):
    f = FORMATS.get(len(p))
    if not f: return p
    a, b, c = f
    return ("".join(D2L.get(ch, ch) for ch in p[:a])
          + "".join(L2D.get(ch, ch) for ch in p[a:a+b])
          + "".join(D2L.get(ch, ch) for ch in p[a+b:]))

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
    W, H = im.size
    b = pe._detect(im)
    if b is None:
        return {"plate": "", "raw": "", "confidence": 0.0}
    cx, cy, bw, bh = b
    m = pe.MARGIN
    box = (max(0, cx - bw/2*(1+m)), max(0, cy - bh/2*(1+m)),
           min(W, cx + bw/2*(1+m)), min(H, cy + bh/2*(1+m)))
    crop = im.crop(tuple(int(v) for v in box)).convert("L").resize((128, 64), Image.BILINEAR)
    x = ((np.asarray(crop, np.float32) / 255. - .5) / .5)[None, None]
    lg = pe.rea.run(None, {"x": x})[0][0]
    e = np.exp(lg - lg.max(-1, keepdims=True))
    pr = e / e.sum(-1, keepdims=True)
    idx = pr.argmax(-1)
    s, confs, prev = [], [], 0
    for t, k in enumerate(idx):
        if k != prev and k != 0:
            s.append(pe.CH[k - 1]); confs.append(pr[t, k])
        prev = k
    raw = "".join(s)
    conf = float(min(confs)) if confs else 0.0
    return {"plate": fix(raw), "raw": raw, "confidence": round(conf, 3)}
