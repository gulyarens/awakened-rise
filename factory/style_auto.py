#!/usr/bin/env python3
"""THE SYNC LOOK, BY ITSELF (Yaren, 30 Dec 2026: "Yes, use it"). A clip that passed every gate in the old look is made
again in the sync look (style_sync.py), checked again, and only then takes the old one's place. Anything that goes wrong
keeps the old, already checked clip: a style never costs a post.

Who does what: the AI (the planner's free Gemini key) only gives WORD NUMBERS, which words are large and what each shot
should show. The words on screen are written by code from what he really says. Shots come from Pixabay (free for
commercial use, no credit: pixabay.com/service/license-summary). The AI looks at every shot twice, first the search
results, then the exact seconds used; brands, logos, writing, cartoons and anything not literally what he says are
refused and Kevin stays on screen instead.

On/off: my_brand/sync_look.json {"live": true}. A plan with "test": true always gets it.

    python factory/style_auto.py <episode.mp4> <in> <out> <out.mp4> "HOOK LINE 1|LINE 2"      # by hand
"""
import base64, glob, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); K = os.path.expanduser("~/Kamay")
sys.path = [x for x in sys.path if os.path.abspath(x or ".") != HERE]      # factory/queue.py hides Python's own queue
_q = sys.modules.get("queue")
if _q is not None and os.path.dirname(os.path.abspath(getattr(_q, "__file__", "") or "")) == HERE:
    del sys.modules["queue"]
import queue  # noqa: E402,F401  the real one, kept
sys.path.insert(0, K)
FF = os.path.join(K, "bin", "ffmpeg")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) kt-editor/1.0"
MAX_WORDS, MIN_SHOT, MAX_SHOT, MIN_SHOTS = 9, 1.0, 6.5, 3
STYLE = {"script": "s", "serif": "S", "heavy": "H"}


class Keep(Exception):
    """The old look stays, and why."""


class Ready(Keep):
    """A free look only (SYNC_SCAN): no guest in the way, he finishes his sentence."""


WHY = [None]       # why the last clip kept its old look


def live():
    try:
        return bool(json.load(open(os.path.join(HERE, "..", "my_brand", "sync_look.json"))).get("live"))
    except (OSError, ValueError):
        return False


# ---- the AI: the picker's free key. A busy model is left at once for the next one; nobody waits minutes for it ----
LIGHT = re.compile(r"lite|gemma")                          # small models with a daily allowance of their own
_AI = {"models": None, "out": set(), "calls": 0}
CLOCK = [time.time()]; LIMIT = 15 * 60                     # seconds one clip may spend on words and footage


def models():
    """Full flash models, newest first, then the light ones."""
    if _AI["models"] is None:
        try:
            q = urllib.request.Request(os.environ["GHP_URL"].rsplit("/chat/", 1)[0] + "/models", headers={"Authorization": "Bearer " + os.environ["GHP_KEY"], "User-Agent": UA})
            ids = [m["id"].split("/")[-1] for m in json.load(urllib.request.urlopen(q, timeout=60)).get("data", [])]
        except Exception as e:
            print(f"    AI model list failed ({type(e).__name__})"); ids = []
        ids = [i for i in ids if re.search(r"flash|gemma-[4-9]", i) and not re.search(r"image|tts|audio|live|native|exp|thinking|latest|omni|robot|gemini-[12]\.", i)]
        ver = lambda i: float((re.findall(r"\d+(?:\.\d+)?", i) or ["0"])[0])
        _AI["models"] = sorted(ids, key=lambda i: (not LIGHT.search(i), "lite" in i, ver(i), "31b" in i), reverse=True) or ["gemini-flash-latest"]
        print("    AI models:", ", ".join(_AI["models"]), flush=True)
    return _AI["models"]


