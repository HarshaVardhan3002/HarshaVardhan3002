"""Write Claude Code usage totals to choom.json (totals only, no session data); the workflow draws assets/choom.svg.
Numbers come only from the stats-cache.json files Claude Code refreshes itself (counting the raw session logs gives
different totals): ~/.claude plus every Orca profile home. They are snapshots of the same shared session logs taken at
different times, so for each day the record with the most messages wins (never summed, nothing is counted twice). With --push, the file is uploaded to the profile repo via the gh CLI instead."""
import base64
import glob
import json
import os
import subprocess
import sys
from datetime import date, timedelta

REPO = "HarshaVardhan3002/HarshaVardhan3002"
HOMES = [os.path.expanduser("~/.claude")] + sorted(glob.glob(os.path.join(os.environ.get("APPDATA", ""), "orca", "claude-profiles", "*", "home")))
GH = os.environ.get("GH_EXE", "gh")


def build():
    days, tokens, hours = {}, {}, {}
    for home in HOMES:
        path = os.path.join(home, "stats-cache.json")
        if not os.path.exists(path):
            continue
        d = json.load(open(path, encoding="utf-8"))
        last = d["lastComputedDate"]
        tok = {x["date"]: sum(x["tokensByModel"].values()) for x in d["dailyModelTokens"]}
        for x in d["dailyActivity"]:
            if x["date"] <= last and x["messageCount"] > days.get(x["date"], {}).get("messageCount", -1):
                days[x["date"]], tokens[x["date"]] = x, tok.get(x["date"], 0)
        for h, n in d["hourCounts"].items():  # only used for the busiest hour
            hours[int(h)] = hours.get(int(h), 0) + n
    start, end = date.fromisoformat(min(days)), date.fromisoformat(max(days))
    return {
        "since": min(days),
        "updated": max(days),
        "days_active": sum(1 for x in days.values() if x["messageCount"]),
        "sessions": sum(x["sessionCount"] for x in days.values()),
        "messages": sum(x["messageCount"] for x in days.values()),
        "tool_calls": sum(x["toolCallCount"] for x in days.values()),
        "tokens": sum(tokens.values()),
        "peak_hour": max(hours, key=hours.get),
        "daily": [days[k]["messageCount"] if k in days else 0
                  for k in ((start + timedelta(i)).isoformat() for i in range((end - start).days + 1))],
    }


def push(text):
    def gh(*args, data=None):
        r = subprocess.run([GH, "api", *args], input=data, capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, r.stdout
    code, out = gh(f"repos/{REPO}/contents/choom.json")
    sha = json.loads(out)["sha"] if code == 0 else None
    if sha and base64.b64decode(json.loads(out)["content"]).decode() == text:
        return "unchanged"
    body = {"message": "Refresh choom stats", "content": base64.b64encode(text.encode()).decode()}
    if sha:
        body["sha"] = sha
    code, out = gh("-X", "PUT", f"repos/{REPO}/contents/choom.json", "--input", "-", data=json.dumps(body))
    return "pushed" if code == 0 else f"failed: {out[:200]}"


if __name__ == "__main__":
    out = build()
    text = json.dumps(out, indent=1) + "\n"
    if "--push" in sys.argv:
        print(push(text))
    else:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "choom.json"), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(text)
    print({k: v for k, v in out.items() if k != "daily"})
