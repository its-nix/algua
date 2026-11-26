# Stage 0 cost and data evidence

Use [PRD §§3, 8 and 18](../PRD.md) for payment authority, MES data scope and
sequencing. Keep invoices, provider exports, account records and licensed data
in private storage. The owner approves each payment.

| Gate | Evidence to verify privately |
| --- | --- |
| VPS monthly spend | Match the billed service to the research host. Record the service period, amount paid including tax and credits, monthly USD equivalent, and Algua's share if the host is shared. Record the next renewal price separately. |
| LLM monthly spend | For the same month, reconcile subscriptions and metered usage across providers. Distinguish prepaid credit purchases from consumption. Identify Algua usage on shared plans and leave unsupported allocations unknown. |
| IBKR account and live feed | Verify account approval, settled funding, current MES margin capacity, US futures permissions, paper access and the CME real-time entitlement. Verify a timestamped real-time observation for the intended MES expiry on the paper feed. |
| Databento history | Use the [session quote command](../mes-history.md#pre-purchase-coverage-and-cost) to check per-contract MES minute counts and estimated cost for the intended dates against the PRD's $200 cap. Any purchase needs separate owner approval. Before paper, compare normalized historical and IBKR bars for matching contracts and sessions. |

Date each observation and distinguish billed amounts, estimates and unknowns.
The PRD's $150/month running cost is a scenario assumption. Recheck deployment
state immediately before cutover as required by PRD §20.
