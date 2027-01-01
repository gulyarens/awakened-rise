#!/usr/bin/env python3
"""dm/ar_flow.py against a fake Instagram: nothing leaves the computer. Run: python3 dm/test_ar_flow.py"""
import copy
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.update(FB_PAGE_ID="PAGE", FB_ACCESS_TOKEN="tok", IG_USER_ID="IG", FACTORY_KEY="k")
import ar_flow as f

BASE = f.cfg()
CLOCK = [datetime(2026, 12, 29, 18, tzinfo=timezone.utc)]
f.now = lambda: CLOCK[0]
fmt = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S+0000")
W = {}


def reset(at, mode="live", **extra):
    CLOCK[0] = at
    f.STATE = os.path.join(tempfile.mkdtemp(), "ar_flow.json")
    c = copy.deepcopy(BASE)
    c.pop("live_since", None)
    c.pop("facebook_live_since", None)
    c.update({"mode": mode, "facebook_mode": "off", **extra})
    f.cfg = lambda: c
    W.clear()
    W.update(comments=[], msgs={}, sent=[], public=[], refuse=None, n=0)


def comment(text, user="ann", age=timedelta(minutes=1)):
    W["n"] += 1
    W["comments"].append({"id": f"c{W['n']}", "text": text, "username": user, "from": {"id": "u_" + user}, "timestamp": fmt(CLOCK[0] - age)})


def says(user, text):
    W["n"] += 1
    W["msgs"].setdefault("u_" + user, []).insert(0, {"id": f"m{W['n']}", "message": text, "from": {"id": "u_" + user}, "created_time": fmt(CLOCK[0])})


def fake(method, path, body=None, **p):
    if W.get("fb"):
        if path.startswith("IG/") or p.get("platform") == "instagram":
            raise AssertionError("Instagram is off here")
        if path == "PAGE/published_posts":
            cs = [{"id": c["id"], "message": c["text"], "created_time": c["timestamp"]} for c in reversed(W["comments"])]
            return {"data": [{"id": "F1", "comments": {"data": cs[:25], "summary": {"total_count": len(cs)}}}]}
        if path == "F1/comments":
            return {"data": [{"id": c["id"], "message": c["text"], "created_time": c["timestamp"]} for c in W["comments"]]}
        if p.get("fields") == "from":
            c = next(c for c in W["comments"] if c["id"] == path)
            if c["username"].startswith("hidden"):
                raise RuntimeError("no name")
            return {"id": path, "from": c["from"]}
        if path.endswith("/comments") and method == "POST":
            W["public"].append(p["message"])
            return {"id": "r"}
    if path == "IG/media":
        return {"data": [{"id": "P1", "comments_count": len(W["comments"]), "timestamp": fmt(CLOCK[0])}]}
    if path == "P1/ordered_comments":
        return {"data": copy.deepcopy(W["comments"])}
    if path == "P1/comments":
        return {"data": []}
    if path == "PAGE/conversations":
        return {"data": [{"updated_time": m[0]["created_time"], "messages": {"data": m[:12]}} for m in W["msgs"].values() if m]}
    if path.endswith("/replies"):
        W["public"].append(p["message"])
        return {"id": "r"}
    assert path == "PAGE/messages", path
    if W["refuse"] and W["refuse"](body):
        raise W["refuse_with"]
    to = body["recipient"]
    rid = to.get("id") or next(c["from"]["id"] for c in W["comments"] if c["id"] == to["comment_id"])
    pl = body["message"].get("attachment", {}).get("payload", {})
    W["sent"].append((rid, body["message"]))
    W["n"] += 1
    W["msgs"].setdefault(rid, []).insert(0, {"id": f"m{W['n']}", "message": body["message"].get("text") or pl.get("text", ""), "from": {"id": "IG"}, "created_time": fmt(CLOCK[0])})
    return {"recipient_id": rid, "message_id": "x"}


f.call = fake
COUNTS = {}


def go(times=1):
    for _ in range(times):
        f.one(COUNTS)


def kinds():
    out = []
    for _, m in W["sent"]:
        pl = m.get("attachment", {}).get("payload", {})
        out.append([e["title"] for e in pl["elements"]] if "elements" in pl else (pl.get("text") or m["text"])[:18])
    return out


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        print("     ", kinds(), W["public"], f.load()["errors"])
        sys.exit(1)


D29, J1 = datetime(2026, 12, 29, 18, tzinfo=timezone.utc), datetime(2027, 1, 1, 18, tzinfo=timezone.utc)
H = lambda h: timedelta(hours=h)

