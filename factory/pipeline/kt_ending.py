#!/usr/bin/env python3
"""HAS HE FINISHED? Every clip, both looks. (Yaren, 30 Dec 2026)

A style sample ended "That's what happens to you." - and the sentence is "That's what happens to you, whatever external
situations or conditions happen, it affects you." The transcript had put a full stop in the middle of it. The live gate
had the same hole: an ending the planner NAMED was kept even when kt_payoff said the next line completes it, and of 200
planned endings about 8 stopped inside a sentence ("the secrets of how to use" / "the mind, the formula").

So a full stop is no longer believed on its own. An ending stands only when
  1. a listener hears the sentence close there,
  2. the words after it do not carry the same sentence on ("whatever...", "because...", "which..."), and
  3. he really stops: a pause you can hear before the next word.
If not, the clip runs on to the first ending that passes; if there is none, it is not made."""
import re

# Opening words that hang on the sentence BEFORE them. "So", "and", "but", "that's why" are left out on purpose: Kevin
# starts new sentences with them, and 20 of the 29 endings a wider list flagged were good ones.
CARRIES_ON = re.compile(r"^\W*(whatever|whoever|wherever|whichever|because|cause|which|unless|until|whether|meaning|no matter|"
                        r"even (if|though)|so that|as long as|as if|as though|especially|including|such as|or else|rather than|"
                        r"instead of|except|than|that (you|he|she|they|we|i))\b", re.I)      # "plug into a system" + "that you could never..." (31 Dec 2026)
STOP = re.compile(r"[.!?][\"'\u201d\u2019)]*$")
PAUSE = 0.25            # the breath after a finished sentence; between two words of one sentence it is 0.00-0.20 s
FILLER = re.compile(r"m+h+m+|m+|u+h+|u+m+|uhhuh|h+m+|yeah|yep|okay|ok|right|sure|wow")
ROOM = 0.70             # quiet the fade-out needs so it never covers his last word
LONG = 0.80             # after this much silence the thought is over even if the next one opens on a word above


def unfinished(last, nxt, pause):
    """'' when he has finished, else the reason. last = the closing words, nxt = the words after them, pause in seconds."""
    if not nxt.strip():
        return ""
    if pause >= LONG and STOP.search(last.strip()):
        return ""
    m = CARRIES_ON.match(nxt)
    if m:
        return f"the sentence goes on: '{' '.join(nxt.split()[:5])}'"
    if not STOP.search(last.strip()) and pause < LONG:
        return "no sentence end there"
    if pause < PAUSE:
        return f"he does not stop there ({pause:.2f} s before the next word)"
    return ""


def quiet_after(level, step, start, nxt, floor=22.0):
    """Longest quiet stretch from inside the last word to just past the next one's start. level = loudness in dB."""
    import numpy as np
    loud = np.percentile(level, 90); run = best = 0
    for v in level[max(0, int((start + .08) / step)):int((nxt + .15) / step)]:
        run = run + 1 if v < loud - floor else 0
        best = max(best, run)
    return best * step


def levels(x, sr, step=.02):
    import numpy as np
    n = int(sr * step)
    return 20 * np.log10(np.array([np.sqrt((x[i:i + n] ** 2).mean()) for i in range(0, len(x) - n, n)]) + 1e-6)


def judge(words, k, level, step=.02, off=0.0, closed=False):
    """Reason that word k cannot be the last one ('' = it can). words = [(start, end, text)]; level starts at `off`;
    closed = a second listener hears the sentence end here (one listener alone misses full stops)."""
    if k + 1 >= len(words):
        return "nothing heard after it, so nobody can tell - listen further"
    p = quiet_after(level, step, words[k][0] - off, words[k + 1][0] - off)
    return unfinished(" ".join(w[2] for w in words[max(0, k - 5):k + 1]) + ("." if closed else ""), " ".join(w[2] for w in words[k + 1:k + 9]), p)


