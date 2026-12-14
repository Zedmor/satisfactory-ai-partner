"""Run a short landmark navigation experiment with the SatisfactoryAgent bridge."""
import argparse
import importlib.util
import json
import math
import re
import statistics
import time
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


GOALS = {
    "getHubTerminal": ["go to the HUB terminal", "walk to the pioneer hub", "return to the habitat and utilities base", "head home to the base"],
    "getSpaceElevator": ["go to the space elevator", "walk to the orbital project assembly elevator"],
    "stop": ["stop moving", "stay where you are", "cancel navigation", "wait here"],
}


class GoalModel:
    def __init__(self, directory):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.examples = {k: np.stack([self.encode(s) for s in phrases]) for k, phrases in GOALS.items()}

    def encode(self, text):
        tok = self.tokenizer.encode(text)
        inputs = {
            "input_ids": np.array([tok.ids], dtype=np.int64),
            "attention_mask": np.array([tok.attention_mask], dtype=np.int64),
            "token_type_ids": np.array([tok.type_ids], dtype=np.int64),
        }
        hidden = self.session.run(None, {i.name: inputs[i.name] for i in self.session.get_inputs()})[0]
        pooled = hidden[0][np.array(tok.attention_mask, dtype=bool)].mean(axis=0)
        return pooled / np.linalg.norm(pooled)

    def choose(self, text):
        words = text.lower().replace("’", "'")
        if re.search(r"\b(stop|cancel|wait|halt|stay|never|not)\b|n't\b", words):
            return "stop", 1.0
        if re.search(r"\b(warehouse|storage|station|hamburg|hm-?1|depot)\b", words):
            return "unknown", 0.0
        named = []
        if re.search(r"\b(hub|habitat|base)\b", words):
            named.append("getHubTerminal")
        if re.search(r"\b(elevator|orbital|project assembly)\b", words):
            named.append("getSpaceElevator")
        vector = self.encode(text)
        scores = sorted(((float(np.max(m @ vector)), name) for name, m in self.examples.items()), reverse=True)
        score, target = scores[0]
        if score < 0.48 or score - scores[1][0] < 0.06 or (target != "stop" and named != [target]):
            target = "unknown"
        return target, round(score, 3)


def read(url, endpoint):
    with urllib.request.urlopen(url.rstrip("/") + "/" + endpoint, timeout=4) as response:
        return json.load(response)