# which comments count
words = BASE["keywords"]
for t in ["TRAINING", "course", "Course 🙏", "training please", "@theawakenedrise COURSE", "traininggg", "I would like the course please", "Courses"]:
    assert f.asks(t, words), t
for t in ["of course", "Of course!", "discourse", "money", "", None, "I took a course once and it changed how my family lives", "of course I agree"]:
    assert not f.asks(t, words), t
print("ok   the words: asks count, 'of course' does not")

# limits Instagram sets on text lengths, and only Yaren's own link code
for s in BASE["steps"].values():
    assert len(s.get("offer", "")) <= 640 and len(s.get("buttons", [])) <= 3
    assert all(len(b["title"]) <= 20 and b["goto"] in BASE["steps"] for b in s.get("buttons", []))
    for k in s["cards"]:
        assert len(k["title"]) <= 80 and len(k["subtitle"]) <= 80 and len(k["button"]) <= 20 and k["url"].endswith("?ref=jeq84t"), k
        assert os.path.exists(os.path.join(f.ROOT, "docs", "dm", k["image"].rsplit("/", 1)[1])), k["image"]
print("ok   lengths, pictures and link code")

reset(D29); COUNTS.clear(); comment("Training"); go(3)
check("Instagram replies stay short", all("Spam" not in p for p in W["public"]))
check("B: one DM and one public reply, never repeated", len(W["sent"]) == 1 and len(W["public"]) == 1 and kinds()[0].startswith("You're in"))
says("ann", "Unlock both"); go(3)
check("B: tap gives both cards, then the mentoring offer", len(W["sent"]) == 3 and len(kinds()[1]) == 2 and kinds()[2].startswith("Want Kevin"))
says("ann", "Yes, mentor me"); go(2)
check("B: mentoring card", len(W["sent"]) == 4 and kinds()[3] == ["Get mentored by Kevin Trudeau"])
says("ann", "See other options"); go(2)
check("B: other options", len(W["sent"]) == 6 and len(kinds()[5]) == 2)
CLOCK[0] += H(4); go(3)
check("first follow-up once", len(W["sent"]) == 7 and kinds()[6].startswith("Did you get a chan"))
CLOCK[0] += H(17); go(3)
check("no second follow-up (Yaren, 1 Jan 2027: one is enough)", len(W["sent"]) == 7 and all(len(x) <= 1 for x in BASE["followups"].values()))
CLOCK[0] += H(30); go(2)
check("then silence", len(W["sent"]) == 7)
comment("course"); go(2)
check("same person again: no second DM, a public pointer", len(W["sent"]) == 7 and W["public"][-1] == BASE["already_reply"])
raw = open(f.STATE).read()
check("the public record holds no ids, names or texts", not any(x in raw for x in ("u_ann", "ann", '"c1"', "Unlock")))

reset(D29); COUNTS.clear(); comment("Course", "bob"); go(); says("bob", "yes please"); go(2)
check("typed yes counts as the tap", len(W["sent"]) == 3)
says("bob", "How do I get a refund on my other order?"); go(2); CLOCK[0] += H(5); go(2)
check("a real question is left for Yaren, no follow-up on top", len(W["sent"]) == 3)

reset(D29); COUNTS.clear(); says("zoe", "course"); says("zoe", "yes"); go(2)
check("ordinary DMs are never touched", not W["sent"])

reset(datetime(2027, 1, 1, 5, 58, tzinfo=timezone.utc)); COUNTS.clear(); comment("training"); go()
check("Dec 31, 11:58 PM Chicago: still B", kinds()[0].startswith("You're in"))
CLOCK[0] += timedelta(minutes=3); says("ann", "Unlock both"); go()
check("a B tap after midnight: the closed training is gone, the gift still arrives", kinds()[1] == ["Your Wish Is Your Command"])

reset(J1); COUNTS.clear(); comment("training"); go(2)
check("Jan 1: A", len(W["sent"]) == 1 and kinds()[0].startswith("Hey! So glad"))
says("ann", "Yes, send it to me"); go(2)
check("A: card, warm line, shows offer", len(W["sent"]) == 4 and kinds()[1] == ["Your free audio course"] and kinds()[3].startswith("P.S."))
says("ann", "Show me"); go(2)
check("A: shows card", kinds()[4] == ["Kevin's full shows"] and len(W["sent"]) == 5)
CLOCK[0] += H(4); go(2)
check("A: follow-up", kinds()[5].startswith("Did you get to li"))
CLOCK[0] += H(17); go(3)
check("A: no second follow-up", len(W["sent"]) == 6)

