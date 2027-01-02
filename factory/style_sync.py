#!/usr/bin/env python3
"""THE SYNC LOOK (Yaren, 30 Dec 2026, from six reference reels): the frame stays (wide picture on black, headline in
white boxes above it), and inside the picture every word appears the moment Kevin says it - small bold words, the key
word large in script or a tall serif - while the picture cuts to a shot of the very thing he names. No music.

    python factory/style_sync.py <spec.json> <out.mp4>

spec: {"video","words","t_in","t_out","headline":[..],"broll":dir,"phrases":[..]}.  One phrase is on screen at a time:
"[shot] b:You're b:in b:a / s:boat,"   '/' = new line, style:word =  q small  b bold  s script  S tall serif  H heavy
colour or strike after the style: Hg gold, Hr red, s- struck through.  [shot] = K1 Kevin, words on the left | K2 words on
the right | KC closer | <pexels id>@<second>.  A shot starts on the word that follows it. The words must be exactly what
he says, in order ('<left> ' or '<right> ' first = words on that side, clear of a face in the shot; '<top> ' or '<low> ' = high or low): a mismatch stops the render, so nothing can be put in his mouth.
Footage: Pexels only (free for commercial use, no credit needed, pexels.com/license); each shot is logged beside the clip."""
import json, os, re, subprocess, sys
sys.path = [x for x in sys.path if os.path.abspath(x or ".") != os.path.dirname(os.path.abspath(__file__))]   # factory/queue.py hides Python's own queue
from functools import lru_cache
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, "assets")
FF = os.environ.get("WF_FFMPEG") or os.path.expanduser("~/Kamay/bin/ffmpeg")
FPS, W, H, PW, PH = 30, 1080, 1920, 1080, 608
PY = (H - PH) // 2
TAIL = 2.0                                       # after his voice has really ended: picture and sound fade out together (Yaren, 30 Dec: no hard cut)
LEAD = 0.05                                      # a word is up a blink before its sound, never after
COL = {"": (255, 255, 255), "g": (255, 205, 74), "r": (255, 92, 82)}
FONT = {"q": ("sync_sans.ttf", 34, 40), "b": ("sync_sans.ttf", 47, 56), "H": ("sync_heavy.ttf", 104, 168),
        "S": ("sync_serif.ttf", 122, 200), "s": ("sync_script.ttf", 142, 205)}      # file, size on Kevin, size on b-roll
KEV = {"K1": (0, 0, 1600), "K2": (320, 0, 1600), "KC": (300, 0, 1320)}             # x, y, width of the crop, of 1920
norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())


@lru_cache(None)
def font(k, size):
    f = ImageFont.truetype(os.path.join(A, FONT[k][0]), size)
    if k in "bq":
        f.set_variation_by_axes([28, 800 if k == "b" else 700])
    return f


def parse(spec, words):
    """Phrases with a time on every word, and the list of shots. Refuses words he does not say."""
    n, phrases, shots = 0, [], []
    for p in spec["phrases"]:
        lines, cur, side = [], [], p[:p.index(">") + 1] if p[0] == "<" else ""
        for tok in p[len(side):].split():
            if tok == "/":
                lines.append(cur); cur = []
            elif tok[0] == "[":
                shots.append([words[n][0] - LEAD, tok[1:-1]])
            else:
                st, w = tok.split(":", 1)
                if n >= len(words) or norm(w) != norm(words[n][2]):
                    raise SystemExit(f"NOT HIS WORDS: '{w}' where he says '{words[n][2] if n < len(words) else 'nothing'}'")
                cur.append({"k": st[0], "c": st[1:].strip("-"), "x": "-" in st, "w": w, "t": words[n][0] - LEAD}); n += 1
        lines.append(cur)
        phrases.append({"lines": [l for l in lines if l], "shot": shots[-1][1], "side": side})
    for p in phrases:
        p["t0"] = p["lines"][0][0]["t"]; p["room"] = (list(spec.get("kev", {}).get(p["shot"], [])) + [0] * 4)[3]      # px free under his chin
    for a, b in zip(phrases, phrases[1:] + [None]):
        a["t1"] = b["t0"] if b else 1e9
    if n != len(words):
        raise SystemExit(f"{len(words) - n} of his words are missing, from '{words[n][2]}'")
    shots[0][0] = 0.0
    return phrases, shots


def show(o):
    t = o["w"].strip(",.;:") if o["k"] in "SHs" else o["w"].rstrip(",.;:")
    return t.upper() if o["k"] in "SH" else t


