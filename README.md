# Nightloop · Municipal transit cost allocation

The entrant licenses the original Nightloop synthetic data and code under
[Apache-2.0](LICENSE), including the synthetic data encoded in the image.
Third-party rights and notices are listed in [NOTICE](NOTICE).

**Can the three towns settle the N7 night bus at noon?** Hold it. Warrant W7
expired at 12:00 UTC. One second earlier the same 11,505 cents were eligible.
An agent can recover all four source documents through a pinned Knolo mount,
recalculate the split and explain which observation changed the decision.

This case uses fictional towns and integer cents. The entrant used OpenAI
Codex to generate the synthetic data, implement the example, write the tests
and run the Knolo tooling. No rider records or real accounts are included.

## Replay locally

Use Linux, Python 3.10+ and Node.js 22.13+ with npm. Tested with Python 3.12
and Node 24. Only the dependency install needs registry access with a cold cache.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run case
npm test
npm run verify
npm run rebuild
```

[Pin](pack/pin.json) for [files.v5](pack/files.v5)

```text
sha256     55ce81cf592032792445bb38529bfdb812f9f1315c7a738e0c0461f30c0671d8
stateRoot  sha256-0adf8612fcdb672b652c0b0154c5f4fdba87987abc95d53a28e8ae4f137ee1aa
```

`npm run verify` mounts the image over the official read-only MCP server on
stdio. It checks all four stored query bundles with the official CLI, matches
their hits to live searches, fetches the exact chunks at the pinned root,
parses their CSV blocks and compares the resulting decisions with the fixtures.
`npm run rebuild` builds from the four allowlisted Markdown files in a
temporary directory, compares the image byte for byte, then exports fresh
redacted receipts and runs verify and cite on each. Receipt IDs and timestamps
can change. No service, key, private memory or model is needed.

For a single portable check with the CLI installed above, run

```sh
./node_modules/.bin/knolo receipt verify proof/release.receipt.json --pack pack/files.v5
./node_modules/.bin/knolo receipt cite proof/release.receipt.json --pack pack/files.v5
```

For the query `noon approval expiry`, compare the [exported bundle](proof/release.receipt.json),
[raw verify output](proof/release.verify.json) and [raw cite output](proof/release.cite.json).
The CLI reports `ok: true`, `decision: allow` and `integrity: record-and-replay`.
The decision in this receipt refers to permission to read the source.
The warrant in that source governs the fictional settlement separately.

## Audit the answer

| Oct 2, 2026 UTC | Outcome | Decisive record |
| --- | --- | --- |
| 09:59:59 | HOLD | [M08](sources/meters.md) has no BQ lift reading. No batch total can be allocated. |
| 10:00:00 | HOLD | M10 confirms zero. [W7](sources/release.md) has yet to start. |
| 11:00:00–11:59:59 | READY | The complete snapshot matches W7. |
| 12:00:00 | HOLD | W7 expired. The receipt still verifies. |

[Invoices](sources/charges.md) and [compact](sources/compact.md) yield this
[cent trace](proof/allocation.json) in town code order.

| Charge | Service day · rule · weight | AR | BQ | CI | Residual cent recipients |
| --- | --- | ---: | ---: | ---: | --- |
| T17 | Sep 30 · R1 · scheduled minutes | 6,001 | 3,000 | 1,000 | AR |
| T18 | Oct 1 · R2 · actual minutes | 334 | 334 | 333 | AR, BQ |
| L18 | Oct 1 · R2 · lift uses | 335 | 0 | 168 | CI |
| **Total** | **11,505** | **6,670** | **3,334** | **1,501** | |

For T18 each share is 1,001 × 20 ÷ 60, giving 333 with remainder 40.
The two cents left go to AR and BQ even though CI appears first in the file.
At 00:40 the earlier run was still on the previous service day.

Run `python3 -B settlement.py 2026-10-02T09:59:59Z` for the incomplete
trace. Compare [all decisions](proof/decisions.json) and the [query map](proof/evidence.json).
In the test suite an equal-value replacement row invalidates the approval.
The snapshot is a digest of sorted visible inputs, including revision history.
It carries no signature. Receipt integrity cannot establish factual truth,
authenticate a board or authorize a transfer.

The locked toolchain follows [challenge #294](https://github.com/HiveForensics-AI/knolo-core/issues/294)
with box 0.1.2, MCP 0.2.4, CLI 6.2.11 and core 6.2.4. See the upstream
[mount](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/pack-share-mount.md),
[receipt](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/receipt-bundle.md)
and [citation](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/verified-answer.md) guides.
