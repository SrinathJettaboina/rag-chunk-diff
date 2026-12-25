"""Generate an explicitly synthetic miniature evidence/offset example."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parent
text = "A cache stores prior results. A queue holds pending requests. A retry can repeat a failed request."
digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
def write(name, data):
    (ROOT/name).write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
def quotation(value):
    start = text.index(value)
    return {"doc": "example", "sha256": digest, "start": start, "end": start+len(value)}
def interval(start, end):
    return {"doc": "example", "sha256": digest, "start": start, "end": end}
(ROOT/"source.txt").write_text(text, encoding="utf-8")
write("sources.json", {"example": {"sha256": digest, "length": len(text)}})
gold = {"cache": [quotation("A cache stores prior results.")],
        "queue": [quotation("A queue holds pending requests.")]}
write("gold.json", gold)
write("baseline.json", {"cache": [interval(0, 35)], "queue": [interval(30, 64)]})
write("candidate.json", {"cache": [interval(0, 15), interval(10, 30)],
                         "queue": [interval(30, 45), interval(45, 48)]})
