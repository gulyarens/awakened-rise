#!/usr/bin/env python3
"""New YouTube shorts and stories for clips that are WAITING, cut from the finished clip itself (Yaren, 1 Jan 2027: every
clip finishes his sentence and fades out). Judges what is there; recuts only what does not end on a finished sentence.
    python factory/recut_shorts.py <shard> <of> ["NAME PART|NAME PART"]      files land in /tmp/recut; nothing is uploaded here"""
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); K = os.path.expanduser("~/Kamay"); sys.path.insert(0, K)
import kt_ending, kt_payoff, kt_render as R  # noqa: E402
n, of, part = int(sys.argv[1]), int(sys.argv[2]), (sys.argv[3] if len(sys.argv) > 3 else "")
man = json.load(open(os.path.join(HERE, "..", "state", "manifest.json")))["clips"]
wait = [c for c in man if not c.get("done") and any(x in c["file"] for x in part.split("|"))][n::of]
os.makedirs("/tmp/in", exist_ok=True); os.makedirs("/tmp/recut", exist_ok=True)
get = lambda f: subprocess.run(["gh", "release", "download", "media", "-p", f, "-D", "/tmp/in", "--clobber"], capture_output=True).returncode == 0


def finished(short, full, dur):
    """Does the cut that exists end on a finished sentence? Its last words are looked up in the full clip, where the next words are known."""
    d = R.duration_of(short)
    tail = [w for w in kt_payoff.heard_words(short, d - 9, d) if re.search(r"\w", w[2])]
    want = [kt_payoff.word_key(w[2]) for w in tail][-4:]
    ws = [w for w in kt_payoff.heard_words(full, 0, dur) if re.search(r"\w", w[2])]
    keys = [kt_payoff.word_key(w[2]) for w in ws]
    at = [i + 3 for i in range(len(keys) - 3) if keys[i:i + 4] == want]
    said = " ".join(w[2] for w in tail[-7:])
    if len(want) < 4 or not at:
        return None, said
    j = at[-1]
    if j + 1 >= len(ws):
        return True, said                      # it ends where the clip itself ends, and that ending was checked
    t0 = max(0.0, ws[j][1] - 12); t1 = min(dur, ws[j][1] + 8)
    near = [w for w in kt_payoff.heard_words(full, t0, t1) if re.search(r"\w", w[2])]
    k = [i for i, w in enumerate(near) if kt_payoff.word_key(w[2]) == want[-1] and abs(w[1] - ws[j][1]) < 1.2]
    if not k:
        return None, said
    ends = [(e, kt_payoff.word_key(t.split()[-1])) for _a, e, t in kt_payoff.sentences(full, max(0.0, t0 - 15), t1) if kt_ending.STOP.search(t)]
    return kt_ending.judge(near, k[-1], kt_ending.levels(kt_ending.sound(full, t0, t1), 16000), off=t0, closed=kt_ending.shut(near, k[-1], ends)) == "", said


for c in wait:
    stem = c["file"].replace("/", "--")[:-4]; full = f"/tmp/in/{stem}.mp4"; name = stem[:52]
    if not get(stem + ".mp4"):
        print(f"NO FILE   {name}"); continue
    dur = R.duration_of(full)
    if dur <= R.YT_MAX:
        print(f"SHORT     {name} {dur:.0f}s is its own short"); continue
    there = get(stem + "__yt59.mp4")
    ok, said = finished(f"/tmp/in/{stem}__yt59.mp4", full, dur) if there else (False, "no short at all")
    if ok and not part:                        # clips named by hand have been read: they are cut again whatever this says
        print(f"GOOD      {name} | ...{said}", flush=True)
    else:
        w = kt_ending.short_window(full, 0.0, dur)
        if not w:
            print(f"NO CUT    {name} | now ...{said}", flush=True)
        else:
            out = f"/tmp/recut/{stem}__yt59.mp4"; e = w[1]; f = R.FADE_OUT
            subprocess.run([R.FFMPEG, "-y", "-loglevel", "error", "-t", f"{e:.2f}", "-i", full, "-vf", f"fade=t=out:st={e - f:.2f}:d={f}",
                            "-af", f"afade=t=out:st={e - f:.2f}:d={f}", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-maxrate", "12000k",
                            "-bufsize", "24000k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
            heard = " ".join(x[2] for x in kt_payoff.heard_words(out, e - 7, e)); last = kt_payoff.word_key(w[2].split()[-1])
            right = last in [kt_payoff.word_key(x) for x in heard.split()[-2:]] and R.duration_of(out) < 59
            if not right:
                os.remove(out)
            print(f"{'RECUT' if right else 'REFUSED':9} {name} | was ...{said} | now {e:.1f}s ...{w[2]} | heard ...{' '.join(heard.split()[-5:])}", flush=True)
    st = R.make_story(full)
    if st:
        os.replace(st, f"/tmp/recut/{stem}__story.mp4")