def client_from(path):
    spec = importlib.util.spec_from_file_location("pilot_bridge_client", path / "bridge_client.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BridgeClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruction")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--bridge-tools", type=Path)
    parser.add_argument("--mailbox", type=Path)
    parser.add_argument("--frm", default="http://localhost:8080")
    parser.add_argument("--steps", type=int, choices=range(1, 31), default=1, metavar="1..30")
    parser.add_argument("--drive", action="store_true")
    parser.add_argument("--session", help="Exact experiment session required for driving")
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    model = GoalModel(args.model_dir)
    start = time.perf_counter()
    target, score = model.choose(args.instruction)
    print(json.dumps({"target": target, "similarity": score, "model_ms": round((time.perf_counter()-start)*1000, 2)}), flush=True)
    if args.benchmark:
        samples = []
        for text in ["walk back to the hub", "approach the space elevator", "stop moving"] * 10:
            start = time.perf_counter()
            model.encode(text)
            samples.append((time.perf_counter()-start)*1000)
        print(json.dumps({"queries": len(samples), "median_ms": round(statistics.median(samples), 2),
                          "p95_ms": round(float(np.percentile(samples, 95)), 2)}))
    if target in {"unknown", "stop"} or not args.bridge_tools:
        if args.drive and not args.bridge_tools:
            parser.error("--drive requires --bridge-tools")
        return
    if args.drive and not args.session:
        parser.error("--drive requires --session")
    if args.drive and not args.session.startswith("Pilot-"):
        parser.error("--drive requires a Pilot- experiment session")
    locations = read(args.frm, target)
    if len(locations) != 1:
        raise ValueError("Expected exactly one landmark")
    goal = locations[0]["location"]
    goal_id = locations[0]["ID"]
    client = client_from(args.bridge_tools)
    with (client(args.mailbox) if args.mailbox else client()) as bridge:
        epoch = bridge.call("status")["sessionEpoch"]
        visited = []
        for index in range(args.steps):
            if args.session and read(args.frm, "getSessionInfo")["SessionName"] != args.session:
                raise ValueError("Game session changed")
            players = [p for p in read(args.frm, "getPlayer") if p["Online"]]
            if len(players) != 1 or players[0]["Dead"]:
                raise ValueError("Expected one living Pioneer")
            loc = players[0]["location"]
            dx, dy = goal["x"]-loc["x"], goal["y"]-loc["y"]
            distance = math.hypot(dx, dy)/100
            yaw = math.degrees(math.atan2(dy, dx))
            started = time.perf_counter()
            sensor = bridge.call("pilotSense", {"yaw": yaw})
            sense_ms = round((time.perf_counter()-started)*1000, 1)
            if sensor["epoch"] != epoch or math.dist([sensor[k] for k in "xyz"], [loc[k] for k in "xyz"]) > 100:
                raise ValueError("Game pose or epoch changed during observation")
            contact = next((l for l in sensor["lanes"] if l.get("actor") == goal_id and l["distance_cm"] <= 75), None)
            if contact and sensor["on_floor"]:
                print(json.dumps({"arrived": True, "evidence": "target_collision_within_1m_of_capsule",
                                  "actor": goal_id, "range_to_origin_m": round(distance, 2),
                                  "first_blocked_sample_cm": contact["distance_cm"] + 25}), flush=True)
                return
            if distance < 3.5 and abs(goal["z"]-loc["z"]) < 300 and sensor["on_floor"]:
                print(json.dumps({"arrived": True, "evidence": "near_actor_origin", "range_m": round(distance, 2)}))
                return

            def priority(lane):
                direction = math.radians(yaw + lane["angle"])
                end = (loc["x"]+130*math.cos(direction), loc["y"]+130*math.sin(direction))
                revisits = sum(math.dist(pos, end) < 120 for pos in visited)
                return min(lane["distance_cm"], 200) - abs(lane["angle"])*0.25 - 90*revisits
            candidates = [l for l in sensor["lanes"] if l["distance_cm"] >= 100]
            best = max(candidates or sensor["lanes"], key=priority)
            visited.append((loc["x"], loc["y"]))
            print(json.dumps({"step": index, "range_m": round(distance, 2), "sense_roundtrip_ms": sense_ms, "on_floor": sensor["on_floor"],
                              "lanes_cm": [l["distance_cm"] for l in sensor["lanes"]], "ahead": sensor["lanes"][0]["stop"],
                              "obstacle": sensor["lanes"][0].get("obstacle"), "bearing_offset": best["angle"]}), flush=True)
            if not args.drive:
                return
            if not sensor["on_floor"] or not candidates:
                print(json.dumps({"arrived": False, "outcome": "no_supported_stride"}))
                return
            reply = bridge.call("pilotWalk", {"epoch": epoch, "session": args.session, "yaw": yaw+best["angle"],
                                              "distance_cm": min(130, best["distance_cm"]-25)})
            key = reply["sequence"]
            deadline = time.monotonic()+5
            while time.monotonic() < deadline:
                time.sleep(0.12)
                result = bridge.call("pilotWalkStatus", {"sequence": key})
                if result["state"] != "moving":
                    print(json.dumps(result), flush=True)
                    if result["state"] != "completed":
                        return
                    break
            else:
                raise TimeoutError("Movement receipt unavailable")
        print(json.dumps({"arrived": False, "outcome": "step_budget"}))


if __name__ == "__main__":
    main()
