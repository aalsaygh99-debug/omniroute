#!/usr/bin/env python3
"""Create the DeepSeek AI Studio combos on a running OmniRoute instance.

Dry-run by default: prints what would be created and changes nothing.
Pass --apply to actually call the API.

Environment:
  OMNIROUTE_URL         base URL, default http://127.0.0.1:20128
  OMNIROUTE_ADMIN_KEY   management-capable API key or token (never hard-code it)

Only the Python standard library is used.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def call(method, url, key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode() or "{}"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as err:
        return err.code, {"error": err.read().decode(errors="replace")[:300]}
    except urllib.error.URLError as err:
        return 0, {"error": str(err.reason)}


def live_models(base, key):
    status, payload = call("GET", base + "/v1/models", key)
    if status != 200:
        sys.exit("Cannot list models (HTTP %s): %s" % (status, payload.get("error")))
    return [m["id"] for m in payload.get("data", []) if "id" in m]


def pick(models, candidate):
    provider = candidate["provider"].lower()
    needle = candidate["contains"].lower()
    for model_id in models:
        low = model_id.lower()
        if provider in low and needle in low:
            return model_id
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=os.path.join(HERE, "..", "..", "deploy", "studio", "combos.studio.json"))
    parser.add_argument("--apply", action="store_true", help="really create combos and settings")
    args = parser.parse_args()

    base = os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128").rstrip("/")
    key = os.environ.get("OMNIROUTE_ADMIN_KEY", "")
    if not key:
        sys.exit("Set OMNIROUTE_ADMIN_KEY in the environment first.")

    with open(args.config, encoding="utf-8") as handle:
        config = json.load(handle)

    models = live_models(base, key)
    print("Instance exposes %d models." % len(models))

    plans = []
    for combo in config["combos"]:
        targets, seen = [], set()
        for candidate in combo["candidates"]:
            model_id = pick(models, candidate)
            if model_id and model_id not in seen:
                seen.add(model_id)
                targets.append({"model": model_id})
        plans.append((combo, targets))
        print("\n[%s] %s -> %d target(s)" % (combo["name"], combo["team"], len(targets)))
        for target in targets:
            print("   -", target["model"])
        if not targets:
            print("   (no connected free provider matches; combo will be skipped)")

    if not args.apply:
        print("\nDry-run only. Re-run with --apply to create the combos.")
        return

    status, payload = call("PUT", base + "/api/settings", key, config["settings"])
    if status in (200, 204):
        print("\nSettings applied:", json.dumps(config["settings"]))
    else:
        print("\nCould not apply settings (HTTP %s): %s" % (status, payload.get("error")))
        print("Set them from the dashboard: " + json.dumps(config["settings"]))

    for combo, targets in plans:
        if not targets:
            continue
        body = {"name": combo["name"], "strategy": combo["strategy"], "targets": targets}
        status, payload = call("POST", base + "/api/combos", key, body)
        ok = status in (200, 201)
        print("%s combo %s (HTTP %s)%s" % (
            "Created" if ok else "FAILED",
            combo["name"],
            status,
            "" if ok else ": " + str(payload.get("error")),
        ))


if __name__ == "__main__":
    main()
