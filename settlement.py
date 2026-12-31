"""Small, integer-only reference for one fictional sealed N7 batch. Python 3.10+."""
import argparse
import csv
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEALED = "2026-10-02T09:00:00Z"
CASES = ("09:59:59", "10:00:00", "11:00:00", "11:59:59", "12:00:00")
TABLES = {
    "compact": ("town,municipality", "rule,from_day,traction,access"),
    "charges": ("charge,run,departure,category,cents",),
    "meters": ("row,charge,town,scheduled_min,actual_min,lifts,filed,replaces",),
    "release": ("warrant,starts,expires,snapshot",),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def evidence():
    return {name: (ROOT / "sources" / (name + ".md")).read_text("utf-8") for name in TABLES}


def parse(docs):
    """Parse exactly the same CSV blocks that the MCP reader retrieves."""
    tables = {}
    for name, headers in TABLES.items():
        blocks = re.findall(r"^```csv\n(.*?)^```$", docs[name], re.M | re.S)
        require(len(blocks) == len(headers), "wrong block count in " + name)
        for block, header in zip(blocks, headers):
            reader = csv.DictReader(block.splitlines(), strict=True)
            require(reader.fieldnames == header.split(","), "schema mismatch in " + name)
            rows = list(reader)
            for row in rows:
                require(None not in row and all(row.values()), "incomplete row in " + name)
            tables[reader.fieldnames[0]] = rows
    return tables


def utc(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "expected UTC second")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def integer(value):
    require(re.fullmatch("0|[1-9][0-9]*", value), "expected unsigned integer cents or count")
    return int(value)


def active_rows(data, at):
    """Reject malformed input. An explicitly missing reading is a valid HOLD."""
    for key, rows in data.items():
        ids = [r[key] for r in rows]
        require(len(ids) == len(set(ids)), "duplicate " + key)
        require(all(re.fullmatch(r"[A-Z][A-Z0-9]*", s) for s in ids), "bad ID for " + key)
    towns = {r["town"] for r in data["town"]}
    charges = {r["charge"]: r for r in data["charge"]}
    require(towns == {"AR", "BQ", "CI"}, "unexpected member roster")
    require(set(charges) == {"T17", "T18", "L18"}, "incomplete sealed batch")
    days = set()
    for r in data["rule"]:
        day = date.fromisoformat(r["from_day"])
        require(day.isoformat() == r["from_day"] and day not in days, "ambiguous rule date")
        days.add(day)
        require(r["traction"] in ("scheduled_min", "actual_min") and r["access"] == "lifts",
                "unknown basis")
    keys, runs = set(), {}
    for r in charges.values():
        key = r["run"], r["category"]
        require(key not in keys and key[1] in ("traction", "access"), "duplicate or invalid run line")
        keys.add(key)
        require(runs.setdefault(r["run"], r["departure"]) == r["departure"], "inconsistent run")
        require(utc(r["departure"]) <= utc(SEALED), "future departure")
        integer(r["cents"])
    require(sum(integer(r["cents"]) for r in charges.values()) == 11505, "control total mismatch")
    previous, current = {}, {}
    for r in sorted(data["row"], key=lambda x: x["filed"]):
        key = r["charge"], r["town"]
        require(key[0] in charges and key[1] in towns, "orphan meter")
        prior = previous.get(key)
        require(r["replaces"] == (prior["row"] if prior else "-") and
                (not prior or prior["filed"] < r["filed"]), "duplicate or broken revision chain")
        previous[key] = r
        fields = ("scheduled_min", "actual_min") if charges[key[0]]["category"] == "traction" else ("lifts",)
        for field in ("scheduled_min", "actual_min", "lifts"):
            v = r[field]
            if field not in fields:
                require(v == "-", "unexpected meter type")
            elif v != "?":
                integer(v)
        require(utc(r["filed"]) >= utc(charges[key[0]]["departure"]), "premature reading")
        if r["filed"] <= at:
            current[key] = r
    return current


def snapshot(data, at):
    # No decision time or warrant in the digest. Include superseded visible evidence.
    payload = {k: sorted((r for r in data[k] if k != "row" or r["filed"] <= at),
                         key=lambda r: r[k]) for k in ("town", "rule", "charge", "row")}
    wire = json.dumps({"scope": "GI42/v1", **payload}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(wire.encode("utf-8")).hexdigest()


def allocate(charge, rules, towns, rows):
    day = (utc(charge["departure"]) - timedelta(hours=3)).date().isoformat()
    eligible = [r for r in rules if r["from_day"] <= day]
    require(eligible, "no applicable rule")
    rule = max(eligible, key=lambda r: r["from_day"])
    basis = rule[charge["category"]]
    line = charge["charge"]
    cents = integer(charge["cents"])
    parts = {}
    for town in towns:
        row = rows.get((line, town))
        weight = None if row is None or row[basis] == "?" else integer(row[basis])
        parts[town] = {"row": row["row"] if row else None, "weight": weight}
        if row and row["replaces"] != "-":
            parts[town]["replaces"] = row["replaces"]
    result = dict(charge=line, cents=cents, service_day=day, rule=rule["rule"],
                  basis=basis, parts=parts)
    unknown = [t for t in towns if parts[t]["weight"] is None]
    if unknown:
        return dict(result, hold="MISSING " + " ".join(unknown))
    denom = sum(p["weight"] for p in parts.values())
    if denom == 0:
        return dict(result, hold="ZERO_SUM")
    for p in parts.values():
        p["floor"], p["remainder"] = divmod(cents * p["weight"], denom)
    residual = cents - sum(p["floor"] for p in parts.values())
    winners = sorted(towns, key=lambda t: (-parts[t]["remainder"], t))[:residual]
    for t, p in parts.items():
        p["extra"] = int(t in winners)
        p["cents"] = p["floor"] + p["extra"]
    require(sum(p["cents"] for p in parts.values()) == cents, "unbalanced charge")
    return dict(result, denominator=denom, residual=residual, awards=winners)


def decide(data, at):
    require(utc(at) >= utc(SEALED), "batch not yet sealed")
    rows = active_rows(data, at)
    towns = sorted(r["town"] for r in data["town"])
    lines = [allocate(c, data["rule"], towns, rows)
             for c in sorted(data["charge"], key=lambda x: x["charge"])]
    reasons = [x["charge"] + " " + x["hold"] for x in lines if "hold" in x]
    totals = None if reasons else {t: sum(x["parts"][t]["cents"] for x in lines) for t in towns}
    digest = snapshot(data, at)
    require(len(data["warrant"]) == 1, "expected one warrant")
    w = data["warrant"][0]
    require(utc(w["starts"]) < utc(w["expires"]) and re.fullmatch("[0-9a-f]{64}", w["snapshot"]),
            "invalid warrant")
    if at < w["starts"]:
        reasons.append("NOT_YET_VALID")
    elif at >= w["expires"]:
        reasons.append("EXPIRED")
    elif digest != w["snapshot"] or digest != snapshot(data, w["starts"]):
        reasons.append("STALE_INPUTS")
    return dict(batch="GI42", as_of=at, decision="HOLD" if reasons else "READY", reasons=reasons,
                warrant=w["warrant"], snapshot=digest, allocated_cents=totals, lines=lines)


def timeline(data):
    return [decide(data, "2026-10-02T" + t + "Z") for t in CASES]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("at", nargs="?", help="UTC timestamp such as 2026-10-02T11:00:00Z")
    instant = cli.parse_args().at
    data = parse(evidence())
    if instant:
        print(json.dumps(decide(data, instant), indent=2))
    else:
        for point in timeline(data):
            print(point["as_of"], point["decision"], point["allocated_cents"], *point["reasons"])