def layout(p):
    """Every word as its own picture with its place on the window, sized to fit beside Kevin or across the shot."""
    kev = p["shot"][0] == "K" and p["shot"][:2] != "KB"; room = p.get("room") or 0
    cx, maxw = {"K1": (322, 415), "K2": (762, 415), "KC": (540, 960 if room else 800)}.get(p["shot"][:2], (540, 860))
    cx, maxw = {"<left>": (300, 400), "<right>": (780, 400)}.get(p["side"], (cx, maxw))
    k = 1.0; line = 0 < room < 150; size = lambda o: FONT[o["k"]][1 if kev else 2]
    if line:                                                # a close-up: one line across his chest, big enough to read on a phone
        size = lambda o: {"b": 48, "s": 74}.get(o["k"], 60); room = 110
    span = lambda ln, z: sum(font(o["k"], int(size(o) * z)).getlength(show(o) + " ") for o in ln)
    lines = [[o for ln in p["lines"] for o in ln]] if line else []
    for ln in ([] if line else p["lines"]):                 # a row of small words too long for its place becomes two, never tiny
        two = len(ln) > 1 and all(o["k"] in "bq" for o in ln) and span(ln, 1) > maxw * 1.12
        c = min(range(1, len(ln)), key=lambda c: max(span(ln[:c], 1), span(ln[c:], 1))) if two else len(ln)
        lines += [x for x in (ln[:c], ln[c:]) if x]
    while True:
        rows, y = [], 0
        for ln in lines:
            items, x, asc, desc = [], 0, 0, 0
            z = k if line else k * min(1, maxw / span(ln, k))    # each row fits by itself: one long word never shrinks the words around it
            for o in ln:
                f = font(o["k"], max(16, int(size(o) * z)))
                t = show(o); l, tp, r, bt = f.getbbox(t, anchor="ls")
                gap = f.getlength(" ") * (0.85 if o["k"] != "s" else 0.6)
                items.append((o, f, t, x)); x += f.getlength(t) + gap
                asc, desc = max(asc, -tp), max(desc, bt)
                last = gap
            rows.append((items, x - last, asc, desc, any(i[0]["k"] == "s" for i in items)))
        wide = max(r[1] for r in rows)
        gapy = [0] + [int((2 if (a[4] or b[4]) else 17) * k) for a, b in zip(rows, rows[1:])]
        tall = sum(r[2] + r[3] * 0.55 for r in rows) + sum(gapy)
        if wide <= maxw and tall <= (room or PH - 110):
            break
        k *= 0.95
    y = {"KC": PH - (26 if room else 60) - tall}.get(p["shot"][:2], PH * {"<top>": 0.25, "<low>": 0.74}.get(p["side"], 0.56 if kev else 0.5) - tall / 2)
    y = max(30, min(y, PH - 30 - tall)) if not line else y     # never over the edge of the picture (1 Jan 2027: the top of "knowing that" was cut off)
    out = []
    for (items, w, asc, desc, _s), g in zip(rows, gapy):
        y += g + asc
        for o, f, t, x in items:
            l, tp, r, bt = f.getbbox(t, anchor="ls"); m = 40
            im = Image.new("L", (int(r - l) + 2 * m, int(bt - tp) + 2 * m), 0)
            d = ImageDraw.Draw(im); d.text((m - l, m - tp), t, font=f, fill=255, anchor="ls", stroke_width={"S": 1, "s": 1}.get(o["k"], 0))
            sh = ImageChops.lighter(im.filter(ImageFilter.GaussianBlur(5)), im.filter(ImageFilter.GaussianBlur(17)).point(lambda v: min(255, int(v * 1.5))))
            out.append({"t": o["t"], "mask": im, "shadow": sh.point(lambda v: int(v * (0.72 if kev else 0.6))), "col": COL[o["c"]],
                        "script": o["k"] == "s", "strike": o["x"], "m": m, "big": o["k"] in "SHs",
                        "xy": (int(cx - w / 2 + x + l) - m, int(y + tp) - m)})
        y += desc * 0.55
    return out


ease = lambda x: 1 - (1 - max(0.0, min(1.0, x))) ** 3