def ask(text, images=(), light=False, big=False):
    """light = work a small model does well: the few daily calls of the big ones stay for the words and the last check. big = a small one may not do it."""
    use = [m for m in models() if not (big and LIGHT.search(m))] if os.environ.get("GHP_KEY") and os.environ.get("GHP_URL") else []
    if not (os.environ.get("GHP_URL") and os.environ.get("GHP_KEY")):
        raise Keep("no AI key on this server")
    body = [{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
    for turn in range(5):
        for m in sorted(use, key=lambda m: bool(LIGHT.search(m)) != light):
            if m in _AI["out"]:
                continue
            if time.time() - CLOCK[0] > LIMIT + 240:
                _AI["short"] = True; raise Keep("the AI took too long")
            pay = {"model": m, "messages": [{"role": "user", "content": body if images else text}], "temperature": 0.4, "max_tokens": 16384,
                   "response_format": {"type": "json_object"}, "reasoning_effort": "low"}
            _AI["calls"] += 1; t0 = time.time()
            try:
                q = urllib.request.Request(os.environ["GHP_URL"], json.dumps(pay).encode(), {"Authorization": "Bearer " + os.environ["GHP_KEY"], "Content-Type": "application/json", "User-Agent": UA})
                x = json.load(urllib.request.urlopen(q, timeout=80))["choices"][0]["message"].get("content") or ""
                x = re.sub(r"(?s)<thought>.*?</thought>", "", x); j = json.loads(x[x.index("{"):x.rindex("}") + 1])
                if isinstance(j, dict) and j:
                    print(f"    AI {m} answered in {time.time() - t0:.0f}s", flush=True); return j
                why = "empty answer"
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")[:3000]; why = f"HTTP {e.code}"
                if e.code == 400:
                    print("    " + re.sub(r"\s+", " ", msg)[:200])
                if e.code in (400, 401, 403, 404) or (e.code == 429 and re.search(r"PerDay|per day|limit: 0", msg)):
                    _AI["out"].add(m); why += " - not used again today"
            except (OSError, ValueError, KeyError, IndexError) as e:
                why = type(e).__name__
            print(f"    AI {m}: {why} after {time.time() - t0:.0f}s", flush=True)
        if all(m in _AI["out"] for m in use):
            break
        time.sleep(20)
    _AI["short"] = True                                             # not the clip's fault: it may be tried again
    raise Keep("the AI gave no usable answer (busy or out for today)")


# ---- his words and his face ----
def heard(src, a, b, key, fix):
    import kt_words, vsc_v2_time, kt_align
    ws = kt_words.words_for(src, a, b, "SYNC/" + key)
    ws = kt_align.align(src, a, b, vsc_v2_time.anchor_words(src, a, b, ws))
    low = {k.lower(): v for k, v in (fix or {}).items()}
    ws = [(float(x), float(y), low.get(w.lower().strip(), w).strip()) for x, y, w in ws]
    return [w for w in ws if re.search(r"[A-Za-z0-9]", w[2])]


def samples(mp4, secs, n=24, at=0.0):
    import cv2
    v = cv2.VideoCapture(mp4); out = []
    for k in range(n):
        v.set(cv2.CAP_PROP_POS_MSEC, (at + secs * (k + .5) / n) * 1000); ok, im = v.read()
        if ok:
            out.append(cv2.cvtColor(cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    return out


def page_text(gs):
    """Lines of text that stay at one spot behind him, as (x0, x1) in 0..1: a web page or an advert on the screen share (1 Jan 2027, "stop
    accepting": our words lay on a book advert and could not be read). Measured on 4 clips: 4 lines there, 0 on the others."""
    import cv2, numpy as np
    seen = []
    for g in gs:
        b = (cv2.morphologyEx(g, cv2.MORPH_TOPHAT, np.ones((9, 9), np.uint8)) > 60).astype("uint8")          # thin bright strokes
        st = cv2.connectedComponentsWithStats(cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((3, 15), np.uint8)))[2]; m = np.zeros_like(b)
        for x, y, w, h, a in st[1:]:
            if w >= 60 and 5 <= h <= 34 and w / h > 4 and a / (w * h) > .45:
                m[y:y + h, x:x + w] = 1
        seen.append(m)
    if not seen:
        return []
    st = cv2.connectedComponentsWithStats((np.mean(seen, 0) > .35).astype("uint8"))[2]
    return [(x[0] / 960, (x[0] + x[2]) / 960) for x in st[1:] if x[2] >= 50]


def panel_edge(gs, lo, hi, last):
    """Where his own picture begins: an upright line that stands between lo and hi in every frame (0..1), the one nearest to him. None = no such line."""
    import numpy as np
    m = np.median([np.abs(g[:, 2:].astype("f4") - g[:, :-2]) for g in gs], 0) > 9; col = m.mean(0)
    col = np.maximum(col, np.maximum(np.roll(col, 1), np.roll(col, -1)))
    xs = [x for x in range(max(int(lo * 960), 2), min(int(hi * 960), 955)) if col[x] >= .55]
    return ((xs[-1] if last else xs[0]) + 1) / 960 if xs else None


def shots_of(cut, secs):
    """[(t0, t1)] the camera shots of the clip, to the frame."""
    import numpy as np
    r = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-t", f"{secs:.2f}", "-i", cut, "-an", "-vf", "fps=30,scale=96:54,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    g = np.frombuffer(r[:len(r) // 5184 * 5184], np.uint8).reshape(-1, 54, 96).astype("f4"); d = np.abs(g[1:] - g[:-1]).mean((1, 2)); at = [0]
    for k in range(len(d)):                                          # a jump much bigger than the movement around it
        near = np.r_[d[max(0, k - 6):k], d[k + 1:k + 7]]
        if d[k] > 6 and d[k] > 3.5 * (np.median(near) + .3) and k + 1 - at[-1] >= 6:
            at.append(k + 1)
    return [(a / 30, b / 30) for a, b in zip(at, at[1:] + [len(g)])]


def beside_him(seen, cut, secs):
    """[(x0, x1, t0, t1)] of the picture to put out of focus: a guest or a web page that shares the screen with him, so our words never lie on a face or
    on other text (1 Jan 2027, "$100 million": the words stood on the host's face). Shot by shot, as the guest may come and go (2 Jan, "wealthy family")."""
    med = lambda v: sorted(v)[len(v) // 2]; out = []; rows = []
    for t, fs in seen:
        k = max(fs, key=lambda f: f[3]) if fs else None
        rows.append((t, k if k and k[3] >= .22 else None, [f for f in fs if f is not k and f[3] < .35 and f[2] >= .05]))
    for a, b in shots_of(cut, secs):
        rs = [r for r in rows if a + .03 <= r[0] - .25 <= b - .03 and r[1]]                # a face is looked at 0.25 s before the time it is filed under
        guests = [f for r in rs for f in r[2]]
        if not rs or len(guests) < .3 * len(rs):
            continue
        cx, fw = med([r[1][0] for r in rs]), med([r[1][2] for r in rs]); left = med([f[0] for f in guests]) < cx
        fs = [f for f in guests if (f[0] < cx) == left]; g = med([f[0] + f[2] / 2 if left else f[0] - f[2] / 2 for f in fs]); L, R = cx - fw * .55, cx + fw * .55
        gs = samples(cut, b - a, max(4, min(16, int((b - a) * 3))), a); e = panel_edge(gs, g if left else R, L if left else g, left)
        if e is None:
            raise Keep("a guest sits beside Kevin: no clean room for our words")
        out.append(((0.0, e + .004) if left else (e - .004, 1.0)) + (a, b))
    his = [r[1] for r in rows if r[1]]
    if len(his) >= 4 and not out:                                    # a web page behind him, all through the clip
        cx, fw = med([f[0] for f in his]), med([f[2] for f in his]); L, R = cx - fw * .62, cx + fw * .62; gs = samples(cut, secs); text = page_text(gs)
        for left in (True, False):
            if sum(1 for x, y in text if (y < L + .03 if left else x > R - .03)) >= 2:
                e = panel_edge(gs, .02 if left else R, L if left else .98, left)
                if e is not None:
                    out.append(((0.0, e + .004) if left else (e - .004, 1.0)) + (0.0, secs + 9))
    return out


def quiet(cut, areas):
    """Those parts of the picture far out of focus and dark, in those seconds."""
    new, chain, last = cut[:-4] + "_q.mp4", "", "0:v"; places = {}
    for a, b, t0, t1 in areas:
        places.setdefault((round(a * 1920 / 8) * 8, round(b * 1920 / 8) * 8), []).append((t0, t1))
    for k, ((x, y), ts) in enumerate(places.items()):
        w = min(1920, y) - x; on = "+".join(f"between(t\\,{a - .016:.3f}\\,{b - .018:.3f})" for a, b in ts)
        chain += f"[{last}]split[a{k}][b{k}];[b{k}]crop={w}:1080:{x}:0,gblur=sigma=70:steps=3,lutyuv=y=16+(val-16)*0.36:u=128+(val-128)*0.6:v=128+(val-128)*0.6[c{k}];[a{k}][c{k}]overlay={x}:0:enable={on}[o{k}];"
        last = f"o{k}"
    subprocess.run([FF, "-nostdin", "-y", "-loglevel", "error", "-i", cut, "-filter_complex", chain.rstrip(";"), "-map", f"[{last}]", "-map", "0:a?", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "copy", new], check=True)
    os.replace(new, cut)


def sentence_case(ws):
    """A full stop starts a sentence, as in kt_render: "fertilize it. and as" held back every new-look clip (kt_qc "stray full stop", 1 Jan 2027)."""
    return [(x, y, w[:1].upper() + w[1:]) if k and w[:1].islower() and ws[k - 1][2].rstrip("\"'\u2019\u201d)").endswith((".", "!", "?"))
            and not ws[k - 1][2].endswith("...") else (x, y, w) for k, (x, y, w) in enumerate(ws)]


def faces(cut, secs):
    """[(t, [(cx, cy, width, is Kevin)])] twice a second; all as fractions of the picture."""
    import cv2, numpy as np
    det = cv2.FaceDetectorYN_create(os.path.join(K, "bin", "yunet.onnx"), "", (960, 540), 0.6, 0.3, 5000)
    rec = cv2.FaceRecognizerSF_create(os.path.join(K, "bin", "sface.onnx"), "")
    r = np.load(os.path.join(K, "bin", "kevin_face_refs.npy")); r = r / np.linalg.norm(r, axis=1, keepdims=True); c = r.mean(0); c /= np.linalg.norm(c)
    p = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-t", f"{secs:.2f}", "-i", cut, "-an", "-vf", "fps=2,scale=960:540", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    out, n, small = [], 960 * 540 * 3, []
    for i in range(len(p) // n):
        im = np.frombuffer(p[i * n:(i + 1) * n], np.uint8).reshape(540, 960, 3)
        _, found = det.detect(im); fs = []
        for f in (found if found is not None else []):
            if f[2] / 960 < 0.035:
                continue
            e = rec.feature(rec.alignCrop(im, f)).flatten(); e = e / (np.linalg.norm(e) + 1e-9)
            fs.append(((f[0] + f[2] / 2) / 960, (f[1] + f[3] / 2) / 540, f[2] / 960, float(e @ c)))
        out.append((i / 2 + .25, fs)); small.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA).astype("f4"))
    # HE TURNED HIS HEAD, HE IS NOT GONE (31 Dec 2026): no face found, but it is the same camera picture as a moment ago
    his = [i for i, (_t, fs) in enumerate(out) if any(f[3] >= .3 for f in fs)]
    for i, (t, fs) in enumerate(out):
        if any(f[3] >= .22 for f in fs):
            continue
        near = [(float(np.abs(small[i] - small[j]).mean()), j) for j in his if abs(i - j) <= 10]
        if near and min(near)[0] < 10:
            out[i] = (t, [max(out[min(near)[1]][1], key=lambda f: f[3])])
    return out


def him(seen, t0, t1):
    """Kevin's place in these seconds (cx, cy, width) if he is there all the time and stays put, else None."""
    ss = [fs for t, fs in seen if t0 - .3 <= t <= t1 + .3]
    ks = [max(fs, key=lambda f: f[3] + f[2]) for fs in ss if fs]
    if not ks or len(ks) < .75 * len(ss):
        return None
    if sum(k[3] for k in ks) / len(ks) < .22:                       # a face, but not his
        return None
    xs = sorted(k[0] for k in ks)
    if xs[-1] - xs[0] > .13 or max(k[2] for k in ks) > 1.6 * min(k[2] for k in ks):      # the episode cuts inside
        return None
    m = len(ks) // 2
    return xs[m], sorted(k[1] for k in ks)[m], sorted(k[2] for k in ks)[m]


def wide(seen, t0, t1):
    """The whole picture, words low, for seconds where he is there all the time but he or the camera moves."""
    ss = [fs for t, fs in seen if t0 - .3 <= t <= t1 + .3]
    ks = [max(fs, key=lambda f: f[3] + f[2]) for fs in ss if fs]
    if not ks or len(ks) < len(ss) or min(k[3] for k in ks) < .15 or sum(k[3] for k in ks) / len(ks) < .25:
        return None
    if max(k[1] + k[2] * 1.33 for k in ks) < .72:
        return [10, 0, 1900]
    cs = [crop(k[:3], "KU") for k in ks]
    return min(cs, key=lambda c: c[3]) if all(cs) else None


def crop(face, side):
    """The window on the 1920x1080 picture with room for words on that side of his face, or None. Never its outer 10 pixels: some episodes have a
    coloured line there (2 Jan 2027, "$100 million")."""
    cx, cy, fw = face[0] * 1920, face[1] * 1080, face[2] * 1920
    if side == "KU":                                            # a close-up: the whole picture, the words in the band under his chin
        room = round((1 - (cy + fw * .70) / 1080) * 608) - 28
        return [10, 0, 1900, room] if room >= 48 else None
    if side == "KC":
        w = 1500 if fw < 330 else 1900; h = w * 608 / 1080
        x = min(max(10, cx - w / 2), 1910 - w); y = min(max(0, cy - h * .32), 1080 - h)
        return [round(x), round(y), w] if (cy + fw * .75 - y) / h < .70 else None
    for w in (1600, 1450, 1300, 1160, 1080):
        x = min(max(10, cx - w * (.72 if side == "K1" else .28)), 1910 - w); f, r = (cx - x) / w, .62 * fw / w
        if (f - r > .50) if side == "K1" else (f + r < .50):
            h = w * 608 / 1080
            return [round(x), round(min(max(0, cy - h * .42), 1080 - h)), w]
    return None


# ---- what is on screen when ----
RULES = """You are the editor of a short vertical video. Kevin Trudeau speaks; there is no music. Every word appears on
screen the moment he says it, and the picture cuts to the very thing he names.

His words, numbered:
%s

The headline above the picture is already: %s

Return JSON: {"phrases":[{"a":first word number,"b":last word number,"big":[word numbers],"style":"script|serif|heavy",
"color":"none|gold|red","strike":false,"shot":"kevin" or a shot name}],
"shots":{"s1":{"show":"the thing or action alone, 1 to 5 plain words","else":"another thing he names in the same words, or empty","q":["search words","other search words"]}},
"misheard":[{"i":word number,"word":"what he must have said"}]}
"misheard": his words come from speech to text. List a word only when it makes no sense there and one that sounds nearly the same does.

PHRASES cover every word once, in order. 2 to 7 words each, one breath, never across the end of a sentence.
"big": 1 or 2 neighbouring words that carry the phrase (a noun, a strong verb, a number), never "the", "and", "of", "is", "go", "goes", "will", "get", "buy": in "goes down in value" it is "down", in "will buy a sofa" it is "sofa". Some
phrases may have none. script = feeling or a person, serif = things and places, heavy = numbers, brands, hard facts. Mix them.
gold = money, wealth, winning. red = loss, fear, a mistake. Most are "none". strike = only for something he rejects.
SHOTS: LITERAL. If he says he was playing golf, a man hits a golf ball. If he says a restaurant, a restaurant. Show the
thing, person, place or action he is naming in those very words, something a camera can film. Never a symbol (no escalator, stairs or arrow for "goes up"; a price that rises or falls is a price chart or "kevin"), a mood or a
guess, never just "a person" or "a man": when he explains an idea nobody could film, use "kevin". A shot starts exactly at the phrase that names the thing
and may stay for the next phrase if it still fits. The first phrase and the last phrase are "kevin". EVERY thing, place or action he
names that can be filmed gets its own shot, also in a quick list ("a car", "a boat", "a piece of art"): miss none. At most 14 shots,
spread over the clip; usually 40 to 55 percent of the phrases. The same thing named twice uses the same "show" and "q". "show" names only what he names ("a man hits a golf ball", "a television", "a sofa",
"a watch"), with no place, colour, material, light or mood: every extra detail makes it impossible to find. "else": the simpler thing in the same words,
easy to find ("knocks on the front door": show "a hand knocks on a door", else "a front door"; "a bag full of rats": else "a rat"). "q": three different
searches of 1 to 3 plain words for a stock video site ("golf swing", "golfer", "golf course"). When he lists makers (Rolls Royce, Ferrari, Rolex) never show a whole car or watch, it would be the wrong make: show "hands on a leather steering wheel" or the like, once for the whole list. No brand names, no famous people, no writing on screen, nothing medical or violent.
A god, prophet, saint or person known by name is never shown, nor a statue of one: "kevin". A figure of speech is not a thing ("pour my knowledge into your cup", "it will go on the floor", "went down"): "kevin",
unless the thing itself is what he talks about. An idea (lifestyle, health, success, peace, compassion, a dream, a tongue as "your words") has no picture: "kevin". A shot ends where he names the next thing. Keep the kind he means: with a hundred million dollars a plane is "a private jet", never a small old one.%s"""


def bare(show):
    """"a television in a living room" -> "a television": the place was never said, and good footage was refused for it. Actions keep theirs."""
    act = re.search(r"\b(?!painting|living|building|ring|king|earring|string|wedding|ceiling|clothing|dining|drawing|morning|evening|thing)\w+ing\b", show)
    if act or re.search(r"\b(inside|interior)\b", show) or re.match(r"(an? |the )?(\w+ )?(hand|man|woman|person|people|crowd|couple|celebrit)\w* ", show):
        return show.strip()
    return re.sub(r"\s+(in|on|at|inside|with|against)\s+(a|an|the|his|her|someone's)\b.*$", "", show.strip()) or show.strip()


def bigs(p, words, t):
    a, b = p["a"], p["b"]; g = sorted({int(x) for x in p.get("big") or [] if str(x).isdigit() and a <= int(x) <= b})
    g = [i for i in g if len(re.sub(r"\W", "", t[i])) > 2 or re.search(r"\d", t[i])]
    if len(g) > 1 and g[1] != g[0] + 1:
        g = g[:1]
    g = g[:2]
    if len(g) == 2 and len(t[g[0]] + t[g[1]]) > 15:
        g = [max(g, key=lambda i: len(t[i]))]
    return g


def tidy(r, words):
    """The AI's phrases made whole: every word once, no phrase over a sentence end, none too long."""
    n = len(words); t = [w[2] for w in words]; ends = lambda i: bool(re.search(r"[.!?][\"')]*$", t[i]))
    raw = []
    for p in r.get("phrases") or []:
        try:
            raw.append(dict(p, a=int(p["a"]), b=int(p["b"])))
        except (KeyError, TypeError, ValueError):
            pass
    raw.sort(key=lambda p: p["a"]); at = 0; ps = []
    for i, p in enumerate(raw):
        nxt = raw[i + 1]["a"] if i + 1 < len(raw) else n
        a, b = at, min(n, max(at, nxt)) - 1
        if b >= a:
            ps.append(dict(p, a=a, b=b)); at = b + 1
    if not ps or at < n or len(ps) < n / 12:
        raise Keep("the AI's phrases do not cover his words")
    out = []
    for p in ps:
        a = p["a"]
        for i in range(a, p["b"] + 1):
            last = i == p["b"]
            gap = not last and words[i + 1][0] - words[i][1] > .9
            if last or ends(i) or gap or i - a + 1 >= MAX_WORDS:
                out.append(dict(p, a=a, b=i)); a = i + 1
    # a lone small word joins its neighbour inside the same sentence
    i = 1
    while i < len(out):
        p, q = out[i - 1], out[i]
        if q["a"] == q["b"] and not ends(p["b"]) and p["b"] - p["a"] + 2 <= MAX_WORDS and len(t[q["a"]]) < 6:
            p["b"] = q["b"]; out.pop(i)
        else:
            i += 1
    for p in out:
        p["big"] = bigs(p, words, t); p["t0"] = max(0, words[p["a"]][0] - .05)
        p["shot"] = str(p.get("shot") or "kevin")
    for p, q in zip(out, out[1:] + [None]):
        p["t1"] = q["t0"] if q else words[-1][1] + 2.2
    return out


def tokens(p, t):
    """One phrase in style_sync's own spelling; large words get a line of their own."""
    st = STYLE.get(str(p.get("style")).lower(), "S"); c = {"gold": "g", "red": "r"}.get(str(p.get("color")).lower(), "")
    x = "-" if p.get("strike") is True else ""; lines, cur = [], []
    if st == "s" and any(re.search(r"\d", t[i]) for i in p["big"]):
        st = "H"
    small = lambda ws: [" ".join("b:" + w for w in ws[k:k + 4]) for k in range(0, len(ws), 4)] if len(ws) != 5 else [" ".join("b:" + w for w in ws[:3]), " ".join("b:" + w for w in ws[3:])]
    for i in range(p["a"], p["b"] + 1):
        if i in p["big"]:
            if cur:
                lines += small(cur); cur = []
            tok = f"{st}{c}{x}:{t[i]}"
            if i - 1 in p["big"]:
                lines[-1] += " " + tok
            else:
                lines.append(tok)
        else:
            cur.append(t[i])
    return " / ".join(lines + (small(cur) if cur else []))


# ---- the footage ----
def pixabay(q, need):
    """Real filmed, wide, sharp and long enough; the search itself is safe-search."""
    u = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": os.environ["PIXABAY_KEY"], "q": q[:90], "per_page": 30, "safesearch": "true", "video_type": "film"})
    try:
        hits = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30)).get("hits", [])
    except Exception as e:                                           # never print the address: the key is in it
        print(f"    search '{q}' failed ({type(e).__name__})"); return []
    out = []
    for h in hits:
        vs = [v for v in h["videos"].values() if v.get("url") and v["width"] >= 1600 and v["width"] > v["height"]]
        if vs and (h.get("duration") or 0) >= need + .8 and not h.get("isAiGenerated") and not re.search(r"\bai\b|ai.generated|animation|3d|render|cartoon", h.get("tags", ""), re.I):
            v = min(vs, key=lambda v: v["width"]); th = (h["videos"].get("medium") or v).get("thumbnail") or v.get("thumbnail")
            if th:
                out.append({"id": h["id"], "url": v["url"], "thumb": th, "secs": h["duration"], "page": h.get("pageURL"), "tags": h.get("tags", "")})
    return out


def get(url, dst=None):
    b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180).read()
    if dst:
        open(dst + ".part", "wb").write(b); os.replace(dst + ".part", dst)
    return b


def close_look(ims, label):
    """Three moments small, and the middle one large below them: a maker's name on a watch is unreadable in a small picture."""
    from io import BytesIO
    from PIL import Image
    top = Image.open(BytesIO(sheet(ims, [label, "", ""], 512))); S = Image.new("RGB", (1536, top.height + 864), "white")
    S.paste(top, (0, 0)); S.paste(ims[1].convert("RGB").resize((1536, 864), Image.LANCZOS), (0, top.height))
    b = BytesIO(); S.save(b, "JPEG", quality=82); return b.getvalue()


def sheet(ims, labels, w=400):
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(os.path.join(HERE, "assets", "sync_heavy.ttf"), 26); h = w * 9 // 16
    S = Image.new("RGB", (w * len(ims), h + 34), "white"); d = ImageDraw.Draw(S)
    for i, (im, l) in enumerate(zip(ims, labels)):
        S.paste(im.convert("RGB").resize((w, h)), (i * w, 34)); d.text((i * w + 8, 2), l, font=f, fill="black")
    b = BytesIO(); S.save(b, "JPEG", quality=84); return b.getvalue()


STRICT = ("Refuse: any readable brand name, logo, watermark or writing, also small on a watch, car, shirt, screen or sign; a famous person; cartoons, 3D or computer-made pictures; "
          "nudity (also a statue or painting), swimwear, underwear, violence, needles, pills; a child as the main subject; a green or blue screen; anything that shows something else, or only hints at it; "
          "the thing too small, half hidden or hard to make out in one glance at a phone; a scene that clashes with his story (a boat on a river while he talks of someone at his door, "
          "farm or factory machines while he talks of a man holding a bag); another kind than the one named (a propeller plane for a private jet, a statue of someone else); "
          "teeth, skin or an eye so close that it is unpleasant; anything old, dirty or broken that he did not call so.")


def footage(shots, B):
    """{shot name: {"id","at","side"}} for the shots that truly show it. Three rounds: what fails is searched again in other words."""
    from io import BytesIO
    from PIL import Image
    ok, seen, taken, qs = {}, {s: set() for s in shots}, set(), {s: d["q"] for s, d in shots.items()}

    found = {}

    def thing(s):
        return shots[s]["show"] + (f", or simply {shots[s]['else']}" if shots[s].get("else") else "")

    def options(s):
        pool = []
        for q in qs.get(s) or []:
            if q not in found:
                found[q] = pixabay(q, 0); time.sleep(.7)
            pool += [h for h in found[q] if h["secs"] >= shots[s]["need"] + .8 and h["id"] not in seen[s] | taken | {x["id"] for x in pool}][:5]
        out = []
        for h in pool[:10]:
            seen[s].add(h["id"])
            try:
                h["im"] = Image.open(BytesIO(get(h["thumb"]))); h["im"].load(); out.append(h)
            except Exception:
                pass
        print(f"    {s}: {shots[s]['show'][:60]} {qs.get(s)} -> {len(out)} found", flush=True)
        return out

    def moments(s, h):
        f = os.path.join(B, f"P{h['id']}.mp4"); need = shots[s]["need"]
        try:
            if not os.path.exists(f):
                get(h["url"], f)
        except Exception as e:
            print(f"    {s}: download failed ({type(e).__name__})"); return None
        at = round(max(.2, min(1.5, (h["secs"] - need) / 2)), 1); ims = []
        for k in (.08, .5, .92):
            b = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-ss", f"{at + need * k:.2f}", "-i", f, "-frames:v", "1", "-vf", "scale=1600:900:force_original_aspect_ratio=increase,crop=1600:900", "-q:v", "3", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
            if b:
                ims.append(Image.open(BytesIO(b)))
        return (at, ims) if len(ims) == 3 else None

    def fits(rows):
        """{number: True} where what was SEEN is what he MEANS (2 Jan 2027: the look said "an alarm clock on a wooden floor" and still passed it for
        "the floor", and a Buddha for Krishna). Judged on the words alone, without the picture's charm."""
        rows = [(i, s, v) for i, s, v in rows if isinstance(v, dict) and v.get("ok") is True]
        if not rows:
            return {}
        r = ask("Someone speaks and the picture cuts to a stock shot. Would a viewer see at once why this shot is there?\n"
                + "\n".join(f"{i}: he says \"{shots[s]['says']}\"; wanted: {thing(s)}; the shot shows: {str(v.get('sees'))[:120]}; the eye goes to: {str(v.get('main'))[:40]}" for i, s, v in rows)
                + "\nno = the main thing is something else (an alarm clock for a floor), another person or god, a clearly different kind (a propeller plane for a private jet), or odd beside his words. "
                "yes = it is the thing, whatever its colour, place, age or number."
                + ' Return JSON {"fits":{"1":"yes|no"}} with every number.', light=True)
        f = r.get("fits"); f = f if isinstance(f, dict) else {}
        return {i: str(f.get(str(i))).strip().lower() in ("yes", "true") for i, _s, _v in rows}

    def round_(turn):
        nonlocal qs
        left = [s for s in shots if s not in ok and qs.get(s)]
        cand = {s: options(s) for s in left}; names = [s for s in left if cand[s]]
        if names:
            r = ask("Pick stock shots for a video. One picture per shot, each with numbered options. The shots:\n"
                    + "\n".join(f"{s}: {thing(s)} (he says: \"{shots[s]['says']}\")" for s in names)
                    + "\nThe pictures come in that order. " + STRICT + ' Return JSON {"picks":{"s1":[best number, second best], "s2":[]}}: at most 3 numbers for each shot, '
                    "best first. A viewer hearing his words must see that thing; it need not match every detail. An empty list when none shows it.",
                    [sheet([h["im"] for h in cand[s]], [f"{s}   {i + 1}" for i in range(len(cand[s]))]) for s in names], light=True)
            picks = r.get("picks") or {}; look = []
            for s in names:
                p = picks.get(s); n = 0
                for x in p if isinstance(p, list) else [p]:
                    h = cand[s][int(x) - 1] if str(x).isdigit() and 0 < int(x) <= len(cand[s]) else None
                    m = moments(s, h) if h and h["id"] not in taken and n < 2 else None
                    if m:
                        n += 1; taken.add(h["id"]); look.append((s, h) + m)
            print(f"    picks {picks}", flush=True)
            if look:
                r = ask("Check these stock shots before they go into a video. One picture each: its first, middle and last moment, and the middle one again, large.\n"
                        + "\n".join(f"{i}: must show: {thing(x[0])} (he says: \"{shots[x[0]]['says']}\")" for i, x in enumerate(look, 1)) + "\nThe pictures come in that order. " + STRICT
                        + ' Return JSON {"check":{"1":{"sees":"first, what is really in the picture, 4 to 10 words, without guessing","brand":"the maker, logo or name you can read anywhere on a watch, car, phone, laptop, bag, shirt, screen or sign, else empty","bare":false,"symbol":false,"ok":true,"why":"few words","main":"the one thing that draws the eye first, 1 to 4 words","words":"middle|left|right|top|low"}}}. "ok" when the thing itself is clearly '
                        'the main thing in the picture, not what something else stands on, and '
                        'seen in all three moments and nothing refused is in them; an action must be seen being done ("speaking" is a mouth that talks, not someone standing there). Judge the thing only: the room, place, age, style, colour, size or how many never matter. "bare" = true for a naked or half naked body, a bikini or other swimwear or underwear, also a statue or a painting. "symbol" = true when it only stands for his words (an escalator for a rising price) and is not the thing itself. "words" = where large words would cover no face and not the main thing.',
                        [close_look(ims, str(i)) for i, (_s, _h, _a, ims) in enumerate(look, 1)])
                ch = r.get("check") or {}; fit = fits([(i, s, ch.get(str(i))) for i, (s, *_r) in enumerate(look, 1)])
                for i, (s, h, at, _) in enumerate(look, 1):
                    v = ch.get(str(i)); v = v if isinstance(v, dict) else {}
                    print(f"    {s}: {'yes' if v.get('ok') is True else 'no'} P{h['id']} [{str(v.get('sees'))[:60]}] {str(v.get('why'))[:70]}", flush=True)
                    bad = [k for k in ("brand", "bare", "symbol") if v.get(k) and str(v[k]).strip().lower() not in ("", "none", "no", "false", "empty", "n/a", "null")]
                    if bad:                                          # the AI named a fault itself, whatever its "ok" says
                        print(f"      refused: {', '.join(f'{k} {str(v[k])[:30]}' for k in bad)}", flush=True)
                    if v.get("ok") is True and not fit.get(i):
                        print(f"      refused: not what he means ({str(v.get('main'))[:30]})", flush=True); bad = ["other"]
                    if v.get("ok") is True and not bad and s not in ok:
                        ok[s] = {"id": f"P{h['id']}", "at": at, "page": h["page"], "secs": h["secs"],
                                 "side": {"left": "<left> ", "right": "<right> ", "top": "<top> ", "low": "<low> "}.get(v.get("words"), "")}
        left = [s for s in shots if s not in ok]
        if not left or turn == 2 or (turn and len(ok) >= .75 * len(shots)) or time.time() - CLOCK[0] > LIMIT * (.55 if turn else .7):
            return False
        r = ask("A stock video site had nothing good for these shots. Give three NEW searches of 1 to 3 plain words for each: the same thing under other names, "
                "simpler, or the most common way it is filmed. Never a different thing or a symbol.\n"
                + "\n".join(f"{s}: {shots[s]['show']} (he says: \"{shots[s]['says']}\"; already tried: {', '.join(qs.get(s) or [])})" for s in left)
                + '\nReturn JSON {"q":{"s1":["...","...","..."]}}.', light=True)
        new = r.get("q") or {}
        qs = {s: [str(x) for x in new.get(s) or []][:3] if isinstance(new.get(s), list) else [] for s in left}
        return True

    for turn in range(3):
        try:
            if not round_(turn):
                break
        except Keep as e:                                            # the AI is out: what is already approved still counts
            print(f"    footage stops here: {e}", flush=True); break
    return ok


# ---- our words never lie on a face in the footage (2 Jan 2027: "thinking" stood across a man's face; the AI had said the middle was free) ----
def stock_faces(f, at, secs):
    """Every face in those seconds of a shot, as (x0, y0, x1, y1) of the picture, four times a second."""
    import cv2, numpy as np
    det = cv2.FaceDetectorYN_create(os.path.join(HERE, "assets", "yunet.onnx"), "", (960, 540), 0.55, 0.3, 5000)
    p = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-ss", f"{at:.2f}", "-t", f"{secs:.2f}", "-i", f, "-an", "-vf",
                        "fps=4,scale=960:540:force_original_aspect_ratio=increase,crop=960:540", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    n, out = 960 * 540 * 3, []
    for i in range(len(p) // n):
        found = det.detect(np.frombuffer(p[i * n:(i + 1) * n], np.uint8).reshape(540, 960, 3))[1]
        out += [(q[0] / 960, q[1] / 540, (q[0] + q[2]) / 960, (q[1] + q[3]) / 540) for q in (found if found is not None else []) if q[2] / 960 >= .03]
    if not p:
        raise Keep("a shot could not be read for faces")
    return out


def sync():
    """style_sync itself, for its layout: the words are measured where they will really stand."""
    if "style_sync" not in sys.modules:
        import importlib.util as U
        m = U.module_from_spec(U.spec_from_file_location("style_sync", os.path.join(HERE, "style_sync.py"))); sys.modules["style_sync"] = m; m.__spec__.loader.exec_module(m)
    return sys.modules["style_sync"]


def word_boxes(toks, side):
    """Where the words of one phrase stand on a shot, as (x0, y0, x1, y1) of the window."""
    S = sync(); lines = []
    for ln in toks.split(" / "):
        lines.append([])
        for x in ln.split():
            st, w = x.split(":", 1); lines[-1].append({"k": st[0], "c": st[1:].strip("-"), "x": "-" in st, "w": w, "t": 0})
    its = S.layout({"lines": lines, "shot": "P0@0", "side": side.strip(), "room": 0})
    return [((o["xy"][0] + o["m"]) / S.PW, (o["xy"][1] + o["m"]) / S.PH, (o["xy"][0] + o["mask"].size[0] - o["m"]) / S.PW, (o["xy"][1] + o["mask"].size[1] - o["m"]) / S.PH) for o in its]


def free_side(phrases, fs, first=""):
    """The place where no word of these phrases touches a face, or None. The shot is slowly enlarged, up to 12%: faces are measured at both ends."""
    grown = [tuple((v - .5) / z + .5 for v in f) for f in fs for z in (1, .88)]
    def hit(w, f):
        x, y = min(w[2], f[2]) - max(w[0], f[0]), min(w[3], f[3]) - max(w[1], f[1])
        return x > 0 and y > 0 and x * y > .02 * (f[2] - f[0]) * (f[3] - f[1])
    for side in dict.fromkeys([first, "", "<left> ", "<right> ", "<low> ", "<top> "]):
        if not any(hit(w, f) for p in phrases for w in word_boxes(p, side) for f in grown):
            return side
    return None


ANYONE = re.compile(r"(?i)^\W*(an? |the |some |two |three |several )?(other |random |single )?(person|man|woman|people|men|women|adult|human|figure|someone)( (standing|talking|speaking|walking|sitting|alone))?\W*$|assets?$|\bconcept")


# ---- one clip ----
def hear_again(cut, words, said):
    """A word the AI finds impossible is changed only when a second, short listen hears the better one itself."""
    import kt_payoff
    n = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
    for m in (said if isinstance(said, list) else [])[:4]:
        try:
            i, w = int(m["i"]), str(m["word"]).strip(); a, b, old = words[i]
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        if " " in w or not n(w) or n(w) == n(old):
            continue
        hit = any(n(h[2]) == n(w) and abs(h[0] - a) < .7 for h in kt_payoff.heard_words(cut, max(0, a - 5), b + 4))
        print(f"    misheard? '{old}' -> '{w}': {'yes, heard again' if hit else 'not confirmed, left'}", flush=True)
        if hit:
            words[i] = (a, b, (w[0].upper() if old[0].isupper() else w[0]) + w[1:] + re.search(r"[^A-Za-z0-9']*$", old).group(0))


SEEN = {}          # his face in this clip, looked at once


def plan(cut, words, end, hook, B):
    """style_sync's spec for this clip."""
    t = [w[2] for w in words]; r = None; seen = SEEN.pop(cut, None) or faces(cut, end + 1.5); gone = []
    for i, w in enumerate(words):
        if not him(seen, w[0], w[1]) and not wide(seen, w[0], w[1]):
            gone += [i]
    spans = []
    for i in gone:
        if spans and i <= spans[-1][1] + 2:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    print(f"    Kevin not on screen at words {spans}", flush=True)
    note = ("\nKEVIN IS NOT ON SCREEN during words " + ", ".join(f"{a}-{b}" for a, b in spans) + ": every phrase that touches them MUST have a shot (never \"kevin\"), "
            "of the nearest thing he names there; begin and end phrases at these numbers where you can.") if spans else ""
    for go in range(2):
        r = ask(RULES % (" ".join(f"{i}:{w}" for i, w in enumerate(t)), " / ".join(hook), note), big=True)
        try:
            hear_again(cut, words, r.get("misheard")); t[:] = [w[2] for w in words]
            ps = tidy(r, words); break
        except Keep:
            if go:
                raise
    sh = r.get("shots") or {}
    for p in ps:
        p["him"] = him(seen, p["t0"], min(p["t1"], end + 1.2))
        p["wide"] = None if p["him"] else wide(seen, p["t0"], min(p["t1"], end + 1.2))
        if p["shot"] not in sh:
            p["shot"] = "kevin"
    if not ps[0]["him"]:
        raise Keep("Kevin is not clearly on screen when the clip opens")
    if not (ps[-1]["him"] or ps[-1]["wide"]):
        raise Keep("Kevin is not clearly on screen when the clip ends")
    ps[0]["shot"] = ps[-1]["shot"] = "kevin"
    # runs of one shot: too short to read, or so long it goes stale -> Kevin
    runs, i = [], 0
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1]["shot"] == ps[i]["shot"]:
            j += 1
        if ps[i]["shot"] != "kevin":
            while j > i and ps[j]["t1"] - ps[i]["t0"] > MAX_SHOT:
                ps[j]["shot"] = "kevin"; j -= 1
            if ps[j]["t1"] - ps[i]["t0"] < MIN_SHOT:
                for q in ps[i:j + 1]:
                    q["shot"] = "kevin"
            else:
                runs.append((i, j))
        i = j + 1
    want = {}
    for n, (i, j) in enumerate(runs, 1):
        if not isinstance(sh[ps[i]["shot"]], dict) or ANYONE.match(str(sh[ps[i]["shot"]].get("show", ""))):
            continue
        d = sh[ps[i]["shot"]]; q = d.get("q") or []; q = [q] if isinstance(q, str) else [str(x) for x in q][:3]
        if not isinstance(d, dict) or not d.get("show") or not q:
            continue
        want[f"s{n}"] = {"show": bare(str(d["show"])), "else": bare(str(d.get("else") or "")), "q": q, "need": ps[j]["t1"] - ps[i]["t0"] + .4, "says": " ".join(t[ps[i]["a"]:ps[j]["b"] + 1]), "run": (i, j)}
    got = footage(want, B)
    for p in ps:
        p["pic"] = None
    for s, g in got.items():
        i, j = want[s]["run"]
        for p in ps[i:j + 1]:
            p["pic"] = g
    # a shot stays while he finishes the thought, instead of flashing by
    for s, g in got.items():
        i, j = want[s]["run"]
        while j + 1 < len(ps) - 1 and not ps[j + 1]["pic"] and not re.search(r"[.!?][\"')]*$", t[ps[j]["b"]]):
            long = ps[j + 1]["t1"] - ps[i]["t0"]
            if long > 4.5 or g["at"] + long + .8 > g["secs"]:
                break
            j += 1; ps[j]["pic"] = g
    # seconds without Kevin and without a shot of their own: the shot beside them runs on, if it is long enough
    for order in (range(1, len(ps)), range(len(ps) - 2, 0, -1)):
        for n in order:
            p, o = ps[n], ps[n - 1 if order.step > 0 else n + 1]
            if p["pic"] or p["him"] or p["wide"] or not o["pic"]:
                continue
            run = [q for q in ps if q["pic"] is o["pic"]] + [p]; long = max(q["t1"] for q in run) - min(q["t0"] for q in run)
            if long <= 9 and o["pic"]["at"] + long + .8 <= o["pic"]["secs"]:
                p["pic"] = o["pic"]
    for s, g in list(got.items()):
        on = [p for p in ps if p["pic"] is g]
        fs = stock_faces(os.path.join(B, f"{g['id']}.mp4"), g["at"], on[-1]["t1"] - on[0]["t0"]) if on else []
        side = free_side([tokens(p, t) for p in on], fs, g["side"]) if fs else g["side"]
        if side != g["side"]:
            print(f"    {s} {g['id']}: {'a face everywhere the words could go: shot left out' if side is None else 'words moved off a face to ' + (side.strip() or 'the middle')}", flush=True)
        if side is None:
            del got[s]
            for p in on:
                p["pic"] = None
        else:
            g["side"] = side
    return arrange(ps, t, hook, B, len(want)), ps


def arrange(ps, t, hook, B, wanted):
    """style_sync's spec from the phrases and the shots they hold."""
    kev, spec, last, flip, src, card = {}, [], None, 0, {}, 0
    for n, p in enumerate(ps):
        if p["pic"]:
            name = f"{p['pic']['id']}@{p['pic']['at']}"; src[p["pic"]["id"]] = p["pic"]["page"]; side = p["pic"]["side"]
        else:
            side = ""; c = None
            if not p["him"] and not p["wide"] or not (p["wide"] or any(crop(p["him"], k) for k in ("K1", "K2", "KC", "KU"))):
                if not (spec and last and last[0][:2] == "KB"):
                    last = (f"KB{len(kev)}", (9, 9, 9), p["t0"]); kev[last[0]] = [round(min((q for q in ps if q["him"]), key=lambda q: abs(q["t0"] - p["t0"]))["t0"] + .2, 2)]
                card += p["t1"] - p["t0"]; name = last[0]
                spec.append(((f"[{name}] " if spec[-1][1] != name else "") + tokens(p, t), name)) if spec else None
                if not spec:
                    raise Keep("Kevin fills the picture when the clip opens")
                continue
            if not p["him"]:
                name, face, t0 = f"KC{len(kev)}", (9, 9, 9), p["t0"]; kev[name] = p["wide"]
            elif last and last[0][0] == "K" and abs(last[1][0] - p["him"][0]) < .05 and abs(last[1][2] / p["him"][2] - 1) < .25 and p["t0"] - last[2] < 7:
                name, face, t0 = last
            else:
                order = (["K1", "K2"] if flip % 2 == 0 else ["K2", "K1"]) + ["KC", "KU"]; flip += 1
                kind, c = next(((k, crop(p["him"], k)) for k in order if crop(p["him"], k)), (None, None))
                if not c:
                    raise Keep("Kevin fills the picture: no room for words beside him")
                name = f"{'KC' if kind == 'KU' else kind}{len(kev)}"; kev[name] = c; face, t0 = p["him"], p["t0"]
            last = (name, face, t0)
        if p["pic"]:
            last = (name, None, p["t0"])
        head = "" if spec and spec[-1][1] == name else f"[{name}] "
        spec.append((side + head + tokens(p, t), name))
    if card > .15 * (ps[-1]["t1"] - ps[0]["t0"]):
        raise Keep(f"{card:.0f} s would be words on a plain background: too much without Kevin or footage")
    share = sum(p["t1"] - p["t0"] for p in ps if p["pic"]) / (ps[-1]["t1"] - ps[0]["t0"])
    n = len({id(p["pic"]) for p in ps if p["pic"]}); print(f"    {n} of {wanted} shots approved, {share:.0%} of the clip, {card:.0f} s on a text card")
    if n < MIN_SHOTS or share < .12:
        raise Keep(f"only {n} shots ({share:.0%} of the clip) truly show what he says")
    return {"headline": hook, "broll": B, "kev": kev, "phrases": [x[0] for x in spec], "sources": src,
            "licence": "Pixabay Content License: free for commercial use, no credit needed (pixabay.com/service/license-summary)"}


def last_look(mp4, ps, t):
    """The finished picture of every shot with our words on it, beside what he says: the shots a viewer would find wrong (2 Jan 2027: a watch stood
    under "health", a bikini under "the lady's lying on the table", and every check before had passed them). No answer = Keep: nothing goes out unseen."""
    from io import BytesIO
    from PIL import Image
    runs = []
    for p in ps:
        if p["pic"] and runs and runs[-1][-1]["pic"] is p["pic"]:
            runs[-1].append(p)
        elif p["pic"]:
            runs.append([p])
    pics = []
    for i, run in enumerate(runs, 1):
        ims = []
        for p in (run if len(run) <= 3 else [run[0], run[len(run) // 2], run[-1]]):
            b = subprocess.run([FF, "-nostdin", "-loglevel", "error", "-ss", f"{max(p['t0'], p['t1'] - .2):.2f}", "-i", mp4, "-frames:v", "1", "-vf", "crop=1080:608:0:656", "-q:v", "3", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
            if not b:
                raise Keep("the finished clip could not be looked at")
            ims.append(Image.open(BytesIO(b)))
        pics.append(sheet(ims, [str(i)] + [""] * 2, 560))
    says = [" | ".join(" ".join(t[p["a"]:p["b"] + 1]) for p in run) for run in runs]
    r = ask("These are shots of a finished video, as a viewer sees them; the white, gold or red words are ours. One picture per shot, one to three moments of it. He says:\n"
            + "\n".join(f'{i}: "{x}"' for i, x in enumerate(says, 1)) + "\nThe pictures come in that order. First write what is really there, then judge like a strict editor. "
            "bad = true when: it is not the thing he names, or fits only some of the words on it (a watch under \"health\"); someone only stands there while he talks of speaking or doing; our words lie on a face; "
            "our words cannot be read; swimwear or a bare body; a god, saint or famous person; a logo; something ugly, unpleasant, blurred or too dark to make out; the thing is too small to notice on a phone. "
            'Return JSON {"shots":{"1":{"sees":"4 to 10 words","bad":false,"why":"few words"}}} with every number.', pics, big=True)
    v = r.get("shots") or {}; wrong = []
    for i, (run, x) in enumerate(zip(runs, says), 1):
        a = v.get(str(i))
        if not isinstance(a, dict) or not isinstance(a.get("bad"), bool):
            raise Keep("the last look gave no clear answer")
        print(f"    last look {i}: {'BAD' if a['bad'] else 'good'} [{str(a.get('sees'))[:60]}] \"{x[:50]}\" {str(a.get('why'))[:70]}", flush=True)
        wrong += run if a["bad"] else []
    return wrong


def caps(ps, words, off=0.0):
    out = []
    for p, q in zip(ps, ps[1:] + [None]):
        out.append([round(p["t0"] - off, 3), round((q["t0"] if q else words[p["b"]][1] + .3) - off, 3), " ".join(w[2] for w in words[p["a"]:p["b"] + 1])])
    return out


def black_or_stuck(mp4, secs):
    """The picture window only: seconds that are black or do not move, before the fade."""
    r = subprocess.run([FF, "-nostdin", "-hide_banner", "-t", f"{secs:.2f}", "-i", mp4, "-an", "-vf", "crop=1080:608:0:656,blackdetect=d=0.15:pix_th=0.08,freezedetect=n=0.0005:d=1.2", "-f", "null", "-"], capture_output=True, text=True).stderr
    return re.findall(r"black_start:[\d.]+|freeze_start: [\d.]+", r)


def make(src, t_in, t_out, hook, out, key="clip", fix=None, work=None, end_words=None):
    """The sync-look clip at `out`. Raises Keep when the old look must stay."""
    if not os.environ.get("PIXABAY_KEY"):
        raise Keep("no PIXABAY_KEY on this server")
    work = work or os.path.join("/tmp/sync", re.sub(r"\W", "_", key)); B = os.path.join(work, "px"); os.makedirs(B, exist_ok=True)
    cut, T = os.path.join(work, "cut.mp4"), t_out - t_in
    subprocess.run([FF, "-nostdin", "-y", "-loglevel", "error", "-ss", f"{t_in:.3f}", "-t", f"{T + 5:.3f}", "-i", src, "-vf",
                    "scale=1960:1104:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", cut], check=True)
    SEEN[cut] = faces(cut, T + 1.5); areas = beside_him(SEEN[cut], cut, T + 1.5)
    if areas:
        quiet(cut, areas); print("    out of focus beside him: " + ", ".join(f"{a:.2f}-{b:.2f} at {t0:.1f}-{t1:.1f}s" for a, b, t0, t1 in areas), flush=True)
    if len(page_text(samples(cut, T))) >= 2:
        raise Keep("a page of text stands behind Kevin: our words could not be read on it")
    allw = heard(src, t_in, t_out + 5, key, fix)
    import kt_render as R
    said = R.drop_stutters([w for w in allw if w[0] < T - .02]); after = [w for w in allw if w[0] >= T - .02]
    n = lambda w: re.sub(r"[^a-z0-9]", "", w.lower()); last = n(((end_words or "").split() or [""])[-1])
    if last and last in [n(w[2]) for w in said[-4:]]:              # a word of the next sentence, caught at the cut, goes back
        k = max(i for i, w in enumerate(said) if n(w[2]) == last); after = said[k + 1:] + after; said = said[:k + 1]
    said = sentence_case(said)
    closed = bool(last) and n(said[-1][2]) == last                 # the factory's own ending check heard the sentence close on this word
    if len(said) < 15:
        raise Keep("too few words heard")
    wp = os.path.join(work, "words.json"); json.dump({"words": [list(w) for w in said + after]}, open(wp, "w"))
    def ends(k, shut):
        try:
            sync().ending({"video": cut, "words": wp, "t_out": round(said[k][0] + .01, 3), "closed": shut}); return ""
        except SystemExit as e:
            return str(e)
    why = ends(len(said) - 1, closed); back = False
    if why:                                                          # back to the last sentence he really finished (2 Jan 2027: 4 of 12 clips stopped here)
        k = next((k for k in range(len(said) - 2, 14, -1) if said[k][1] >= max(25, .6 * T) and re.search(r"[.!?][\"')]*$", said[k][2]) and not ends(k, False)), None)
        if k is None:
            raise Keep(why)
        print(f"    {why}: it ends {said[-1][1] - said[k][1]:.1f} s sooner, on '{' '.join(w[2] for w in said[max(0, k - 5):k + 1])}'", flush=True)
        after, said, closed, back = said[k + 1:] + after, said[:k + 1], False, True
    if os.environ.get("SYNC_SCAN"):
        raise Ready("everything that needs no AI is right")
    CLOCK[0] = time.time(); spec, ps = plan(cut, said, said[-1][1], hook, B); print(f"    words and footage in {time.time() - CLOCK[0]:.0f}s", flush=True)
    json.dump({"words": [list(w) for w in said + after]}, open(wp, "w"))                # again: a misheard word may be put right by now
    base = dict(video=cut, words=wp, t_in=0.0, t_out=round(said[-1][0] + .01, 3), closed=closed)
    spec.update(base); render(spec, out); CLOCK[0] = time.time(); t = [w[2] for w in said]; wrong = last_look(out, ps, t)
    if wrong:                                                      # Kevin himself in their place, and the clip once more
        for p in wrong:
            p["pic"] = None
        spec = dict(arrange(ps, t, hook, B, 0), **base); render(spec, out)
    json.dump(spec, open(os.path.join(work, "spec.json"), "w"), indent=1); spec["back"] = back
    # EVERY WORD IS ITS OWN CAPTION HERE, so the timing gate grades every word; phrases are written once it has passed
    json.dump([[max(0, w[0] - .05), x[0] - .05 if x else w[1] + .3, w[2]] for w, x in zip(said, said[1:] + [None])], open(os.path.splitext(out)[0] + "__caps.json", "w"))
    bad = black_or_stuck(out, said[-1][1] - .1)
    if bad:
        raise Keep("picture fault: " + ", ".join(bad[:3]))
    return spec, ps, said


def render(spec, out):
    p = os.path.splitext(out)[0] + ".spec.json"; json.dump(spec, open(p, "w"))
    r = subprocess.run([sys.executable, os.path.join(HERE, "style_sync.py"), p, out], capture_output=True, text=True, env=dict(os.environ, WF_FFMPEG=FF))
    os.remove(p)
    if r.returncode or not os.path.exists(out):
        raise Keep("render: " + (r.stderr.strip().splitlines() or ["?"])[-1][:160])


def short_cut(spec, ps, said, ys, ye, out, ends=()):
    """The under-60-second YouTube cut in the same look, from the same shots (ys, ye: seconds of the clip)."""
    # ends = a second listener's sentence ends (seconds, word): the word list alone often has no full stops
    n = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    shut = lambda i: bool(re.search(r"[.!?][\"')]*$", said[i][2])) or any(abs(e - said[i][1]) < .8 and n(w) == n(said[i][2]) for e, w in ends)
    spec = dict(spec, shut=[i for i in range(len(said)) if shut(i)])
    first = next((i for i, p in enumerate(ps) if p["t0"] >= ys - .12), 0)
    try:                                                    # never from the middle of a sentence
        if (first == 0 or shut(ps[first - 1]["b"])) and part(spec, ps, said, ys, ye, out):
            return True
    except (SystemExit, Keep) as e:
        print(f"    YouTube cut: {e}", flush=True)
    # THE PLANNED END WAS NOT A FINISHED SENTENCE: from the clip's own opening to the latest one that is (31 Dec 2026)
    good = [i for i, p in enumerate(ps[:-1]) if not p["pic"] and 25 <= said[p["b"]][1] - ps[0]["t0"] <= 57 and shut(p["b"])
            and said[p["b"] + 1][0] - said[p["b"]][1] >= .3]
    for i in good[::-1][:6]:
        try:
            if part(spec, ps, said, 0, said[ps[i]["b"]][1], out):
                print(f"    YouTube cut ends on '{said[ps[i]['b']][2]}'", flush=True); return True
        except (SystemExit, Keep) as e:
            print(f"    YouTube cut: {e}", flush=True)
    return False


def part(spec, ps, said, ys, ye, out):
    q = [i for i, p in enumerate(ps) if p["t0"] >= ys - .12 and said[p["b"]][1] <= ye + .12]
    if not q or q != list(range(q[0], q[-1] + 1)) or ps[q[0]]["pic"] or ps[q[-1]]["pic"]:
        return False
    ph = spec["phrases"][q[0]:q[-1] + 1]
    if "[" not in ph[0]:
        ph[0] = next(re.search(r"\[[^\]]+\] ", x).group(0) for x in reversed(spec["phrases"][:q[0]]) if "[" in x) + ph[0]
    a, b = max(0, ps[q[0]]["t0"] - .1), said[ps[q[-1]]["b"]][1] - .01
    render(dict(spec, phrases=ph, t_in=a, t_out=b, closed=ps[q[-1]]["b"] in spec.get("shut", ())), out)
    json.dump(caps(ps[q[0]:q[-1] + 1], said, a), open(os.path.splitext(out)[0] + "__caps.json", "w"))
    return True


def on_the_sound(mp4, said):
    """A second look at the timing, sharper than the gate, which takes a breath for a word: after every silence the next word must come
    up exactly as the sound does. Captions moved by 0.15 s on purpose fell from 81% to 8% here (31 Dec 2026)."""
    r = subprocess.run([FF, "-nostdin", "-hide_banner", "-i", mp4, "-af", "silencedetect=noise=-38dB:d=0.25", "-f", "null", "-"], capture_output=True, text=True).stderr
    e = []
    for a, b in zip(re.findall(r"silence_start: ([\d.]+)", r), re.findall(r"silence_end: ([\d.]+)", r)):
        nxt = [w[0] for w in said if w[0] > float(a) + .08]
        if float(a) >= .1 and nxt and float(b) < said[-1][0]:
            e.append(abs(nxt[0] - float(b)))
    good = sum(x <= .15 for x in e) / max(1, len(e)); mid = sorted(e)[len(e) // 2] if e else 9
    print(f"    on the sound: {good:.0%} of {len(e)} starts, median {mid:.2f}s", flush=True)
    return len(e) >= 12 and good >= .7 and mid <= .08


def upgrade(mp4, src, c, key, youtube=True):
    """Called by build_shard.py for a clip that passed every gate. True = `mp4` is now the sync look."""
    stem = os.path.splitext(mp4)[0]; t0 = time.time(); keep = f"/tmp/sync/old_{os.path.basename(stem)}"
    try:
        import kt_render as R, kt_snap, kt_kevin
        import kt_batch_build as BB
        a, b = float(c["in"]), float(c["out"]); hook = [h.upper() for h in c["hook"] if h.strip()][:3]
        new = f"/tmp/sync/{os.path.basename(mp4)}"; os.makedirs("/tmp/sync", exist_ok=True)
        spec, ps, said = make(src, a, b, hook, new, key, c.get("fix"), end_words=c.get("end_words"))
        # THE SAME GATES AS EVERY CLIP, on the new file
        s = subprocess.run([sys.executable, os.path.join(K, "kt_sync_check.py"), new], capture_output=True, text=True, cwd=K)
        if s.returncode and not ("words captioned 100%" in s.stdout and on_the_sound(new, said)):
            raise Keep("caption timing: " + s.stdout.strip()[-160:])
        print("    timing " + s.stdout.strip()[-110:], flush=True); json.dump(caps(ps, said), open(os.path.splitext(new)[0] + "__caps.json", "w"))
        import kt_qc                                                  # the last gate before the queue, asked here while the old look is still there to keep
        v, why = kt_qc.check(new)
        if v == "fail":
            raise Keep("; ".join(why[:3]))
        ok, why = kt_kevin.check(new)
        if not ok:
            raise Keep(why)
        v = subprocess.run([sys.executable, os.path.join(K, "kt_verify_render.py"), new], capture_output=True, text=True, cwd=K).stdout
        why = BB.opens_wrong(src, a, v, c.get("start_words")) or BB.closes_wrong(v, " ".join(w[2] for w in said[-5:]) if spec["back"] else c.get("end_words"))
        if why:
            raise Keep(why)
        yt = None
        if youtube and R.duration_of(new) > R.YT_MAX:
            import kt_payoff
            ends = [(e - a, x.split()[-1]) for _s, e, x in kt_payoff.sentences(src, max(0, a - 5), b + 5) if re.search(r"[.!?][\"')]*$", x.strip())]
            win = R.yt_window(kt_snap.silences(src), a, b); yt = os.path.splitext(new)[0] + "__yt59.mp4"
            if not (win and short_cut(spec, ps, said, win[0] - a, win[1] - a, yt, ends) and R.duration_of(yt) < 60):
                raise Keep("no clean under-60-second cut for YouTube in the new look")
        # everything stands: the new files take the old ones' names
        for f in glob.glob(glob.escape(stem) + "*"):
            os.makedirs(keep, exist_ok=True); shutil.move(f, keep)
        for f in glob.glob(glob.escape(os.path.splitext(new)[0]) + "*"):
            shutil.move(f, os.path.dirname(mp4))
        R.thumb(mp4)
        if yt:
            R.thumb(stem + "__yt59.mp4")
        R.make_story(mp4)
        print(f"SYNC LOOK: {os.path.basename(mp4)} made in {time.time() - t0:.0f}s", flush=True)
        return True
    except BaseException as e:                                       # a style never costs a clip
        if isinstance(e, KeyboardInterrupt):
            raise
        if os.path.isdir(keep):
            for f in glob.glob(glob.escape(stem) + "*"):
                os.remove(f)
            for f in os.listdir(keep):
                shutil.move(os.path.join(keep, f), os.path.dirname(mp4))
        WHY[0] = e
        print(f"SYNC LOOK KEPT OFF {os.path.basename(mp4)}: {e if isinstance(e, (Keep, SystemExit)) else type(e).__name__ + ': ' + str(e)[:200]}", flush=True)
        return False


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    s_, a_, b_, o_, h_ = sys.argv[1:6]
    make(s_, float(a_), float(b_), h_.split("|"), o_, os.path.basename(o_)[:-4])
