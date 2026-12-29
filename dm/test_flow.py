#!/usr/bin/env python3
"""Her button DMs, start to finish, against a fake Instagram. Run: python3 dm/test_flow.py
Only COURSE / TRAINING start it, "of course" does not, nobody gets it twice, every link is hers, no #ad line."""
import json, os, sys, tempfile
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dm_reply as m, flow as f
now = datetime.now(timezone.utc)
iso = lambda **k: (datetime.now(timezone.utc) - timedelta(**k)).strftime("%Y-%m-%dT%H:%M:%S+0000")
tmp = tempfile.mkdtemp()
m.STATE, m.COUNTS, f.STATE = tmp + "/dms.json", tmp + "/c.json", tmp + "/flow.json"
os.environ.update(DM_AUTO="on", OFFER_URL="https://freeyourwish.kevintrudeau.com/?ref=jeq84t", KT_CTA_KEYWORDS="TRAINING,COURSE",
                  IG_USER_ID="IG", IG_ACCESS_TOKEN="t", FB_PAGE_ID="PG", FB_ACCESS_TOKEN="t", KT_FB_DM="off")
C = [("c1", "COURSE", "ann"), ("c2", "training please!", "bob"), ("c3", "Of course", "cy"), ("c4", "yes", "di"), ("c5", "MONEY", "ed"),
     ("c6", "RISE", "flo"), ("c7", "of course this is so true", "gus"), ("c8", "link please", "hal"), ("c9", "course", "ann")]
sent, public, convs = [], [], []
class R:
    ok, content = True, b"x"
    def __init__(s, j): s.j = j
    def json(s): return s.j
def get(u, params=None, timeout=None):
    if u.endswith("/conversations"): return R({"data": [] if "user_id" in (params or {}) else convs})
    if u.endswith("/IG"): return R({"username": "me"})
    if u.endswith("/IG/media"): return R({"data": [{"id": "M", "timestamp": iso(days=1), "caption": "Comment MONEY now", "comments_count": len(C)}]})
    if u.endswith("comments"): return R({"data": [{"id": i, "text": t, "timestamp": iso(minutes=5), "username": n, "from": {"id": "u_" + n}} for i, t, n in C]})
    return R({"name": "Ann Lee"})
def post(u, params=None, json=None, timeout=None):
    if u.endswith("/replies"): public.append(params["message"]); return R({"id": "p"})
    sent.append((json["recipient"], json["message"])); r = json["recipient"]
    return R({"message_id": "x", "recipient_id": "u_" + {"c1": "ann", "c2": "bob"}.get(r.get("comment_id"), "z") if "comment_id" in r else r["id"]})
m.requests.get, m.requests.post = get, post
m.run()
assert [r.get("comment_id") for r, _ in sent] == ["c1", "c2"], sent
assert "already in your DMs" in public[-1] and len(public) == 3, public
def say(who, text, i, before=()):
    convs[:] = [{"updated_time": iso(seconds=1), "messages": {"data": [{"id": i, "message": text, "from": {"id": who}, "created_time": iso(seconds=1)}]}}]
    n = len(sent); f.run(); return [x[1] for x in sent[n:]]
a = say("u_ann", "Yes, send me both", "m1")
assert a[0]["attachment"]["payload"]["template_type"] == "generic" and "$25" in a[1]["attachment"]["payload"]["text"], a
assert not say("u_ann", "Yes, send me both", "m1"), "same tap twice"
b = say("u_ann", "More opportunities", "m2"); assert "getyourwishbook" in json.dumps(b), b
c = say("u_ann", "Yes, mentor me", "m3"); assert "mentor.kevintrudeaufanclub.com" in json.dumps(c), c
assert not say("u_bob", "no thanks", "m4"), "a no is a no"
assert not say("u_new", "love your page, of course", "m5") and not say("u_new", "interested", "m6"), "ordinary DMs are left to her"
assert say("u_new", "Training", "m7"), "her word by DM starts it"
convs.clear(); texts = []
for h in (2.1, 8.1, 20.1, 22):
    d = json.load(open(f.STATE)); d["people"]["u_ann"]["at"] = (datetime.now(timezone.utc) - timedelta(hours=h)).isoformat(); json.dump(d, open(f.STATE, "w"))
    n = len(sent); f.run(); texts += [x[1].get("text", "") for x in sent[n:] if x[0].get("id") == "u_ann"]
fu = [t for t in texts if "heads-up" not in t]
assert len(fu) == 3 and all(t.startswith("Hey Ann, ") for t in fu), texts
f.today = lambda: "2027-01-01"
late = json.dumps([f.offer("wish"), f.cards("wish"), f._late(f.cfg()["followups"][0])]); assert "freecallwithkevin" not in late and "December 31" not in late, late
everything = json.dumps(sent) + late + open(f.CONFIG).read().split('"_why"')[1].split("\n", 1)[1]
assert "a43c8j" not in everything and "#ad" not in everything
import re; assert all("ref=jeq84t" in u for u in re.findall(r"https://[^\"\s]+", everything) if "githubusercontent" not in u)
b1 = f.offer("wish")["attachment"]["payload"]; assert len(b1["text"]) <= 640 and all(len(x["title"]) <= 20 for x in b1["buttons"])
f.today = lambda: "2026-12-29"
for s in ("wish", "partner"): assert len(f.offer(s)["attachment"]["payload"]["text"]) <= 640
print("button DMs: all checks pass")