def draw_words(im, items, t, t1):
    out_ = 1.0 if t1 > 1e8 else max(0.0, min(1.0, (t1 - t) / 0.07))
    for o in items:
        age = t - o["t"]
        if age < 0:
            continue
        a = ease((age + 1 / FPS) / (0.16 if not o["big"] else 0.22)) * out_
        mask, shadow = o["mask"], o["shadow"]
        if o["strike"] and age > 0.45:
            w, h = mask.size; mask = mask.copy()
            ImageDraw.Draw(mask).line((o["m"] - 14, h * 0.53, o["m"] - 14 + (w - 2 * o["m"] + 28) * ease((age - 0.45) / 0.25), h * 0.53), fill=255, width=7)
        dy = int(round((1 - ease(age / 0.2)) * (12 if not o["script"] else 0)))
        if o["script"] and age < 0.36:                       # written on, left to right
            w, h = mask.size; e = int(w * ease((age + 1 / FPS) / 0.36)) + 1
            g = Image.new("L", (w, h), 0); g.paste(255, (0, 0, e, h)); g = g.filter(ImageFilter.GaussianBlur(9))
            mask, shadow = ImageChops.multiply(mask, g), ImageChops.multiply(shadow, g)
        if a < 0.99:
            mask, shadow = mask.point(lambda v: int(v * a)), shadow.point(lambda v: int(v * a))
        xy = (o["xy"][0], o["xy"][1] + dy)
        im.paste((0, 0, 0), xy, shadow); im.paste(o["col"], xy, mask)


def headline(lines):
    im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im); size = 62
    fo = lambda s: ImageFont.truetype(os.path.join(A, "proven_serif_bold.ttf"), s)
    while size > 40 and max(fo(size).getlength(t) for t in lines) > 850:
        size -= 2
    f = fo(size); asc, desc = f.getmetrics(); bh = asc + desc + 24; step = bh - 8
    y0 = PY - 34 - (step * (len(lines) - 1) + bh)
    for i, t in enumerate(lines):
        w = f.getlength(t); d.rounded_rectangle(((W - w) / 2 - 24, y0 + i * step, (W + w) / 2 + 24, y0 + i * step + bh), radius=18, fill="white")
    for i, t in enumerate(lines):
        d.text(((W - f.getlength(t)) / 2, y0 + i * step + 12), t, font=f, fill=(12, 12, 12))
    return im


