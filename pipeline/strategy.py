"""Adaptive topic strategy, stored in data/strategy.json.

Starts from the lanes in config.yaml. The monitor calls `reweight` with our own
video results, and the scout calls `add_lane` when it finds a trending theme outside
our lanes that our explore videos did well on. Lanes that keep losing fade out,
lanes that win get more of the briefs."""
import json, random, time
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "strategy.json"
MIN_W = 0.03

def load(cfg):
    if PATH.exists():
        return json.loads(PATH.read_text(encoding="utf-8"))
    s = {"lanes": cfg["channel"]["lanes"], "history": [], "updated_at": time.time()}
    save(s)
    return s

def save(s):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    s["updated_at"] = time.time()
    PATH.write_text(json.dumps(s, indent=2), encoding="utf-8")

def pick_lane(s):
    lanes = s["lanes"]
    return random.choices(lanes, weights=[l["weight"] for l in lanes])[0]

def reweight(s, lane_scores, reason):
    """lane_scores: {lane name: performance score, 1.0 = channel median}."""
    for lane in s["lanes"]:
        if lane["name"] in lane_scores:
            # multiplicative update, damped so one video can't swing everything
            factor = max(0.5, min(2.0, lane_scores[lane["name"]])) ** 0.5
            lane["weight"] = max(MIN_W, lane["weight"] * factor)
    total = sum(l["weight"] for l in s["lanes"])
    for l in s["lanes"]:
        l["weight"] = round(l["weight"] / total, 4)
    s["history"].append({"at": time.time(), "reason": reason, "weights": {l["name"]: l["weight"] for l in s["lanes"]}})
    s["history"] = s["history"][-200:]
    save(s)

def add_lane(s, name, queries, reason, weight=0.1):
    if any(l["name"].lower() == name.lower() for l in s["lanes"]):
        return
    s["lanes"].append({"name": name, "queries": queries, "weight": weight, "added": time.time(), "why": reason})
    reweight(s, {}, f"added lane '{name}': {reason}")
