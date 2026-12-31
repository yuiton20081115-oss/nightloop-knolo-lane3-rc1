# Nightloop N7 | Lift meter attestation

Each row is a recorded observation for one charge and one municipality.
A dash means the field does not apply. A question mark is a missing
reading. Zero is an observed count. All measures are nonnegative integers.
Only the field selected by the applicable rule supplies the weight.

```csv
row,charge,town,scheduled_min,actual_min,lifts,filed,replaces
M01,T17,AR,60,49,-,2026-10-02T09:00:00Z,-
M02,T17,BQ,30,38,-,2026-10-02T09:00:00Z,-
M03,T17,CI,10,13,-,2026-10-02T09:00:00Z,-
M04,T18,CI,30,20,-,2026-10-02T09:00:00Z,-
M05,T18,BQ,20,20,-,2026-10-02T09:00:00Z,-
M06,T18,AR,10,20,-,2026-10-02T09:00:00Z,-
M07,L18,AR,-,-,2,2026-10-02T09:00:00Z,-
M08,L18,BQ,-,-,?,2026-10-02T09:00:00Z,-
M09,L18,CI,-,-,1,2026-10-02T09:00:00Z,-
M10,L18,BQ,-,-,0,2026-10-02T10:00:00Z,M08
```

Filter by filed time inclusive. For a charge and town, a later observation
must refer to the immediately preceding row and have a strictly later time.
Keep earlier observations for historical replay. At 09:59:59 the BQ reading
M08 is unknown. At 10:00:00 M10 confirms zero. Do not backfill the zero.
An absent town, an unknown selected reading or zero total weight holds that
entire charge and blocks the batch. Never distribute among just the known towns.
