#!/usr/bin/env python3
"""NEW-STYLE CLIPS EVERY DAY (1 Jan 2027, Yaren: "it can do every clip this style every single day").
Waiting for fresh plans gave 1 good new-style clip in 11. The Awakened Rise always has ~45 finished clips waiting that passed every gate: this
remakes some of them in the new look for the second page. The clip then MOVES there: it never posts on both pages.

    python factory/new_look.py pick N ["NAME PART|NAME PART"]     the clips to remake, as the workflow's matrix
    SYNC_SCAN=1 ... make                                            only what needs no AI: a guest in the way, a finished ending (the workflow's "scan")
    python factory/new_look.py make BRAND/file.mp4                 one clip, every gate again; files and result.json in /tmp/look
    python factory/new_look.py move DIR                            upload what passed and move it in the queue (the workflow: new_look.yml)"""
import glob, json, os, re, shutil, subprocess, sys, time
from datetime import datetime, timedelta
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); K = os.path.expanduser("~/Kamay")
MAN, TRIED = os.path.join(ROOT, "state", "manifest.json"), os.path.join(ROOT, "state", "new_look_tried.json")
REPO = os.environ.get("GITHUB_REPOSITORY", "gulyarens/awakened-rise")
sh = lambda *a, **k: subprocess.run(a, capture_output=True, text=True, **k)
# a headline that stops here says nothing by itself
OPEN_END = set("the your of to a an every and for in on with is are that can so will would could be was you if but or as at by from it do don't "
               "they he she we i my his her our their this these those who which when where what then because have has not".split())


def load(p, empty):
    try:
        return json.load(open(p))
    except FileNotFoundError:
        return empty


def strong(hook):
    w = re.sub(r"[^a-z0-9'$ ]", "", hook.lower().replace("\u2019", "'")).split()
    return 5 <= len(w) <= 11 and (w[-1] not in OPEN_END or w[-1] == "do" and len(w) >= 6) and not re.search(r"\b(in order|so that|such as|because of)$", " ".join(w))


def source(file):
    """(episode, in, out, clip) as the factory built it."""
    brand, name = file.split("/"); m = re.match(r"^\d+_(?:\d+_)?(.+?)_\d+s\.mp4$", name)
    for v in json.load(open(os.path.join(HERE, "kt_series.json"))).values():
        for c in v["clips"]:
            if m and v["brand"] == brand and c["slug"] == m[1]:
                return v["source"][:-4], float(c["in"]), float(c["out"]), c
    return None