reset(D29, "test"); COUNTS.clear(); comment("training"); comment("artest", "tess"); go(2)
check("test mode: only the test word is answered", [r for r, _ in W["sent"]] == ["u_tess"])
reset(D29, "off"); COUNTS.clear(); comment("training"); go(2)
check("off means off", not W["sent"])
reset(D29, live_since="2026-12-29T17:00:00"); COUNTS.clear(); comment("training", age=H(3)); go(2)
check("comments from before the switch are not answered twice", not W["sent"])
reset(D29); COUNTS.clear(); comment("training", age=timedelta(days=8)); go(2)
check("older than Meta's 7 days: skipped", not W["sent"])

reset(D29); COUNTS.clear(); W["refuse"], W["refuse_with"] = (lambda b: "attachment" in b["message"]), RuntimeError("no templates")
comment("training"); go(2); says("ann", "Unlock both"); go(2)
check("cards refused: same words and links as text", len(W["sent"]) == 3 and "https://freeyourwish" in W["sent"][1][1]["text"])
reset(D29); COUNTS.clear(); W["refuse"], W["refuse_with"] = (lambda b: True), f.Limit("slow down")
comment("training")
try:
    go()
except f.Limit:
    pass
W["refuse"] = None; go(2)
check("Meta's limit: waits, then the person still gets it, once", len(W["sent"]) == 1)
reset(D29); COUNTS.clear(); W["refuse"], W["refuse_with"] = (lambda b: True), f.requests.Timeout("slow")
comment("training"); go(); W["refuse"] = None; go(2)
check("no answer from Meta: never risks a double message", not W["sent"])

FB = dict(facebook_mode="live")
def fb_reset(at, **k):
    reset(at, "off", **{**FB, **k}); COUNTS.clear(); W["fb"] = True

fb_reset(D29); comment("Training"); go(3)
check("Facebook: one DM, one public reply", len(W["sent"]) == 1 and len(W["public"]) == 1 and "essenger" in W["public"][0])
says("ann", "Unlock both"); go(2)
check("Facebook: cards, square pictures, then the offer", len(W["sent"]) == 3 and W["sent"][1][1]["attachment"]["payload"]["image_aspect_ratio"] == "square")
comment("course"); go(2)
check("Facebook: same person again gets no second DM", len(W["sent"]) == 3 and W["public"][-1].startswith(BASE["facebook_already_reply"]))
check("Facebook: every reply says how to find the message", len(W["public"]) == 2 and all("Message requests" in p and "Spam" in p for p in W["public"]))
fb_reset(D29); comment("Training"); go(2); says("ann", "Training"); go(3)
check("Facebook: the word sent in Messenger sends the gifts again, once", len(W["sent"]) == 3 and len(kinds()[1]) == 2)
says("ann", "of course I love this"); go(2)
check("Facebook: 'of course' in Messenger is not a request", len(W["sent"]) == 3)
fb_reset(D29); says("zoe", "course"); go(2)
check("Facebook: strangers' messages are never touched", not W["sent"])
fb_reset(D29); comment("Course", "hidden1"); comment("training", "hidden2"); go(2)
check("Facebook: writers without a name are still answered", len(W["sent"]) == 2)
fb_reset(D29); comment("Comment TRAINING", "me"); W["comments"][0]["from"]["id"] = "PAGE"; go(2)
check("Facebook: the page's own comment is never answered", not W["sent"])
fb_reset(D29)
for i in range(60):
    comment("course" if i == 0 else "nice", f"p{i}")
go(2)
check("Facebook: a busy post is read to the end", len(W["sent"]) == 1)
fb_reset(J1); comment("training"); go()
check("Facebook: A from January 1", kinds()[0].startswith("Hey! So glad"))
fb_reset(D29, facebook_mode="test"); comment("training"); comment("ARTEST", "tess"); go(2)
check("Facebook test mode: only the test word", [r for r, _ in W["sent"]] == ["u_tess"])
fb_reset(D29, facebook_live_since="2026-12-29T17:00:00"); comment("training", age=H(3)); go(2)
check("Facebook: comments from before the switch are left alone", not W["sent"])

reset(D29, facebook_mode="live"); COUNTS.clear(); comment("training"); go(2)      # the fake has no Facebook here: it fails
check("Facebook trouble never stops Instagram", len(W["sent"]) == 1)
print("all passed")
