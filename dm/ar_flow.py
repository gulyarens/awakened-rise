#!/usr/bin/env python3
"""AWAKENED RISE: comment TRAINING or COURSE -> a DM with tap buttons and picture cards, on Instagram and
Facebook. 28 Dec 2026, Yaren: style B until the end of 2026, style A from January 1. Words, links and dates live in
my_brand/dm_flow.json. Based on Kamay's button flow (kt-machine dm/flow.py).

  comment with the word -> DM 1 with a button (+ a short public reply)
  a tap, or a typed yes  -> the gift cards, then the next offer with its buttons
  no answer to the cards -> at most 2 gentle follow-ups, inside Instagram's 24 hours; none once a real talk starts

The repository is public, so state/ar_flow.json holds no names, texts or Instagram ids: only keyed hashes.
    python3 dm/ar_flow.py            one pass
    python3 dm/ar_flow.py --loop N   keep looking for N seconds (the workflow ar_dms.yml)"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "my_brand", "dm_flow.json")
STATE = os.path.join(ROOT, "state", os.environ.get("DM_STATE") or "ar_flow.json")      # one record per page
G = "https://graph.facebook.com/v21.0"
WEEK, DAY = timedelta(days=7), timedelta(hours=23, minutes=30)
YES = re.compile(r"^\W*(yes+|yeah|yep|yup|ya|ok(ay)?|sure|ready|send( it)?|please|both|unlock|show me)\b", re.I)
POLITE = re.compile(r"\b(want|send|please|pls|need|like|interested|get|give|where|link)\b", re.I)


class Limit(Exception):
    pass


def settings(c, plat):
    """(mode, live_since) for one platform: each is switched on by itself."""
    if plat == "facebook":
        return c.get("facebook_mode", "off"), c.get("facebook_live_since")
    return c.get("mode", "off"), c.get("live_since")


def now():
    return datetime.now(timezone.utc)


def today():
    return now().astimezone(ZoneInfo("America/Chicago")).strftime("%Y-%m-%d")


def cfg():
    return json.load(open(CONFIG))


def key(s):
    """A one-way code for an id: the public state file never shows who wrote."""
    secret = os.environ["FACTORY_KEY"]
    return hmac.new(secret.encode(), str(s).encode(), hashlib.sha256).hexdigest()[:20]


def load():
    try:
        d = json.load(open(STATE))
    except FileNotFoundError:
        d = {}                       # a broken file raises instead: starting empty could message people twice
    for k in ("comments", "people", "answered", "counts"):
        d.setdefault(k, {})
    d.setdefault("errors", [])
    return d


def save(d):
    cut = (now() - timedelta(days=30)).isoformat()
    d["comments"] = {k: v for k, v in d["comments"].items() if v["at"] >= cut}
    d["people"] = {k: v for k, v in d["people"].items() if v["at"] >= cut}
    d["answered"] = {k: v for k, v in d["answered"].items() if v >= cut}
    d["errors"] = d["errors"][-20:]
    with open(STATE + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def safe(e):
    s = re.sub(r"(access_token=)[^&\s'\"\\]+", r"\1REDACTED", str(e))
    return re.sub(r"\d{9,}", "[id]", s)[:220]


def err(d, what, e):
    print(f"{what}: {safe(e)}")
    hour = (now() - timedelta(hours=1)).isoformat()[:19]
    if not any(x["what"] == what and x["error"] == safe(e) and x["at"] > hour for x in d["errors"]):
        d["errors"].append({"at": now().isoformat()[:19], "what": what, "error": safe(e)})   # once an hour, not every pass


def count(d, what):
    c = d["counts"].setdefault(today(), {})
    c[what] = c.get(what, 0) + 1


def call(method, path, body=None, **params):
    params["access_token"] = os.environ["FB_ACCESS_TOKEN"]
    r = requests.request(method, f"{G}/{path}", params=params, json=body, timeout=25)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"Meta answered {r.status_code}")
    if "error" in j:
        e = j["error"]
        if e.get("code") in (4, 17, 32, 613, 80002, 80006) or "rate limit" in str(e.get("message", "")).lower():
            raise Limit(e.get("message", "limit"))
        raise RuntimeError(e.get("message", "refused"))
    return j


def send(recipient, message):
    return call("POST", f"{os.environ['FB_PAGE_ID']}/messages", {"recipient": recipient, "message": message})


# ---- what the messages look like -------------------------------------------------------------

def start_step(c):
    return [s for s in c["styles"] if s["from"] <= today()][-1]["start"]


def live_cards(step):
    return [k for k in step.get("cards", []) if not k.get("until") or today() <= k["until"]]


def offer(c, name):
    s = c["steps"][name]
    return {"attachment": {"type": "template", "payload": {"template_type": "button", "text": s["offer"], "buttons": [
        {"type": "postback", "title": b["title"], "payload": "ARFLOW_" + b["goto"]} for b in s["buttons"]]}}}


def offer_chips(c, name):
    s = c["steps"][name]
    return {"text": s["offer"], "quick_replies": [
        {"content_type": "text", "title": b["title"], "payload": "ARFLOW_" + b["goto"]} for b in s["buttons"]]}


def cards(step, plat="instagram"):
    # Messenger cuts pictures wide unless asked for square; Instagram shows square by itself
    square = {"image_aspect_ratio": "square"} if plat == "facebook" else {}
    return {"attachment": {"type": "template", "payload": {"template_type": "generic", **square, "elements": [
        {"title": k["title"], "subtitle": k["subtitle"], "image_url": k["image"],
         "buttons": [{"type": "web_url", "url": k["url"], "title": k["button"]}]} for k in live_cards(step)]}}}


def send_offer(c, to, name, d):
    try:
        return send(to, offer(c, name))
    except Limit:
        raise
    except (requests.Timeout, requests.ConnectionError):
        raise                        # it may have arrived: a second version could be a duplicate
    except RuntimeError as e:
        err(d, f"button message {name}", e)
        return send(to, offer_chips(c, name))


# ---- comments --------------------------------------------------------------------------------

def asks(text, words):
    """The word on its own, with up to 2 others, or in a short request. 'Of course' is never a request."""
    t = re.sub(r"@[\w.]+", " ", text or "")
    t = re.sub(r"\bof\s+course\b", " ", t, flags=re.I)
    toks = re.findall(r"[A-Za-z0-9']+", t)
    ups = [w.upper() for w in toks]
    hit = any(re.fullmatch("".join(re.escape(ch) + "+" for ch in w.upper()) + "S?", u) for w in words for u in ups)
    return hit and (len(toks) <= 3 or (len(toks) <= 12 and bool(POLITE.search(t))))


def facebook_comments(counts):
    """New comments on the newest 50 Facebook posts and reels: one call, more only for a busy post."""
    page = os.environ["FB_PAGE_ID"]
    f = "id,message,created_time"
    posts = call("GET", f"{page}/published_posts", limit=50, fields="id,comments.limit(25).filter(stream)"
                 ".order(reverse_chronological).summary(total_count){" + f + "}")["data"]
    for m in posts:
        cs = m.get("comments") or {}
        n = (cs.get("summary") or {}).get("total_count", 0)
        if not n or counts.get(m["id"]) == n:
            continue
        got = {x["id"]: x for x in cs.get("data", [])}
        after = {}
        for _ in range(10 if n > len(got) else 0):
            j = call("GET", f"{m['id']}/comments", limit=100, filter="stream", order="reverse_chronological", fields=f, **after)
            got.update({x["id"]: x for x in j.get("data", [])})
            cur = ((j.get("paging") or {}).get("cursors") or {}).get("after")
            if not cur or not (j.get("paging") or {}).get("next"):
                break
            after = {"after": cur}
        yield m["id"], n, [{"id": x["id"], "text": x.get("message"), "timestamp": x["created_time"]} for x in got.values()]


def author(x):
    """Facebook names the writer only for some comments; without a name the comment is still answered."""
    try:
        return call("GET", x["id"], fields="from").get("from")
    except Limit:
        raise
    except Exception:
        return None


def comments(counts):
    """New comments on the newest 100 posts. A post is read only when its comment count moved."""
    media = call("GET", f"{os.environ['IG_USER_ID']}/media", fields="id,comments_count,timestamp", limit=100)["data"]
    for m in media:
        n = m.get("comments_count") or 0
        if not n or counts.get(m["id"]) == n:
            continue
        got = {}
        # ordered_comments first: on 28 Dec 2026 the plain list gave 0 of 2 comments and this one gave both
        for edge in ("ordered_comments", "comments"):
            after = {}
            for _ in range(20):
                try:
                    j = call("GET", f"{m['id']}/{edge}", limit=50, fields="id,text,timestamp,username,from{id}", **after)
                except RuntimeError:
                    if edge == "comments":
                        raise
                    break
                for x in j.get("data", []):
                    got.setdefault(x["id"], x)
                cur = ((j.get("paging") or {}).get("cursors") or {}).get("after")
                if not cur or not (j.get("paging") or {}).get("next"):
                    break
                after = {"after": cur}
        yield m["id"], n, list(got.values())


def when(t):
    return datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def public_reply(cid, text, d, plat="instagram"):
    try:
        call("POST", f"{cid}/{'comments' if plat == 'facebook' else 'replies'}", message=text)
    except Exception as e:
        err(d, "public reply", e)


def fb_help(c, line):
    """30 Dec 2026, Yaren: people miss the Messenger message, so the Facebook reply also says where to find it."""
    return "\n\n".join(x for x in (line, c.get("facebook_find_it")) if x)


def comment_pass(c, d, counts, plat="instagram"):
    mode, since = settings(c, plat)
    fb = plat == "facebook"
    words = [c["test_keyword"]] if mode == "test" else c["keywords"] + [c["test_keyword"]]
    for mid, n, items in (facebook_comments(counts) if fb else comments(counts)):
        clean = True
        for x in items:
            k = key(x["id"])
            if k in d["comments"] or not asks(x.get("text"), words):
                continue
            if now() - when(x["timestamp"]) > WEEK or (since and mode == "live" and x["timestamp"][:19] < since):
                continue                 # older than the switch: Meta's own rule already answered it
            if fb:
                x["from"] = author(x) or {}
                x["username"] = x["from"].get("id")
            if (x.get("from") or {}).get("id") in (os.environ["IG_USER_ID"], os.environ["FB_PAGE_ID"]):
                continue
            name = key("@" + (x.get("username") or x["id"]))
            recent = [v for v in d["comments"].values() if v.get("who") == name and v.get("sent")
                      and v["at"] >= (now() - WEEK).isoformat()]
            if recent and not asks(x.get("text"), [c["test_keyword"]]):
                d["comments"][k] = {"at": now().isoformat(), "who": name, "again": True}
                save(d)
                public_reply(x["id"], fb_help(c, c["facebook_already_reply"]) if fb else c["already_reply"], d, plat)
                continue
            rec = {"at": now().isoformat(), "who": name}
            d["comments"][k] = rec       # written before the send: a crash can never message twice
            tries = d.setdefault("tries", {})
            save(d)
            step = start_step(c)
            try:
                j = send_offer(c, {"comment_id": x["id"]}, step, d)
            except Limit:
                d["comments"].pop(k)
                save(d)
                raise
            except (requests.Timeout, requests.ConnectionError) as e:
                err(d, "DM 1 (unsure if it arrived, not repeated)", e)
                continue
            except RuntimeError as e:
                err(d, "DM 1", e)
                tries[k] = tries.get(k, 0) + 1
                if "already" not in str(e).lower() and tries[k] < 3:
                    d["comments"].pop(k)
                    clean = False
                save(d)
                continue
            rec["sent"] = True
            if j.get("recipient_id"):
                d["people"][key(j["recipient_id"])] = {"at": now().isoformat(), "open": step, "style": step[0], "got": []}
            count(d, "dm 1")
            save(d)
            lines = c["facebook_public_replies" if fb else "public_replies"]
            line = lines[int(k, 16) % len(lines)]
            public_reply(x["id"], fb_help(c, line) if fb else line, d, plat)
        if clean:
            counts[mid] = n


# ---- taps, typed yes, follow-ups ---------------------------------------------------------------

def wanted(c, text, person):
    """The step their message asks for: a button's own words, or a typed yes to the open offer."""
    t = (text or "").strip()
    for s in c["steps"].values():
        for b in s.get("buttons", []):
            if b["title"].lower() == t.lower():
                return b["goto"]
    if person.get("open") and len(re.findall(r"\w+", t)) <= 5 and (YES.match(t) or t in ("👍", "🙏", "❤️", "🤍", "✅")):
        return c["steps"][person["open"]]["buttons"][0]["goto"]
    if asks(t, c["keywords"] + [c["test_keyword"]]):
        return start_step(c)         # "can't find it? send me the same word": the gifts again (only people we already wrote to)
    return None


