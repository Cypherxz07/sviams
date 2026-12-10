"""Run on the Pi from ~/sviams/app:  ../venv/bin/python bench.py perf | label START | score"""
import csv, glob, os, resource, statistics as st, subprocess, sys, time
import recognizer, plate_engine as pe

CAPS = os.path.expanduser("~/sviams/caps")
TRUTH = f"{CAPS}/truth_new.csv"

def sh(c):
    return subprocess.run(c.split(), capture_output=True, text=True).stdout.strip()

def ms(fn):
    t = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - t) * 1000

def perf():
    files = sorted(glob.glob(f"{CAPS}/*.jpg"))[-10:]
    det, read, total = [], [], []
    print("before:", sh("vcgencmd measure_temp"), sh("vcgencmd get_throttled"))
    for f in files:
        im = recognizer._to_pil(f).convert("RGB")
        box, a = ms(lambda: pe._detect(im))
        det.append(a)
        crop = pe._crop_box(im, box) if box is not None else None
        if crop is not None:
            read.append(ms(lambda: pe._reader_logits(crop))[1])
        total.append(ms(lambda: recognizer.read_plate(f))[1])
    for n, v in (("detect", det), ("read", read), ("total incl. file load", total)):
        if v:
            print(f"{n}: median {st.median(v):.0f} ms, max {max(v):.0f} ms, n={len(v)}")
    print(f"peak RAM: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
    print("after:", sh("vcgencmd measure_temp"), sh("vcgencmd get_throttled"))
    print("DETECT_THRESHOLD", pe.DETECT_THRESHOLD, "MARGIN", pe.MARGIN)

def label(start):
    if os.path.exists(TRUTH):
        sys.exit(f"{TRUTH} exists; rename it first")
    with open(TRUTH, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "true"])
        for p in sorted(glob.glob(f"{CAPS}/*.jpg")):
            if int(os.path.basename(p)[:-4]) >= start:
                w.writerow([os.path.basename(p), ""])
    print("fill the 'true' column:", TRUTH)

def edits(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]

def score():
    rows = [(r["file"], r["true"].replace("-", "").replace(" ", "").upper())
            for r in csv.DictReader(open(TRUTH))]
    rows = [(f, t) for f, t in rows if t]
    if not rows:
        sys.exit("no labels")
    exact = near = empty = err = chars = hi = hi_ok = 0
    for f, t in rows:
        r = recognizer.read_plate(f"{CAPS}/{f}")
        d = edits(r["plate"], t)
        exact += d == 0
        near += d <= 1
        empty += not r["raw"]
        err += min(d, len(t))
        chars += len(t)
        if r["confidence"] >= 0.85:
            hi += 1
            hi_ok += d == 0
    n = len(rows)
    print(f"frames {n}, vehicles {len({t for _, t in rows})}")
    print(f"exact {exact}/{n} ({exact/n:.1%}), within 1 char {near}/{n} ({near/n:.1%})")
    print(f"char accuracy {1 - err/chars:.1%}, empty {empty}/{n}")
    print(f"confidence >= 0.85: {hi} reads, {hi_ok} correct")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "perf": perf()
    elif cmd == "label": label(int(sys.argv[2]))
    elif cmd == "score": score()
    else: print(__doc__)
