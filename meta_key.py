#!/usr/bin/env python3
"""Instagram + Facebook key, pasted by the member into a box in their browser - never a chat,
never the Terminal (key_box.py; `--terminal` asks here as before).

    python3 meta_key.py <APP_ID>

Asks for the App secret (Meta app -> App settings -> Basic) and the token from
Graph API Explorer (Generate Access Token, with their Page and Instagram ticked). Swaps it
for a long-lived user token, then for their Page token, which does not expire, and stores
FB_PAGE_ID, FB_ACCESS_TOKEN, IG_USER_ID, IG_ACCESS_TOKEN in their repository's secrets.
A SECOND ACCOUNT (1 Jan 2027, Yaren: @thesuccesssignal):   python3 meta_key.py <APP_ID> TSS thesuccesssignal
stores TSS_FB_PAGE_ID, TSS_IG_USER_ID ... beside the first account's keys, and only for that Instagram name.
Prints only the Page and Instagram names it reached. Proven pattern: WB Organics, 15 Oct 2026.
"""
import json, os, re, subprocess, sys, urllib.parse, urllib.request

import key_box

HERE = os.path.dirname(os.path.abspath(__file__))
u = subprocess.run(["git", "-C", HERE, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
m = re.search(r"github\.com[:/]+([^/]+/[^/.]+?)(?:\.git)?/?$", u) or re.search(r"/([^/]+/[^/.]+?)(?:\.git)?/?$", u)
REPO, APP = m.group(1), sys.argv[1]
PRE, ONLY = (sys.argv[2].upper() + "_", sys.argv[3].lstrip("@").lower()) if len(sys.argv) > 3 else ("", "")
if len(sys.argv) == 3 or (PRE and not re.fullmatch(r"[A-Z]{2,8}_", PRE)):
    sys.exit("  A second account needs its letters AND its Instagram name: python3 meta_key.py <APP_ID> TSS thesuccesssignal")
G = "https://graph.facebook.com/v21.0"


def get(path, **q):
    try:
        return json.load(urllib.request.urlopen(f"{G}/{path}?" + urllib.parse.urlencode(q), timeout=30))
    except urllib.error.HTTPError as e:
        sys.exit("  Meta refused: " + json.load(e).get("error", {}).get("message", str(e)))


_got = key_box.ask("Paste your two Meta keys", [
    {"name": "secret", "label": "1. App secret", "min": 10,
     "help": "On your Meta app page: App settings, then Basic. Click Show next to App secret and copy it."},
    {"name": "token", "label": "2. Access token", "min": 50,
     "help": "In Graph API Explorer: the long key in the Access Token box at the top. Copy all of it."}])
SECRET, USER = _got["secret"], _got["token"]

long_user = get("oauth/access_token", grant_type="fb_exchange_token", client_id=APP,
                client_secret=SECRET, fb_exchange_token=USER)["access_token"]
# EVERY PERMISSION, CHECKED BEFORE THE KEY IS STORED (kit 1.9.8): a key without the message permissions posts fine and
# sends no DM, and nothing said so.
_need = ["pages_show_list", "pages_read_engagement", "pages_read_user_content", "pages_manage_posts", "pages_manage_engagement",
         "pages_messaging", "instagram_basic", "instagram_content_publish", "instagram_manage_comments", "instagram_manage_messages"]
_have = {x["permission"] for x in get("me/permissions", access_token=long_user).get("data", []) if x.get("status") == "granted"}
_miss = [x for x in _need if x not in _have]
if _miss:
    sys.exit("  NOT STORED: this key is missing " + ", ".join(_miss) + ".\n  In Graph API Explorer tick them, press Generate Access Token "
             "again, tick the Page AND the Instagram, and run this again.")
pages = get("me/accounts", fields="name,id,access_token,instagram_business_account{username}",
            access_token=long_user).get("data", [])
if not pages or ONLY:
    # A Page held through a business portfolio can be missing from me/accounts (Meta lists
    # only Pages the person holds directly). The portfolio still lists it.
    try:
        for b in get("me/businesses", fields="id", access_token=long_user).get("data", []):
            pages += get(f"{b['id']}/owned_pages", fields="name,id,access_token,instagram_business_account{username}",
                         access_token=long_user).get("data", [])
        pages = [p for p in pages if p.get("access_token")]
    except SystemExit:
        pass
pages = list({p["id"]: p for p in pages}.values())
if ONLY:      # never another account's key under this account's name
    pages = [p for p in pages if (p.get("instagram_business_account") or {}).get("username", "").lower() == ONLY]
    if not pages:
        sys.exit(f"  NOT STORED: @{ONLY} did not come with this token. Generate it again and tick its Page AND its Instagram.")
pages = [p for p in pages if p.get("instagram_business_account")] or pages
if not pages:
    sys.exit("  No Facebook Page came with this token. Generate it again and tick your Page.")
if len(pages) > 1:
    pages = [pages[key_box.choose("Which Page is yours?", [
        f"{p['name']}  (Instagram: @{(p.get('instagram_business_account') or {}).get('username', 'none linked')})" for p in pages])]]
p = pages[0]
ig = p.get("instagram_business_account") or {}
if not ig:
    sys.exit(f"  {p['name']} has no Instagram linked. Link it (Page settings -> Linked accounts) and re-run.")
for k, v in (("FB_PAGE_ID", p["id"]), ("FB_ACCESS_TOKEN", p["access_token"]),
             ("IG_USER_ID", ig["id"]), ("IG_ACCESS_TOKEN", p["access_token"])):
    subprocess.run(["gh", "secret", "set", PRE + k, "-R", REPO], input=v.encode(), check=True)
# the DMs go on with the key, unless they were switched off on purpose (Meta's own rule, ManyChat)
if not PRE and subprocess.run(["gh", "variable", "get", "DM_AUTO", "-R", REPO], capture_output=True, text=True).stdout.strip().lower() != "off":
    subprocess.run(["gh", "variable", "set", "DM_AUTO", "-b", "on", "-R", REPO], check=False)
if not PRE:
    print("  Now prove the DMs: python3 dm/dm_check.py --cloud")
print(f"\n  Done. Meta key stored for {REPO}. Page: {p['name']} · Instagram: @{ig.get('username')}")