def deliver(c, rid, name, person, d, plat="instagram"):
    step, to = c["steps"][name], {"id": rid}
    if step.get("intro"):
        send(to, {"text": step["intro"]})
    if live_cards(step):
        try:
            send(to, cards(step, plat))
        except (Limit, requests.Timeout, requests.ConnectionError):
            raise
        except RuntimeError as e:
            err(d, f"cards {name}", e)
            send(to, {"text": "\n\n".join(f"{k['title']}: {k['url']}" for k in live_cards(step))})
    # from here the gift is with them: a later hiccup must not send it again
    try:
        if step.get("after"):
            send(to, {"text": step["after"]})
        if step.get("next") and step["next"] not in person["got"]:
            send_offer(c, to, step["next"], d)
            person["open"] = step["next"]
        elif person.get("open") == name:
            person["open"] = None
    except Exception as e:
        err(d, f"after {name}", e)
    person["got"] = sorted(set(person["got"] + [name]))
    person["at"] = now().isoformat()
    count(d, f"tap {name}")


def follow_up(c, rid, person, d):
    steps = c["followups"].get(person.get("style"), [])
    n = person.get("fu", 0)
    if not person["got"] or n >= len(steps):
        return
    age = now() - datetime.fromisoformat(person["at"])
    st = steps[n]
    if age >= DAY or age < timedelta(hours=st["after_hours"]):
        return
    person["fu"] = n + 1
    save(d)                              # once each, even if Instagram refuses it
    if st.get("until") and today() > st["until"]:
        return
    send({"id": rid}, {"text": st["text"]})
    count(d, f"follow-up {n + 1}")


