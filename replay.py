"""Check packaged proofs or build and replay them again in an isolated directory."""
import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from knolo_local import mounted, run
from settlement import ROOT, evidence, parse, require, timeline

QUERIES = {
    "compact": "service clock residual tie",
    "charges": "overnight invoice register",
    "meters": "lift meter attestation",
    "release": "noon approval expiry",
}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(tmp, pack):
    # Only these four files go into the isolated build context.
    (tmp / "sources").mkdir()
    for name, doc in evidence().items():
        (tmp / "sources" / (name + ".md")).write_bytes(doc.encode())
    shutil.copyfile(ROOT / "box.json", tmp / "box.json")
    run(tmp, "knolo-box", "build", "--config", tmp / "box.json")
    out = tmp / "out"
    pins = read(out / "pins.json")
    require(not pins["skipped"] and set(pins["scopes"]) == {"files"}, "unexpected build scope")
    pack.mkdir()
    for name in ("files.v5", "policy.json"):
        shutil.copyfile(out / name, pack / name)
    save(pack / "pin.json", {k: pins["scopes"]["files"][k] for k in ("sha256", "stateRoot")})


def fetch(call, pin, name, query):
    result = call("knolo_search", query=query, imageIds=["nightloop"], limit=1)
    require(len(result["hits"]) == 1, "no unique top hit for " + name)
    hit = result["hits"][0]
    require(hit["match"] == "all" and hit["imageId"] == "nightloop"
            and hit["stateRoot"] == pin["stateRoot"], "unexpected search scope")
    obj = call("knolo_get", imageId="nightloop", objectId=hit["objectId"],
               stateRoot=pin["stateRoot"])
    prefix, body = obj["content"].split("\n\n", 1)
    doc = evidence()[name]
    locator = "lines 1-" + str(doc.count("\n") + 1)
    require(prefix == f"source: sources/{name}.md\nlocator: {locator}" and
            body == doc.rstrip("\n") and obj["stateRoot"] == pin["stateRoot"] and
            obj["objectId"] == hit["objectId"], "MCP document mismatch for " + name)
    return hit, body, locator


def check_bundle(tmp, image, proof, name, query, hit, pin, fresh):
    receipt = proof / (name + ".receipt.json")
    if fresh:
        exported = json.loads(run(tmp, "knolo", "receipt", "export", hit["receiptId"],
                                  "--config", tmp / "mcp.json", "--out", receipt, "--redact"))
        require(exported["ok"] and exported["redactedCaller"], "export failed")
    bundle = read(receipt)
    r = bundle["receipt"]
    require(r["query"] == query and r["imageId"] == "nightloop" and
            r["queryResult"]["hits"] == [{"objectId": hit["objectId"], "kind": "chunk"}] and
            r["queryResult"]["resultRoot"] == hit["resultRoot"] and
            r["queryResult"]["planRoot"] == hit["planRoot"] and
            "caller" not in r and bundle["policy"] == read(image.parent / "policy.json"),
            "unexpected receipt evidence for " + name)
    if fresh:
        require(r["receiptId"] == hit["receiptId"], "exported the wrong query")
    outputs = {}
    for verb in ("verify", "cite"):
        raw = run(tmp, "knolo", "receipt", verb, receipt, "--pack", image)
        path = proof / (name + "." + verb + ".json")
        if fresh:
            path.write_bytes(raw)
        require(raw == path.read_bytes(), "official output differs for " + path.name)
        outputs[verb] = json.loads(raw)
    v, c = outputs["verify"], outputs["cite"]
    require(v["ok"] and v["redactedCaller"] and v["decision"] == "allow" and
            v["integrity"] == "record-and-replay" and v["receiptId"] == r["receiptId"]
            and v["byteSha256"] == pin["sha256"] and v["stateRoot"] == pin["stateRoot"],
            "unverified query")
    require(c["version"] == "knolo-verified-answer-v1"
            and c["bundleSha256"] == "sha256-" + sha(receipt)
            and c["pack"] == dict(byteSha256=pin["sha256"], stateRoot=pin["stateRoot"]),
            "citation pin mismatch")


def replay(tmp, mode):
    fresh = mode != "verify"
    base = tmp if fresh else ROOT
    pack, proof = base / "pack", base / "proof"
    if fresh:
        build(tmp, pack)
        proof.mkdir()
    pin, image = read(pack / "pin.json"), pack / "files.v5"
    if mode == "rebuild":
        for name in ("pin.json", "files.v5", "policy.json"):
            require((pack / name).read_bytes() == (ROOT / "pack" / name).read_bytes(),
                    "rebuild mismatch for " + name)
    require(sha(image) == pin["sha256"], "image byte hash mismatch")
    check = json.loads(run(tmp, "knolo", "verify", image))
    require(check["verified"] and check["stateRoot"] == pin["stateRoot"], "invalid V5 root")
    recovered, index = {}, {}
    with mounted(tmp, image, pack / "policy.json", pin) as call:
        [status] = call("knolo_verify", imageId="nightloop")["results"]
        require(status["valid"] and status["byteSha256"] == pin["sha256"] and
                status["stateRoot"] == pin["stateRoot"], "MCP verification failed")
        for name, query in QUERIES.items():
            hit, recovered[name], locator = fetch(call, pin, name, query)
            check_bundle(tmp, image, proof, name, query, hit, pin, fresh)
            index[name] = dict(query=query, objectId=hit["objectId"], locator=locator,
                               planRoot=hit["planRoot"], resultRoot=hit["resultRoot"])
            print("PASS", name, "search/get +", "export/verify/cite" if fresh else "verify/cite")
    # Calculate from MCP evidence, without reading the expected decision as input.
    points = timeline(parse(recovered))
    require([p["decision"] for p in points] == ["HOLD", "HOLD", "READY", "READY", "HOLD"],
            "unexpected release window")
    summary = [{k: v for k, v in p.items() if k != "lines"} for p in points]
    outputs = {"evidence.json": index, "decisions.json": summary, "allocation.json": points[2]}
    for name, content in outputs.items():
        if mode == "capture":
            save(proof / name, content)
        else:
            require(content == read(ROOT / "proof" / name), "changed trace for " + name)
    if mode == "capture":
        for folder in (pack, proof):
            shutil.copytree(folder, ROOT / folder.name)
    print("PASS", mode, pin["sha256"], pin["stateRoot"])
    print("Recomputed from pinned inputs. 11:00 READY, 12:00 HOLD EXPIRED.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["verify", "rebuild", "capture"])
    mode = cli.parse_args().mode
    if mode == "capture":
        require(not any((ROOT / d).exists() for d in ("pack", "proof")),
                "capture only writes new directories")
    with tempfile.TemporaryDirectory(prefix="nightloop-") as tmp:
        replay(Path(tmp), mode)
