"""Use disposable copies and the real CLI. Check for specific refusal reasons."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from knolo_local import command, environment
from settlement import ROOT

IMAGE = ROOT / "pack/files.v5"
BUNDLE = ROOT / "proof/release.receipt.json"


class Integrity(unittest.TestCase):
    def check_refusal(self, tmp, image, bundle, message):
        for verb in ("verify", "cite"):
            result = subprocess.run(command("knolo", "receipt", verb, bundle, "--pack", image),
                                    env=environment(tmp), cwd=tmp, capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr.decode())
            self.assertEqual(result.stdout, b"")

    def test_modified_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "changed.v5"
            altered = bytearray(IMAGE.read_bytes())
            altered[len(altered) // 2] ^= 1
            image.write_bytes(altered)
            self.check_refusal(tmp, image, BUNDLE, "pack byte digest mismatch")

    def test_wrong_source_in_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "mixed.json"
            record = json.loads(BUNDLE.read_bytes())
            other = json.loads((ROOT / "proof/meters.receipt.json").read_bytes())
            record["receipt"]["queryResult"]["hits"] = other["receipt"]["queryResult"]["hits"]
            bundle.write_text(json.dumps(record), encoding="utf-8")
            self.check_refusal(tmp, IMAGE, bundle, "query result root mismatch")