def our_words(c):
    out = {""}
    for s in c["steps"].values():
        out |= {s.get(k) for k in ("offer", "intro", "after") if s.get(k)}
    return out | {f["text"] for fs in c["followups"].values() for f in fs}


def inbox_pass(c, d, plat="instagram"):
    me = {os.environ["FB_PAGE_ID"], os.environ["IG_USER_ID"]}
    j = call("GET", f"{os.environ['FB_PAGE_ID']}/conversations", platform="messenger" if plat == "facebook" else plat, limit=25,
             fields="updated_time,messages.limit(12){id,message,from{id},created_time}")
    ours = our_words(c)
    for cv in j.get("data", []):
        if now() - when(cv["updated_time"]) > DAY:
            continue
        msgs = (cv.get("messages") or {}).get("data", [])          # newest first
        theirs = [m for m in msgs if (m.get("from") or {}).get("id") not in me]
        if not theirs:
            continue
        rid = theirs[0]["from"]["id"]
        person = d["people"].get(key(rid))
        if not person:
            continue                     # an ordinary conversation: never touched
        try:
            newest = msgs[0]
            if newest is theirs[0] and key(newest["id"]) not in d["answered"]:
                goto = wanted(c, newest.get("message"), person)
                if goto:
                    d["answered"][key(newest["id"])] = now().isoformat()
                    save(d)
                    try:
                        deliver(c, rid, goto, person, d, plat)
                    except (Limit, RuntimeError):
                        tr = d.setdefault("tries", {})
                        tk = key(newest["id"])
                        tr[tk] = tr.get(tk, 0) + 1
                        if tr[tk] < 3:
                            d["answered"].pop(tk)
                        raise
                    save(d)
            elif newest is not theirs[0]:
                # only while nobody is really talking: their last words were a tap or a yes, and all ours were automatic
                since = msgs[:msgs.index(theirs[0])]
                if key(theirs[0]["id"]) in d["answered"] and all((m.get("message") or "") in ours for m in since):
                    follow_up(c, rid, person, d)
                    save(d)
        except Limit:
            raise
        except Exception as e:
            err(d, "conversation", e)
            save(d)


