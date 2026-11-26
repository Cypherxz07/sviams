from mfrc522 import MFRC522
import time

_reader = None
_born = 0
_seen = False

def _get():
    global _reader, _born
    age = 30 if _seen else 3
    if _reader is None or time.time() - _born > age:
        _reader = MFRC522(bus=1, device=0, pin_mode=10, pin_rst=29)
        _born = time.time()
    return _reader

def read_uid():
    global _seen
    r = _get()
    for _attempt in range(3):
        status, _ = r.MFRC522_Request(r.PICC_REQIDL)
        if status == r.MI_OK:
            status, uid = r.MFRC522_Anticoll()
            if status == r.MI_OK:
                _seen = True
                return "".join(f"{b:02X}" for b in uid[:4])
    return None

if __name__ == "__main__":
    import time
    print("Tap a tag (Ctrl+C to stop)")
    last = None
    while True:
        uid = read_uid()
        if uid and uid != last:
            print("UID:", uid)
        last = uid
        time.sleep(0.2)