def frames(path, ss, vf, w, h):
    p = subprocess.Popen([FF, "-nostdin", "-loglevel", "error", "-ss", f"{ss:.3f}", "-i", path, "-an", "-vf", vf, "-r", str(FPS), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    last = None
    while True:
        b = p.stdout.read(w * h * 3)
        if len(b) == w * h * 3:
            last = Image.frombuffer("RGB", (w, h), b, "raw", "RGB", 0, 1)
        elif last is None:
            raise SystemExit(f"no picture: {path}")
        try:
            yield last
        except GeneratorExit:                    # the shot is over: close its reader, or the open ones pile up
            p.kill(); p.stdout.close(); p.wait(); raise


def sound(path, ss, secs):
    b = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-ss", f"{ss:.3f}", "-t", f"{secs:.3f}", "-i", path, "-vn", "-ac", "2", "-ar", "48000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(b, "<f4").reshape(-1, 2)


def ending(spec):
    """Where his last word has really died away, and where the quiet after it ends (seconds of the source). A word's
    listed end comes early: cutting there chopped the word itself."""
    import sys as _s; _s.path.append(os.path.join(HERE, "pipeline")); import kt_ending
    ws = json.load(open(spec["words"]))["words"]; k = max(i for i, w in enumerate(ws) if w[0] < spec["t_out"]); w = ws[k]
    t0 = max(0, w[0] - 12); why = kt_ending.judge(ws, k, kt_ending.levels(sound(spec["video"], t0, 20).mean(1), 48000), off=t0, closed=bool(spec.get("closed")))
    if why:
        raise SystemExit(f"NOT FINISHED at '{w[2]}': {why}")
    x = sound(spec["video"], w[1], 2.5).mean(1); s = 960                      # 20 ms steps
    lv = [20 * np.log10(np.sqrt((x[i:i + s] ** 2).mean()) + 1e-6) for i in range(0, len(x) - s, s)]
    q = next((i for i in range(len(lv) - 5) if max(lv[i:i + 5]) < -45), None)
    if q is None:
        raise SystemExit("ENDING: he never pauses after the last word - end on another sentence")
    e = next((i for i in range(q, len(lv)) if lv[i] >= -45), len(lv))
    return w[1] + q * .02, w[1] + e * .02 - .03


def soundtrack(spec, out):
    """His voice untouched to its end, then the room: a soft echo of his last word dying away, never a hard stop."""
    import wave
    v, g = ending(spec); a = spec["t_in"]; n = int((v - a) * 48000); total = n + int(TAIL * 48000)
    x = sound(spec["video"], a, g - a); y = np.zeros((total, 2), "f4"); m = min(len(x), total); y[:m] = x[:m]
    y[n:m] *= np.linspace(1, 0, m - n)[:, None] ** 2
    k = int(1.3 * 48000); rng = np.random.default_rng(7); d = np.exp(-np.arange(k) / 48000 / .26)
    lo = max(0, n - int(.9 * 48000)); dry = y[lo:n] * np.linspace(0, 1, n - lo)[:, None]
    for c in (0, 1):
        ir = np.convolve(rng.standard_normal(k), np.hanning(25) / 12, "same") * d; ir /= np.sqrt((ir ** 2).sum())
        L = len(dry) + k; wet = np.fft.irfft(np.fft.rfft(dry[:, c], 2 * L) * np.fft.rfft(ir, 2 * L), 2 * L)[:min(L, total - lo)]
        y[lo:lo + len(wet), c] += .16 * wet
    f = int(.5 * 48000); y[-f:] *= np.linspace(1, 0, f)[:, None]
    with wave.open(out, "wb") as h:
        h.setnchannels(2); h.setsampwidth(2); h.setframerate(48000); h.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


def shade():
    y, x = np.mgrid[0:PH, 0:PW]; r = np.hypot((x - PW / 2) / (PW * .62), (y - PH / 2) / (PH * .62))
    return Image.fromarray(np.uint8(np.clip(46 + 70 * np.clip(r - .55, 0, 1), 0, 150)))


def part(job):
    spec, phrases, shots, f0, f1, out = job
    base, veil = headline(spec["headline"]), shade()
    for i, (t0, s) in enumerate(shots):                     # a short or broken download would freeze or go black
        if s[0] != "K" and f0 == 0:
            e = shots[i + 1][0] if i + 1 < len(shots) else spec["said"] + TAIL
            f = os.path.join(spec["broll"], f"{s.replace('@', '_')}_{e - t0:.1f}.w.mp4")
            m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", subprocess.run([FF, "-i", f], capture_output=True, text=True).stderr)
            if not m or int(m[2]) * 60 + float(m[3]) < e - t0 - .1:
                raise SystemExit(f"shot {s} runs out before {e - t0:.1f}s")
    enc = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-threads", "2", "-c:v", "libx264",
                            "-preset", "medium", "-crf", "16", "-maxrate", "12000k", "-bufsize", "24000k", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    kev = src = None; cards = {}; cur = -1; lay = {}; said = spec["said"]; dur = said + TAIL; kf = None; rest = None
    for n in range(f0, f1):
        t = n / FPS
        i = max(j for j, s in enumerate(shots) if s[0] <= t + 1e-6); name = shots[i][1]
        end = shots[i + 1][0] if i + 1 < len(shots) else dur
        if kev is None:
            kev = frames(spec["video"], spec["t_in"] + min(t, said - .1), "null", 1920, 1080)
        if t < said or kf is None:
            kf = next(kev)
        else:                                               # the quiet after his last word, slowing to a stop: no freeze
            if rest is None:
                rest = [kf] + [next(kev) for _ in range(max(0, int(spec["quiet"] * FPS) - 1))]
            G = (len(rest) - 1) / FPS; u = G * (1 - np.exp(-(t - said) / G)) * FPS if G else 0; j = int(u)
            kf = Image.blend(rest[j], rest[min(j + 1, len(rest) - 1)], u - j)
        q = min(1.0, max(0.0, (t - shots[i][0]) / max(.1, end - shots[i][0])))      # never before the shot begins: the crop ran off the picture (2 Jan 2027)
        if name[:2] == "KB":                                    # a text card: the room behind him, far out of focus, drifting
            if name not in cards:
                g = frames(spec["video"], spec["t_in"] + spec["kev"][name][0], "null", 1920, 1080); c = next(g); g.close()
                c = c.resize((320, 180)).filter(ImageFilter.GaussianBlur(16)).resize((1620, 912), Image.BICUBIC).filter(ImageFilter.GaussianBlur(12))
                g = np.random.default_rng(7).normal(0, 2.2, (912, 1620, 1))       # fine grain: a smooth dark blur breaks into blocks
                cards[name] = Image.fromarray(np.uint8(np.clip(np.asarray(c, "f4") * .5 + g, 0, 255)))
            z = 1 - .16 * q; w, h = 1620 * z, 912 * z; dx = (1620 - w) * q
            im = cards[name].resize((PW, PH), Image.LANCZOS, box=(dx, (912 - h) / 2, dx + w, (912 + h) / 2))
        elif name[0] == "K":
            x, y, w = (spec.get("kev", {}).get(name) or KEV[name])[:3]; h = w * PH / PW; z = 1 - 0.035 * q; cx, cy = x + w / 2, y + h * .42
            im = kf.resize((PW, PH), Image.LANCZOS, box=(cx - w * z / 2, max(0, cy - h * z * .42), cx + w * z / 2, min(1080, max(0, cy - h * z * .42) + h * z)))
        else:
            if cur != i:
                if src is not None:
                    src.close()
                vid, ss = name.split("@")
                src = frames(os.path.join(spec["broll"], f"{vid}_{ss}_{end - shots[i][0]:.1f}.w.mp4"), t - shots[i][0],
                             "null", 1620, 912)
            bf = next(src); z = 1 - 0.07 * q - 0.05 * (ease((t - shots[i][0]) / .3)); w, h = 1620 * z, 1620 * z * PH / PW
            im = bf.resize((PW, PH), Image.LANCZOS, box=((1620 - w) / 2, (912 - h) / 2, (1620 + w) / 2, (912 + h) / 2))
            im.paste((0, 0, 0), (0, 0), veil)
        cur = i
        for j, p in enumerate(phrases):
            if p["t0"] <= t < p["t1"]:
                if j not in lay:
                    lay = {j: layout(p)}
                draw_words(im, lay[j], t, p["t1"])
        fr = base.copy(); fr.paste(im, (0, PY))
        if t > said + .1:
            z = min(1, (t - said - .1) / (TAIL - .3)); fr = Image.eval(fr, lambda v, k=1 - z * z * (3 - 2 * z): int(v * k))
        enc.stdin.write(fr.tobytes())
    enc.stdin.close(); enc.wait()
    for g in (kev, src):
        if g is not None:
            g.close()
    return out


def shrink(job):
    """Each shot once, only the seconds used, at the size the window needs."""
    src, ss, secs, dst = job
    if not os.path.exists(dst):
        subprocess.run([FF, "-nostdin", "-y", "-loglevel", "error", "-ss", str(ss), "-t", str(secs), "-i", src, "-an", "-vf",
                        "scale=1620:912:force_original_aspect_ratio=increase:flags=lanczos,crop=1620:912,eq=contrast=1.05:saturation=0.86",
                        "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", dst + ".part.mp4"], check=True)
        os.replace(dst + ".part.mp4", dst)


def main(spec_p, out, workers=3):
    spec = json.load(open(spec_p)); a, b = spec["t_in"], spec["t_out"]
    words = [(w[0] - a, w[1] - a, w[2]) for w in json.load(open(spec["words"]))["words"] if a - .02 <= w[0] < b]
    phrases, shots = parse(spec, words); v, g = ending(spec); spec["said"], spec["quiet"] = v - a, g - v; dur = v - a + TAIL; N = int(dur * FPS)
    cuts = [round(N * i / workers) for i in range(workers + 1)]
    ends = [s[0] for s in shots[1:]] + [dur]; B = spec["broll"]
    with Pool(2) as p:
        p.map(shrink, [(os.path.join(B, s.split("@")[0] + ".mp4"), s.split("@")[1], e - t + .3, os.path.join(B, f"{s.replace('@', '_')}_{e - t:.1f}.w.mp4"))
                       for (t, s), e in zip(shots, ends) if s[0] != "K"])
    with Pool(workers) as p:
        parts = p.map(part, [(spec, phrases, shots, cuts[i], cuts[i + 1], f"{out}.{i}.mp4") for i in range(workers)])
    soundtrack(spec, out + ".wav")
    open(out + ".txt", "w").write("".join(f"file '{os.path.abspath(x)}'\n" for x in parts))
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", out + ".txt", "-i", out + ".wav", "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    for x in parts + [out + ".txt", out + ".wav"]:
        os.remove(x)
    page = lambda i: spec.get("sources", {}).get(i) or f"https://www.pexels.com/video/{i}/"
    json.dump({"licence": spec.get("licence") or "Pexels License: free for commercial use, no credit needed (pexels.com/license)",
               "shots": [{"t": round(t, 2), "page": page(s.split("@")[0])} for t, s in shots if s[0] != "K"]}, open(os.path.splitext(out)[0] + "__broll.json", "w"), indent=1)
    print("ok", out, f"{dur:.1f}s", len(shots), "shots")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
