import sys
import time
from picamera2 import Picamera2
from picamera2 import controls as c
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QLabel, QSizePolicy

CTRL = {
    "ExposureValue": -2.0,
    "AeConstraintMode": c.AeConstraintModeEnum.Highlight,
    "AeExposureMode": c.AeExposureModeEnum.Short,
    "Sharpness": 1.5,
}

class Camera:
    def __init__(self):
        self.picam2 = Picamera2()
        self.preview_cfg = self.picam2.create_preview_configuration(
            main={"size": (640, 480), "format": "RGB888"}, controls=CTRL)
        self.still_cfg = self.picam2.create_still_configuration(controls=CTRL)
        self.picam2.configure(self.preview_cfg)
        self.widget = QLabel()
        self.widget.setAlignment(Qt.AlignCenter)
        self.widget.setStyleSheet("background:black")
        self.widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.timer = QTimer()
        self.timer.timeout.connect(self._update)

    def start(self):
        self.picam2.start()        # about 12 fps

    def _update(self):
        arr = self.picam2.capture_array("main")
        h, w = arr.shape[:2]
        img = QImage(arr.data, w, h, 3 * w, QImage.Format_BGR888)
        pix = QPixmap.fromImage(img).scaled(
            self.widget.size(), Qt.KeepAspectRatio, Qt.FastTransformation)
        self.widget.setPixmap(pix)

    def capture(self, callback):
        self.timer.stop()
        self.picam2.switch_mode(self.still_cfg)
        print(self.picam2.capture_metadata().get("ExposureTime"), file=sys.stderr)
        for _ in range(5):
            self.picam2.capture_array("main")
        arr = self.picam2.capture_array("main")
        self.picam2.switch_mode(self.preview_cfg)
        callback(arr)

    def resume(self):
        self.timer.start(80)

    def pause(self):
        self.timer.stop()

    def to_pixmap(self, arr, size):
        h, w = arr.shape[:2]
        img = QImage(arr.data, w, h, 3 * w, QImage.Format_BGR888)
        return QPixmap.fromImage(img).scaled(size, Qt.KeepAspectRatio, Qt.FastTransformation)