"""Download the 549 UGC NET Psychology micro-topics from ankitvrsharma/NET-Psychology (MIT)
and convert them to the engine's micro-topic schema: [{"unit", "title", "text"}].

Usage: python scripts/fetch_net_psychology_microtopics.py
"""
import json
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/ankitvrsharma/NET-Psychology/main/content/microtopics/micro_topics.json"
OUT = Path(__file__).resolve().parents[1] / "config" / "microtopics" / "ugc_net_psychology.json"

with urllib.request.urlopen(URL, timeout=60) as r:
    raw = json.load(r)
rows = [{"unit": int(m["id"].split("-")[0]), "id": m["id"], "title": m["title"],
         "text": (m.get("exam_takeaway", "") + " " + m.get("explanation", "")[:300]).strip()} for m in raw.values()]
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
print(f"wrote {len(rows)} micro-topics -> {OUT}")
