Try to prove that this trading idea is broken before we spend a test on it.

The card:
$card

Only a **proven** defect counts, and only of these kinds:
- "peeks": it uses something not yet known when it trades;
- "no_data": it needs data other than one-minute prices and volume of SP, ZN, CL, NG, GC, HG, 6E, 6J since
  2010 and calendars published in advance;
- "repeat": it is the same cause, market and time as an earlier idea; give that idea's exact name;
- "not_tradable": it breaks a desk rule (enter 17:00 to 14:43 Chicago, stop and target on every trade, closed
  by 14:55);
- "contradiction": the card says two things that cannot both be true.

$desk

A card may ask for more than that in a detail; it is "no_data" only when the cause itself cannot be seen.
"Sounds unlikely", "probably traded away" and "I doubt it" are **not** defects: the test decides those.

Names of earlier ideas:
$tried

Answer with one JSON object: {"defect": null, "proof": ""} if you cannot prove one, else
{"defect": "peeks", "repeats": null, "proof": "two sentences that show it"}; for a repeat put the name in
"repeats".
