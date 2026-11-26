# MES contract and session fixtures

H1 defines an offline input for minute history and desk replay under [PRD §8](../../PRD.md#8-markets-and-data). One schedule row binds one CME trade date to its tradable interval and its selected outright. A Sunday evening open belongs to Monday's trade date. Use the exchange trade date as the session identity across feeds and lookups. A date with missing or conflicting evidence is unavailable. Never fill a calendar gap by copying a neighboring session.

## Dated instrument and prices

Use the [offline importer's](../../mes-history.md) quarterly delivery month and stored symbol. For example, March 2026 is `2026-03` / `MESH2026`, and June is `2026-06` / `MESM2026`. The November 25 fixture selects `MESZ2026` for the importer’s documented 15:30 UTC sample. A short raw symbol such as `MESH6` requires the declared delivery year at import. Keep feed-specific instrument IDs in their own namespace. A broker mapping requires separate verification before execution.

Each minute names its source outright independently of the session’s selected contract. Two delivery months can trade in the same minute. Desk replay uses the one selected for that session.

A minute covers the half-open UTC interval from its minute-start label to the next minute. Keep the original source timestamp with the bar. Open, high, low and close describe trades in the dated outright, and volume counts contracts. The minute's final values become eligible only at its end. A missing minute stays missing. The outright tick is 0.25 index points, worth $1.25 at $5 per point. [CME Micro E-mini tick and listing specifications](https://www.cmegroup.com/articles/faqs/frequently-asked-questions-micro-e-mini-equity-index-futures.html)

## Dated session clock

Use America/Chicago for the published schedule and UTC instants for comparisons. An ordinary session runs from 17:00 CT the previous evening through 16:00 CT on its trade date, with the close excluded. A dated exchange exception overrides those hours. [CME Globex trading hours change effective June 28, 2021](https://www.cmegroup.com/notices/electronic-trading/2021/06/20210621.html)

The desk deadline is the earlier of 15:00 Chicago on the trade date and the scheduled close. H1 reserves ten minutes between the last new entry and the timed exit. New entries stop at deadline minus 15 minutes, resting entries expire at minus 10, the timed exit releases at minus 5, and the flat check runs at the deadline. The first two offsets are desk fixture policy chosen for H1. Expiry leaves time to reconcile outstanding orders. An expiry timestamp alone supplies no cancellation or fill acknowledgement.

| Trade date | Dated event | Deadline UTC | New-entry cutoff | Order expiry | Timed exit | Flat check |
| --- | --- | --- | --- | --- | --- | --- |
| 2025-01-08 | Ordinary Wednesday, CST | 21:00 | 20:45 | 20:50 | 20:55 | 21:00 |
| 2025-01-09 | National Day of Mourning, equities close 08:30 CST | 14:30 | 14:15 | 14:20 | 14:25 | 14:30 |
| 2026-03-06 | Ordinary Friday, CST | 21:00 | 20:45 | 20:50 | 20:55 | 21:00 |
| 2026-03-09 | Ordinary Monday, CDT | 20:00 | 19:45 | 19:50 | 19:55 | 20:00 |

All times in the table are UTC except those explicitly labeled CST or CDT. The January exception applies specifically to U.S. equity products. CME reopened Globex at the usual time for the next trade date. [CME January 9 trading notice](https://investor.cmegroup.com/news-releases/news-release-details/cme-group-announces-trading-hours-us-national-day-mourning-honor)

## Contract change at the session boundary

The fixture adopts CME's customary U.S. equity index roll date as its desk roll date. Friday March 13, 2026 uses MESH2026. The session opening Sunday March 15 for Monday March 16 selects MESM2026. March expires March 20 and June expires June 18. Pin published dates explicitly since holiday adjustments can move expiration. [CME U.S. equity index expiration and roll table](https://www.cmegroup.com/trading/equity-index/rolldates.html)

Select the scheduled contract at session start. Switching requires a reconciled account with zero open positions, zero working orders and zero unresolved submissions. A failed check blocks the switch. A later intraday retry cannot activate the new contract. The caller must supply current account-wide facts under the execution lock when integrating this rule into an executor. These offline fixtures provide neither an account connection nor a production calendar.