def sound(src, t0, t1):
    import os
    import subprocess
    import numpy as np
    ff = os.path.expanduser("~/Kamay/bin/ffmpeg")
    b = subprocess.run([ff if os.path.exists(ff) else "ffmpeg", "-loglevel", "error", "-ss", f"{t0:.2f}", "-t", f"{t1 - t0:.2f}", "-i", src,
                        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(b[:len(b) // 4 * 4], "<f4")


def shut(ws, i, ends):
    """The second listener (`ends` = its sentence ends) hears the sentence close on word i too."""
    import kt_payoff
    return any(abs(e - ws[i][1]) < .8 and w == kt_payoff.word_key(ws[i][2]) for e, w in ends)


def stands(ws, j, lv, t0, ends):
    """Word j can be the last one: a finished sentence, a real stop, and a line that needs nothing after it."""
    import kt_payoff
    if FILLER.fullmatch(re.sub(r"[^a-z]", "", ws[j][2].lower())):     # "Mm-hmm." / "Yeah." is someone nodding along, never an ending
        return False
    if not (STOP.search(ws[j][2]) or shut(ws, j, ends)) or judge(ws, j, lv, off=t0, closed=shut(ws, j, ends)):
        return False
    i = j
    while i > 0 and not STOP.search(ws[i - 1][2]) and j - i < 40:
        i -= 1
    line = " ".join(w[2] for w in ws[i:j + 1])
    return not kt_payoff.depends(line if STOP.search(line) else line + ".", " ".join(w[2] for w in ws[j + 1:j + 12]))


def settle(src, t_out, end_words, reach=20.0):
    """For the live factory. (t_out, end_words, note): the ending as planned if he has finished there, else the first
    finished one within `reach` seconds, then the nearest one before; (None, None, why) when there is none. Unreadable audio changes nothing."""
    import kt_payoff
    t0 = max(0.0, t_out - 12.0)
    ws = [w for w in kt_payoff.heard_words(src, t0, t_out + reach + 6.0) if re.search(r"\w", w[2])]
    want = [kt_payoff.word_key(w) for w in (end_words or "").split() if kt_payoff.word_key(w)][-2:]
    keys = [kt_payoff.word_key(w[2]) for w in ws]
    at = [i + len(want) - 1 for i in range(len(ws) - len(want) + 1) if want and keys[i:i + len(want)] == want and abs(ws[i + len(want) - 1][1] - t_out) < 3.0]
    if not at:
        at = [i for i, w in enumerate(ws) if w[0] < t_out - .1][-1:]
    if not at:
        return t_out, end_words, ""
    k = min(at, key=lambda i: abs(ws[i][1] - t_out))
    x = sound(src, t0, t_out + reach + 6)
    if len(x) < 16000:
        return t_out, end_words, ""
    lv = levels(x, 16000); sents = kt_payoff.sentences(src, max(0.0, t_out - 25), t_out + reach + 6)
    # the two listeners' clocks differ by up to half a second, so the closing WORD must match too
    ends = [(e, kt_payoff.word_key(t.split()[-1])) for _a, e, t in sents if STOP.search(t)]
    why = judge(ws, k, lv, off=t0, closed=shut(ws, k, ends))
    if not why:
        return t_out, end_words, ""
    # ROOM FOR THE FADE FIRST (31 Dec 2026): "in the Amway business." stood, but the next word came so soon that the fade-out
    # swallowed "business" and the finished clip was refused. An ending with quiet after it is taken before one without.
    order = [j for j in range(k + 1, len(ws) - 1) if ws[j][1] <= t_out + reach] + list(range(k - 1, 8, -1))
    good = [j for j in order if stands(ws, j, lv, t0, ends)]
    for j in [j for j in good if ws[j + 1][0] - ws[j][1] >= ROOM] + good:
        named = " ".join(w[2] for w in ws[max(0, j - 3):j + 1])
        return kt_payoff._clear_fade(round(ws[j][1] + .15, 2), ws[j][1], ws[j + 1][0]), named, f"{why} - {'runs on' if j > k else 'ends earlier, on'} '{named}'"
    return None, None, why


def short_window(src, t_in, t_out, win=None, lo=25.0, hi=57.5):
    """(start, end, closing words) of a cut under a minute that ends on a finished sentence, or None (Yaren, 1 Jan 2027).

    The YouTube short and the story ended on the longest PAUSE and nobody asked whether he had finished: "So I would
    encourage" faded out mid-sentence. From the clip's own opening first, the latest finished sentence that fits; then
    the same inside the pause-made window `win`."""
    import kt_payoff
    for a in [t_in] + ([win[0]] if win and win[0] > t_in + .5 else []):
        top = min(a + hi, t_out - .3)
        if top - a < lo:
            continue
        t0, t1 = a + lo - 8.0, min(top + 8.0, t_out + 6.0)
        ws = [w for w in kt_payoff.heard_words(src, t0, t1) if re.search(r"\w", w[2])]
        x = sound(src, t0, t1)
        if len(ws) < 12 or len(x) < 16000:
            continue
        lv = levels(x, 16000)
        ends = [(e, kt_payoff.word_key(t.split()[-1])) for _a, e, t in kt_payoff.sentences(src, max(0.0, t0 - 15), t1) if STOP.search(t)]
        # a cut never ends on a question ("How can you have both?") or a comma ("prostrate yourself before them,"): 1 Jan 2027
        good = [j for j in range(9, len(ws) - 1) if a + lo <= ws[j][1] <= top and ws[j][2].rstrip("\"'\u201d\u2019)")[-1:] not in ("?", ",")
                and stands(ws, j, lv, t0, ends)]
        for j in [j for j in good[::-1] if ws[j + 1][0] - ws[j][1] >= ROOM] + good[::-1]:
            end = kt_payoff._clear_fade(round(ws[j][1] + .15, 2), ws[j][1], ws[j + 1][0])
            return round(a, 2), round(end, 2), " ".join(w[2] for w in ws[max(0, j - 7):j + 1])
    return None
