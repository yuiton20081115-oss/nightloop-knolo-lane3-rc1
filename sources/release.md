# Nightloop N7 | Noon approval expiry

One fictional board warrant applies to the sealed batch. Start is inclusive.
Expiry is exclusive. Only a complete allocation matching the approved input
snapshot can be marked READY inside the interval. At noon the same amounts
and the same evidence are on HOLD. No grace period applies.

```csv
warrant,starts,expires,snapshot
W7,2026-10-02T11:00:00Z,2026-10-02T12:00:00Z,848a1d90c066660484c041941254b188c69de560d8c73040b0f2c8406d3018cd
```

Snapshot GI42/v1 covers the roster, rules, invoices and every meter row
filed by the decision instant, including superseded rows. A correction
invalidates the old approval even if every allocated amount stays the same.
Reconcile each cent first, then check warrant W7. A changed snapshot needs
a new board decision. No calculation may issue a warrant.

This training record is synthetic. READY is a scenario outcome only.
A query receipt checks integrity. It cannot establish truth, authenticate
the board or move funds.