def push():
    """Save the record to GitHub: only this file, and only when it changed."""
    g = lambda *a: subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
    g("add", os.path.relpath(STATE, ROOT))
    if g("diff", "--staged", "--quiet").returncode:
        g("commit", "-q", "-m", "dm cards: state")
    for i in range(4):
        if g("pull", "-q", "--rebase", "--autostash").returncode == 0:
            if g("push", "-q").returncode == 0:
                return True
        else:
            g("rebase", "--abort")
        time.sleep(2 + i * 2)
    print("::warning::record not saved to GitHub yet - next try in a minute")
    return False


def hot(d):
    cut = (now() - timedelta(minutes=10)).isoformat()
    return any(v["at"] >= cut for v in d["people"].values())


def on(c):
    return [p for p in ("instagram", "facebook") if settings(c, p)[0] in ("test", "live")]


def one(counts):
    """One look at each platform that is on. Trouble on one never stops the other."""
    c, d, limit = cfg(), load(), None
    for plat in on(c):
        for step in (lambda: comment_pass(c, d, counts, plat), lambda: inbox_pass(c, d, plat)):
            try:
                step()
            except Limit as e:
                limit = e
                break
            except Exception as e:
                err(d, plat, e)
    if on(c):
        save(d)
    if limit:
        raise limit
    return d, c


def loop(seconds):
    end, counts, last_push, seen = time.time() + seconds, {}, 0.0, None
    while time.time() < end:
        wait = 12
        try:
            d, c = one(counts)
            wait = 60 if not on(c) else 4 if hot(d) else 12
        except Limit as e:
            print("Meta asks to slow down:", safe(e))
            wait = 300
        except Exception as e:
            print("pass failed:", safe(e))
            wait = 30
        body = open(STATE).read() if os.path.exists(STATE) else ""
        # a change goes to GitHub at once; every 5 min the newest settings are fetched
        if body != seen or time.time() - last_push > 300:
            if push():
                seen, last_push = open(STATE).read() if os.path.exists(STATE) else "", time.time()
        time.sleep(max(0, min(wait, end - time.time())))
    push()


if __name__ == "__main__":
    if "--loop" in sys.argv:
        loop(int(sys.argv[sys.argv.index("--loop") + 1]))
    else:
        one({})
