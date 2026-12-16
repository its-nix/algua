Does this code trade what the card says? Look for a different hour, market, direction, condition, stop, target or
exit, and for a use of bars after the minute that decides. Minute 0 is 17:00 Chicago, 420 is 00:00, 930 is
08:30, 1260 is 14:00.

These are **not** differences: style, a detail the card leaves open, anything the desk does by itself (below), and
a stand-in named in a `# DIFFERS:` comment that keeps the cause, the hour, the market and the direction.

$desk

The card:
$card

The code:
```python
$code
```

Answer with one JSON object: {"faithful": true, "difference": ""} or {"faithful": false, "difference": "what the
card says, and what the code does instead"}.
