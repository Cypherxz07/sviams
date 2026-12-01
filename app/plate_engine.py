import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

MODEL_DIR = Path(os.environ.get(
    "SVIAMS_MODEL_DIR", Path(__file__).resolve().parents[1] / "models"
)).expanduser()
DETECTOR_PATH = Path(os.environ.get(
    "SVIAMS_DETECTOR_MODEL", MODEL_DIR / "plate_detector_fp32.onnx"
)).expanduser()
READER_PATH = Path(os.environ.get(
    "SVIAMS_READER_MODEL", MODEL_DIR / "sh_reader_syn_ft_192_best_192x64_fp32.onnx"
)).expanduser()
CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MARGIN = 0.12
DETECTOR_SIZE = 640
READER_WIDTH = 192
READER_HEIGHT = 64
DETECT_THRESHOLD = 0.25


def _session(path):
    if not path.is_file():
        raise FileNotFoundError(f"ONNX model not found: {path}")
    options = ort.SessionOptions()
    options.intra_op_num_threads = max(1, min(2, os.cpu_count() or 1))
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )


det = _session(DETECTOR_PATH)
rea = _session(READER_PATH)
_det_input = det.get_inputs()[0]
_rea_input = rea.get_inputs()[0]
_rea_output = rea.get_outputs()[0]


def _check_fixed_shape(meta, expected, label):
    shape = meta.shape
    if len(shape) != len(expected):
        raise RuntimeError(f"{label} must have rank {len(expected)}, got {shape}")
    for actual, wanted in zip(shape, expected):
        if isinstance(actual, int) and actual != wanted:
            raise RuntimeError(f"{label} expected shape {expected}, got {shape}")


_check_fixed_shape(_det_input, (1, 3, DETECTOR_SIZE, DETECTOR_SIZE), "detector input")
_check_fixed_shape(_rea_input, (1, 1, READER_HEIGHT, READER_WIDTH), "reader input")
if isinstance(_rea_output.shape[-1], int) and _rea_output.shape[-1] != len(CH) + 1:
    raise RuntimeError(
        f"reader output has {_rea_output.shape[-1]} classes; expected blank plus {len(CH)} characters"
    )
if isinstance(_rea_output.shape[-2], int) and _rea_output.shape[-2] != 48:
    raise RuntimeError(f"reader output must have 48 timesteps, got {_rea_output.shape}")


def _detect(im):
    if not isinstance(im, Image.Image) or im.width <= 0 or im.height <= 0:
        return None
    width, height = im.size
    scale = min(DETECTOR_SIZE / width, DETECTOR_SIZE / height)
    resized_width = max(1, round(width * scale))
    resized_height = max(1, round(height * scale))
    pad_x = (DETECTOR_SIZE - resized_width) // 2
    pad_y = (DETECTOR_SIZE - resized_height) // 2
    canvas = Image.new("RGB", (DETECTOR_SIZE, DETECTOR_SIZE), (114, 114, 114))
    canvas.paste(im.resize((resized_width, resized_height), Image.Resampling.BILINEAR), (pad_x, pad_y))
    tensor = np.asarray(canvas, np.float32).transpose(2, 0, 1)[None] / 255.0
    outputs = det.run(None, {_det_input.name: tensor})
    if not outputs or outputs[0] is None:
        return None
    output = np.asarray(outputs[0])
    if output.ndim != 3 or output.shape[0] != 1:
        raise RuntimeError(f"unexpected detector output shape: {output.shape}")
    if 5 <= output.shape[1] <= 256 and output.shape[2] > output.shape[1]:
        candidates = output[0].T
    elif 5 <= output.shape[2] <= 256 and output.shape[1] > output.shape[2]:
        candidates = output[0]
    else:
        raise RuntimeError(f"unexpected detector output shape: {output.shape}")
    best_index = int(np.argmax(candidates[4]))
    if not np.isfinite(candidates[:5, best_index]).all() or candidates[4, best_index] < DETECT_THRESHOLD:
        return None
    center_x, center_y, box_width, box_height = candidates[:4, best_index]
    if box_width <= 0 or box_height <= 0:
        return None
    x1 = (center_x - box_width / 2 - pad_x) / scale
    y1 = (center_y - box_height / 2 - pad_y) / scale
    x2 = (center_x + box_width / 2 - pad_x) / scale
    y2 = (center_y + box_height / 2 - pad_y) / scale
    x1, x2 = np.clip((x1, x2), 0, width)
    y1, y2 = np.clip((y1, y2), 0, height)
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2 - x1, y2 - y1


def _crop_box(im, box):
    width, height = im.size
    center_x, center_y, box_width, box_height = box
    if not np.isfinite(box).all() or box_width <= 0 or box_height <= 0:
        return None
    x1 = max(0, int(np.floor(center_x - box_width * (1 + MARGIN) / 2)))
    y1 = max(0, int(np.floor(center_y - box_height * (1 + MARGIN) / 2)))
    x2 = min(width, int(np.ceil(center_x + box_width * (1 + MARGIN) / 2)))
    y2 = min(height, int(np.ceil(center_y + box_height * (1 + MARGIN) / 2)))
    if x2 <= x1 or y2 <= y1:
        return None
    return im.crop((x1, y1, x2, y2))


def _reader_logits(im):
    crop = im.convert("L").resize(
        (READER_WIDTH, READER_HEIGHT), Image.Resampling.BILINEAR
    )
    tensor = ((np.asarray(crop, np.float32) / 255.0 - 0.5) / 0.5)[None, None]
    outputs = rea.run(None, {_rea_input.name: tensor})
    if not outputs or outputs[0] is None:
        raise RuntimeError("reader returned no output")
    logits = np.asarray(outputs[0])
    if logits.ndim != 3 or logits.shape[0] != 1 or logits.shape[1] != 48 or logits.shape[2] != len(CH) + 1:
        raise RuntimeError(f"unexpected reader output shape: {logits.shape}")
    if not np.isfinite(logits).all():
        raise RuntimeError("reader returned non-finite logits")
    return logits[0]


def _decode_greedy(logits):
    predictions = logits.argmax(axis=-1)
    characters = []
    previous = 0
    for index in predictions:
        index = int(index)
        if index != previous and index != 0:
            characters.append(CH[index - 1])
        previous = index
    return "".join(characters)


def recognize(im):
    if not isinstance(im, Image.Image):
        raise TypeError("recognize expects a PIL image")
    image = im.convert("RGB")
    box = _detect(image)
    if box is None:
        return ""
    crop = _crop_box(image, box)
    if crop is None:
        return ""
    return _decode_greedy(_reader_logits(crop))
