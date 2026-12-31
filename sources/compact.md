# Nightloop N7 | Service clock and residual tie

The imaginary Glass Inlet compact shares a night bus across three invented
municipalities. All amounts are whole fictional cents. All clocks are UTC.
The two rule rows below govern a closed invoice batch. No taxes or credits.

```csv
town,municipality
AR,Alder Reach
BQ,Birch Quay
CI,Cinder Isle
```

```csv
rule,from_day,traction,access
R1,2026-01-01,scheduled_min,lifts
R2,2026-10-01,actual_min,lifts
```

The service day begins at 03:00:00 inclusive. Subtract three hours from
departure before selecting the date. Apply the latest from_day on or before
that date. Runs in the first three hours of October 1 still use R1.
Traction pays for the vehicle run. Access pays for lift availability weighted
by recorded boardings that used the lift.

Allocate each charge separately. For each town divide cents times its weight
by the sum of the three weights. Start with the integer quotients. Award the
remaining cents one each in descending order of integer division remainder.
Break ties by ascending town code (AR, BQ, CI), regardless of file order.
Even a balanced total needs the independent release check.
