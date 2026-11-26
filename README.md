# SVIAMS: Smart Vehicle Identification and Access Management System

Handheld gate device (Raspberry Pi 4) that reads a vehicle's number plate (YOLOv8n detector + LPRNet reader, ONNX) and verifies it against a reusable RFID tag (RC522). A Flask admin site manages tags and visit logs.

## Layout
- app/     PyQt5 kiosk (camera preview, entry/exit, RFID, local database)
- admin/   Flask admin site (tags, visits, events, CSV export)
- models/  plate_det.onnx, plate_reader.onnx (not tracked if large)

## Hardware
Raspberry Pi 4B, CSI camera, 3.5" HDMI display with SPI touch (ads7846), MFRC522 on SPI1, 2S 18650 + BMS + 5.15 V buck.

RC522 wiring (SPI1, overlay spi1-1cs): SDA pin 12, SCK 40, MOSI 38, MISO 35, RST 29, 3.3V 17, GND 14.

## Setup
    python3 -m venv --system-site-packages venv
    source venv/bin/activate
    pip install -r requirements.txt

## Run
    cd app && python main.py
    export SVIAMS_ADMIN_PASS='choose-a-password'
    cd admin && python server.py    # http://<pi-ip>:5000, user: admin

## Notes
- Set DEV = True in app/config.py for windowed testing.
- Confidence threshold 0.85; exit plate match tolerates 1 character.
- caps/ (captured images) is gitignored.
