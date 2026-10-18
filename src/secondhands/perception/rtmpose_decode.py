"""RTMPose (SimCC head, COCO-17) preprocessing and decoding without torch or mmpose.

These functions are the NumPy half of `experiments/rtmpose_onnx_executorch.py`, kept
runtime-free so they can be tested without a model: `crop_box` turns a person box into
the mmpose centre and padded scale, `preprocess` warps that region to the 192x256 model
input and normalizes it, and `decode_simcc` maps the two SimCC output tensors back to
image pixels with a per-joint score.
"""

import numpy as np

INPUT_W, INPUT_H = 192, 256
MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)
SIMCC_SPLIT_RATIO = 2.0
SIMCC_X_BINS = int(INPUT_W * SIMCC_SPLIT_RATIO)  # 384
SIMCC_Y_BINS = int(INPUT_H * SIMCC_SPLIT_RATIO)  # 512


def crop_box(box, aspect=INPUT_W / INPUT_H, padding=1.25):
    """mmpose `bbox_xyxy2cs`: centre, padded scale, aspect fixed to the model input.

    `box` is `(x1, y1, x2, y2)` in image pixels; the result is `(centre, scale)` with
    `scale` the `(width, height)` of the region that becomes the model input.
    """
    x1, y1, x2, y2 = box
    center = np.array([(x1 + x2) / 2, (y1 + y2) / 2], dtype=np.float32)
    w, h = (x2 - x1) * padding, (y2 - y1) * padding
    if w > h * aspect:
        h = w / aspect
    else:
        w = h * aspect
    return center, np.array([w, h], dtype=np.float32)


def preprocess(rgb, center, scale):
    """Warp the padded box of an RGB image to 192x256 and normalize; `(1, 3, 256, 192)` float32.

    The experiment script took a BGR image from OpenCV and converted it; the perception
    backends hand over RGB frames, so there is no channel swap here.
    """
    import cv2

    w, h = scale
    src = np.array(
        [center - [w / 2, h / 2], center + [w / 2, -h / 2], center + [-w / 2, h / 2]],
        dtype=np.float32,
    )
    dst = np.array([[0, 0], [INPUT_W, 0], [0, INPUT_H]], dtype=np.float32)
    warp = cv2.getAffineTransform(src, dst)
    crop = cv2.warpAffine(rgb, warp, (INPUT_W, INPUT_H), flags=cv2.INTER_LINEAR)
    normalised = (crop.astype(np.float32) - MEAN) / STD
    return np.ascontiguousarray(normalised.transpose(2, 0, 1))[None]


def decode_simcc(simcc_x, simcc_y, center, scale):
    """argmax per axis / split ratio -> crop pixels -> image pixels; score = min(max_x, max_y).

    `simcc_x` is `(1, 17, 384)` and `simcc_y` is `(1, 17, 512)`. Returns
    `(crop_xy, image_xy, scores)` with the two coordinate arrays shaped `(17, 2)`.
    """
    x_loc = simcc_x[0].argmax(axis=1).astype(np.float32)
    y_loc = simcc_y[0].argmax(axis=1).astype(np.float32)
    scores = np.minimum(simcc_x[0].max(axis=1), simcc_y[0].max(axis=1))
    crop_xy = np.stack([x_loc, y_loc], axis=1) / SIMCC_SPLIT_RATIO
    image_xy = crop_xy / [INPUT_W, INPUT_H] * scale + center - scale / 2
    return crop_xy, image_xy, scores
