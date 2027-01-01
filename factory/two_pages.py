"""TWO PAGES, NO CLIP ON BOTH (1 Jan 2027, Yaren): the new-style clips go only to @thesuccesssignal (folders TSS_...),
The Awakened Rise keeps the normal style. Settings: my_brand/second_page.json.

    python factory/two_pages.py slots    # TSS_SLOTS for post.yml; "none" = nothing is scheduled there
"""
import json
import os
import sys
import zlib
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEALTHY = 28            # The Awakened Rise clips waiting (5-6 days): above this every new clip may go to the new page


def cfg():
    try:
        return json.load(open(os.path.join(ROOT, "my_brand", "second_page.json")))
    except FileNotFoundError:
        return {}


def prefix():
    p = cfg().get("prefix")
    return p + "_" if p else ""


def second(file):
    """True for a clip of the second page."""
    return bool(prefix()) and str(file).startswith(prefix())


def waiting():
    """(The Awakened Rise, second page) clips waiting to post."""
    man = json.load(open(os.path.join(ROOT, "state", "manifest.json")))["clips"]
    left = [c["file"] for c in man if not c.get("done") and not c.get("posted_at") and not c["file"].startswith("AR_")]
    n = sum(second(f) for f in left)
    return len(left) - n, n


def wants(slug):
    """Should this new clip be made in the new style, for the second page? The page that is short gets it."""
    if not prefix():
        return False
    first, new = waiting()
    if new >= int(cfg().get("stock", 14)):
        return False
    return first >= HEALTHY or zlib.crc32(slug.encode()) % 2 == 0      # both short: they share


def slots(day=None):
    c = cfg()
    day = day or datetime.now(ZoneInfo(os.environ.get("KT_TZ") or "America/New_York")).strftime("%Y-%m-%d")
    times = [s["times"] for s in c.get("slots", []) if s["from"] <= day]
    return ",".join(times[-1]) if c.get("live") and times else "none"      # never empty: empty would borrow the first page's times


if __name__ == "__main__" and sys.argv[1:] == ["slots"]:
    print(slots())