def pick(n, part=""):
    import two_pages
    first, new = two_pages.waiting(); stock = int(two_pages.cfg().get("stock", 14))
    if not part:
        n = min(n, stock - new, first - two_pages.HEALTHY)          # the first page is never run down for the second
    soon = (datetime.now() + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M"); tried = load(TRIED, {}); out, seen = [], set()
    clips = [c for c in json.load(open(MAN))["clips"] if not c.get("done") and not c.get("posted_at") and not c.get("posting")
             and not two_pages.second(c["file"]) and not c["file"].startswith("AR_") and (c.get("scheduled_at") or "9") > soon]
    for c in sorted(sorted(clips, key=lambda c: c.get("scheduled_at") or "9", reverse=True), key=lambda c: not tried.get(c["file"], {}).get("ready")):
        s = source(c["file"])
        if len(out) >= n or not s:
            continue
        if part:
            if any(x in c["file"] for x in part.split("|")):
                out.append(c["file"])
        elif strong(c.get("hook") or "") and tried.get(c["file"], {}).get("tries", 0) < 1 and s[2] - s[1] <= 100 and s[0] not in seen:
            out.append(c["file"]); seen.add(s[0])                   # one clip an episode a run: the page shows different days
    return out


def make(file):
    os.makedirs("/tmp/look", exist_ok=True); res = {"file": file, "ok": False, "files": []}
    save = lambda: json.dump(res, open("/tmp/look/result.json", "w"), indent=1, ensure_ascii=False)
    save()
    vid, a, b, c = source(file); brand, name = file.split("/"); d = f"/tmp/looked/{brand}"; os.makedirs(d, exist_ok=True); mp4 = os.path.join(d, name)
    if sh("gh", "release", "download", "media", "-R", REPO, "-p", file.replace("/", "--"), "-O", mp4, "--clobber").returncode:
        raise SystemExit("the finished clip is not in the release")
    sys.path[:0] = [K]; sys.path.append(HERE)
    from transcribe import fetch_source
    src = fetch_source(vid); print("episode here", flush=True)
    srt = os.path.join(K, "transcripts", f"{vid}.srt")
    if not os.path.exists(srt) and not sh("gh", "release", "download", "sources", "-R", REPO, "-p", f"{vid}.srt.enc", "-D", "/tmp", "--clobber").returncode:
        os.makedirs(os.path.dirname(srt), exist_ok=True)
        for k in ("TRANSCRIPT_KEY", "FACTORY_KEY"):
            if sh("openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-pass", f"env:{k}", "-in", f"/tmp/{vid}.srt.enc", "-out", srt).returncode == 0:
                break
    import style_auto                                               # takes this folder off the path: nothing of ours is imported after it
    import kt_payoff, kt_render as R
    dur = R.duration_of(mp4); said = [w[2].strip() for w in kt_payoff.heard_words(mp4, max(0, dur - 9), dur) if re.search(r"\w", w[2])]
    end = " ".join(said[-5:]); print(f"the finished clip ends on: {end}", flush=True)
    if abs(dur - (b - a)) > .7:                                       # the renderer let him finish later than the plan said
        print(f"the finished clip runs {dur:.1f} s, the plan {b - a:.1f} s: its own length counts", flush=True); c = dict(c, out=round(a + dur, 2))
    # THE CLIP OPENS ON ITS HEADLINE (2 Jan 2027, "number one thing": it opened on "and everyone thing is, John", 6 s before the line on the picture)
    n = lambda w: re.sub(r"[^a-z0-9$]", "", w.lower()); first = [w for w in kt_payoff.heard_words(mp4, 0, 16) if re.search(r"\w", w[2])]
    hook = [n(w) for w in " ".join(c["hook"]).split()][:4]; at = None
    for i in range(1, len(first) - 3):
        if [n(w[2]) for w in first[i:i + 4]] == hook and first[i][0] <= 12 and re.search(r"[.!?][\"']*$", first[i - 1][2].strip()) and dur - first[i][0] >= 25:
            at = first[i][0]; break
    if at and [n(w[2]) for w in first[:4]] != hook:
        c = dict(c, **{"in": round(a + max(first[i - 1][1], at - .12), 2)}); print(f"opens on its headline, {at:.1f} s later", flush=True)
    elif first and n(first[0][2]) in ("and", "but", "or", "because", "which", "that", "than"):
        print("opens in the middle of a sentence:", " ".join(w[2].strip() for w in first[:7]), flush=True); said = []
    res["ok"] = bool(said) and style_auto.upgrade(mp4, src, dict(c, end_words=end), "look_" + re.sub(r"\W", "_", name[:-4]), youtube=False)
    for f in glob.glob(glob.escape(mp4[:-4]) + "*") if res["ok"] else []:
        shutil.copy(f, "/tmp/look"); res["files"].append(os.path.basename(f))
    why = style_auto.WHY[0]; res["ready"] = isinstance(why, style_auto.Ready); res["why"] = "" if res["ok"] else str(why or "opens in the middle of a sentence")[:160]
    res["again"] = not res["ok"] and not res["ready"] and bool(style_auto._AI.get("short"))        # the AI was out for today: the clip keeps its chance
    save(); print("MADE" if res["ok"] else "KEPT AS IT WAS", file)


def move(root):
    import two_pages
    good, tries, looks = [], [], {}
    for p in sorted(glob.glob(os.path.join(root, "*", "result.json"))):
        r = json.load(open(p)); tries.append(r["file"]); looks[r["file"]] = r; brand, name = r["file"].split("/"); new = f"{two_pages.prefix()}{brand}/{name}"
        ok = r["ok"]
        for f in r["files"] if ok else []:
            if f.endswith(".mp4"):
                asset = f"{two_pages.prefix()}{brand}--{f}"; shutil.copy(os.path.join(os.path.dirname(p), f), "/tmp/" + asset)
                up = sh("gh", "release", "upload", "media", "/tmp/" + asset, "--clobber", "-R", REPO)
                there = sh("curl", "-sIL", "-o", "/dev/null", "-w", "%{http_code}", f"https://github.com/{REPO}/releases/download/media/{asset}").stdout
                if up.returncode or there != "200":
                    ok = False; print("UPLOAD FAILED", asset, up.stderr[-160:])
        if ok:
            good.append((r["file"], new, os.path.getsize(os.path.join(os.path.dirname(p), name))))
    for i in range(8):                                              # the posting run writes the same file: always on top of the newest one
        sh("git", "fetch", "-q", "origin", "main", cwd=ROOT); sh("git", "reset", "-q", "--hard", "origin/main", cwd=ROOT)
        man, tried, n = json.load(open(MAN)), load(TRIED, {}), 0
        for f in tries:
            r = looks[f]; free = r.get("ready") or r.get("again")
            tried[f] = {"tries": 0 if r.get("ready") else tried.get(f, {}).get("tries", 0) + (0 if free else 1), "at": time.strftime("%Y-%m-%d"), "ok": f in [g[0] for g in good],
                        "ready": bool(r.get("ready") or r.get("again") and tried.get(f, {}).get("ready")), "why": r.get("why", "")}
        have = {c["file"] for c in man["clips"]}
        for old, new, size in good:
            c = next((x for x in man["clips"] if x["file"] == old), None)
            if not c or c.get("done") or c.get("posted_at") or c.get("posting") or new in have:
                print("left alone (already out):", old); continue
            man["clips"].append({"file": new, "caption": c["caption"], "hook": c.get("hook", ""), "bytes": size, "done": False, "status": {}})
            c["done"] = True; c["status"] = {"moved": "remade in the new style for the second page"}; n += 1
        json.dump(man, open(MAN, "w"), indent=1); json.dump(tried, open(TRIED, "w"), indent=1)
        sh("git", "add", "state", cwd=ROOT); sh("git", "commit", "-qm", f"new look: {n} clip(s) moved to the second page", cwd=ROOT)
        if sh("git", "push", "-q", "origin", "HEAD:main", cwd=ROOT).returncode == 0:
            print(f"{n} of {len(tries)} clip(s) moved to the second page"); return
        time.sleep(3 + 3 * i)
    raise SystemExit("the queue could not be saved: nothing was moved")


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "pick":
        fs = pick(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else ""); print(json.dumps([{"file": f, "n": i} for i, f in enumerate(fs)]))
    else:
        {"make": make, "move": move}[what](sys.argv[2])
