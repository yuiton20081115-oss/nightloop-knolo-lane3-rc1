"""Check the settlement independently of the Knolo mount."""
import unittest

from settlement import decide, evidence, parse, timeline

AT = "2026-10-02T11:00:00Z"


def by_charge(report, key):
    return next(x for x in report["lines"] if x["charge"] == key)


class Allocation(unittest.TestCase):
    def setUp(self):
        self.data = parse(evidence())

    def test_balances_and_rounding_by_line(self):
        report = decide(self.data, AT)
        self.assertEqual(report["decision"], "READY")
        self.assertEqual(report["allocated_cents"], {"AR": 6670, "BQ": 3334, "CI": 1501})
        expected = {
            "T17": ([6001, 3000, 1000], [60, 30, 10], ["AR"]),
            "T18": ([334, 334, 333], [40, 40, 40], ["AR", "BQ"]),
            "L18": ([335, 0, 168], [1, 0, 2], ["CI"]),
        }
        for key, (cents, remainders, awards) in expected.items():
            line = by_charge(report, key)
            ordered = [line["parts"][t] for t in ("AR", "BQ", "CI")]
            self.assertEqual([r["cents"] for r in ordered], cents)
            self.assertEqual([r["remainder"] for r in ordered], remainders)
            self.assertEqual(line["awards"], awards)
            self.assertEqual(sum(cents), line["cents"])
            self.assertEqual(line["residual"], len(awards))

    def test_operating_day_switch(self):
        report = decide(self.data, AT)
        for key, expected in {"T17": ("2026-09-30", "R1", "scheduled_min"),
                              "T18": ("2026-10-01", "R2", "actual_min")}.items():
            line = by_charge(report, key)
            self.assertEqual((line["service_day"], line["rule"], line["basis"]), expected)
        self.data["charge"][0]["departure"] = "2026-10-01T02:59:59Z"
        self.assertEqual(by_charge(decide(self.data, AT), "T17")["rule"], "R1")

    def test_unknown_then_confirmed_zero_without_lookahead(self):
        first, second, *_ = timeline(self.data)
        self.assertIsNone(first["allocated_cents"])
        self.assertIn("L18 MISSING BQ", first["reasons"])
        self.assertEqual(by_charge(first, "L18")["parts"]["BQ"], {"row": "M08", "weight": None})
        bq = by_charge(second, "L18")["parts"]["BQ"]
        self.assertEqual((bq["row"], bq["replaces"], bq["cents"]), ("M10", "M08", 0))
        self.assertEqual(second["reasons"], ["NOT_YET_VALID"])

    def test_absent_reading_and_all_zero_do_not_redistribute(self):
        self.data["row"].pop(0)
        report = decide(self.data, AT)
        self.assertIn("T17 MISSING AR", report["reasons"])
        self.assertIsNone(report["allocated_cents"])
        for r in self.data["row"]:
            if r["charge"] == "L18":
                r["lifts"] = "0"
        report = decide(self.data, AT)
        self.assertIn("L18 ZERO_SUM", report["reasons"])
        self.assertEqual(report["decision"], "HOLD")

    def test_expiry_changes_permission_with_identical_evidence(self):
        _, _, start, last, end = timeline(self.data)
        self.assertEqual([p["decision"] for p in (start, last, end)], ["READY", "READY", "HOLD"])
        self.assertEqual(end["reasons"], ["EXPIRED"])
        self.assertEqual(start["snapshot"], end["snapshot"])
        self.assertEqual(last["lines"], end["lines"])

    def test_equal_value_restatement_needs_fresh_warrant(self):
        before = decide(self.data, AT)
        revision = dict(self.data["row"][-1], row="M11", replaces="M10", filed="2026-10-02T11:20:00Z")
        self.data["row"].append(revision)
        self.assertEqual(decide(self.data, AT), before)
        after = decide(self.data, revision["filed"])
        self.assertEqual(before["allocated_cents"], after["allocated_cents"])
        self.assertNotEqual(before["snapshot"], after["snapshot"])
        self.assertEqual(after["reasons"], ["STALE_INPUTS"])
        self.assertEqual(after["decision"], "HOLD")

    def test_order_does_not_select_winners(self):
        before = timeline(self.data)
        for rows in self.data.values():
            rows.reverse()
        self.assertEqual(timeline(self.data), before)

    def test_duplicate_and_ambiguous_rows_rejected(self):
        for key in ("row", "charge", "town", "rule", "warrant"):
            with self.subTest(key=key):
                data = parse(evidence())
                data[key].append(data[key][0].copy())
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    decide(data, AT)
        for changes in ({"replaces": "-"}, {"replaces": "M07"}, {"filed": "2026-10-02T09:00:00Z"}):
            data = parse(evidence())
            data["row"][-1].update(changes)
            with self.assertRaisesRegex(ValueError, "revision"):
                decide(data, AT)

    def test_invalid_numbers_or_foreign_members_rejected(self):
        for changes in ({"scheduled_min": "-1"}, {"scheduled_min": "1.5"}, {"town": "ZZ"}):
            data = parse(evidence())
            data["row"][0].update(changes)
            with self.assertRaises(ValueError):
                decide(data, AT)
        self.data["charge"][1]["cents"] = "1002"
        with self.assertRaisesRegex(ValueError, "control total"):
            decide(self.data, AT)

    def test_edited_evidence_even_with_balanced_total(self):
        self.data["row"][0]["scheduled_min"] = "80"
        report = decide(self.data, AT)
        self.assertEqual(sum(report["allocated_cents"].values()), 11505)
        self.assertEqual(report["reasons"], ["STALE_INPUTS"])
        self.assertEqual(report["decision"], "HOLD")
