# False scaling and executed dollars on a synthetic one-slot futures desk

A persistent $8 scheduled-session edge cleared the 50% screen-conditional utility target at index one on both seeds. Its unconditional mean executed dollars were negative on both. A rare-loss desk with zero prospective trading edge scaled in more than 38% of incubations. The $5 downside reserve fails in that cell. These are research results for the frozen generator. The statistics acceptance item remains open.

The study ran 15 primary cells × 10,000 families × two independent master seeds. Four stress cells within each seed share innovations for paired contrasts. Each family offers eight rows, one account and one slot. The 500-session blind screen precedes the 1,000-session forward clock. Reported calendar delays start after screening; add 500 sessions for elapsed time from submission. The synthetic alternative is assigned to row zero. Only a desk whose priority gives that row the fill can score a designated true hit.

## From screen to executable dollars

Each row below has 10,000 families per seed. Slash-separated values are seed 261127 / independent reproduction 261128. False counts include each family once. The parenthesized values are exact one-sided 95% upper limits. Dollars are arithmetic means across every submitted family, including nonstarters. All dollar figures are synthetic USD.

| Cell | Formed | Admitted pilots | Family false scales (upper limit) | Mean executed net dollars |
|---|---:|---:|---:|---:|
| ordinary | 12 / 8 | 2 / 1 | 0 (0.03%) / 0 (0.03%) | -7,499 / -7,499 |
| forced | 2532 / 2635 | 410 / 392 | 0 (0.03%) / 5 (0.11%) | -7,356 / -7,355 |
| adaptive | 2554 / 2617 | 458 / 468 | 0 (0.03%) / 0 (0.03%) | -7,421 / -7,413 |
| near | 1 / 2 | 0 / 0 | 0 (0.03%) / 0 (0.03%) | -7,500 / -7,500 |
| dependent | 4627 / 4666 | 388 / 376 | 42 (0.54%) / 33 (0.44%) | -7,395 / -7,401 |
| variance | 2558 / 2645 | 286 / 270 | 13 (0.21%) / 14 (0.22%) | -7,426 / -7,422 |
| combined | 4349 / 4372 | 122 / 126 | 38 (0.50%) / 37 (0.49%) | -7,479 / -7,479 |
| heavy | 1597 / 1659 | 212 / 224 | 1 (0.05%) / 1 (0.05%) | -7,420 / -7,406 |
| gap | 2535 / 2586 | 381 / 413 | 2 (0.06%) / 5 (0.11%) | -7,353 / -7,341 |
| sparse | 0 / 0 | 0 / 0 | 0 (0.03%) / 0 (0.03%) | -7,500 / -7,500 |
| mismatch | 1582 / 1634 | 115 / 117 | 0 (0.03%) / 0 (0.03%) | -7,456 / -7,459 |
| weak | 6086 / 6012 | 6075 / 6001 | 0 (0.03%) / 0 (0.03%) | -1,260 / -1,334 |
| concentrated | 33 / 20 | 4 / 1 | 0 (0.03%) / 0 (0.03%) | -7,499 / -7,500 |
| decay | 4881 / 4807 | 697 / 770 | 6 (0.12%) / 4 (0.09%) | -7,235 / -7,221 |
| rare_loss | 7936 / 7923 | 5934 / 5882 | 3845 (39.26%) / 3851 (39.32%) | -5,701 / -5,671 |

The ordinary boundary screen rarely forms a desk. The sparse cell never reached the 100-fill checkpoint in these runs. A low family false rate with few or zero eligible desks provides little evidence about performance after admission. Adaptive replacements spend index two on a fresh winner selected at day 400. Only the new index receives subsequent evidence. Previously used accounts with unsupported forecast origins cannot admit the replacement.

## Power and calendar wait

The denominator for conditional power is every family whose designated row passed the screen. The formed denominator counts only desks led by that row. Quantiles of event days use genuine hits alone. Restricted wait assigns day 1,000 to every other family, including terminal rejections and false scales. Intervals on power are exact two-sided 95%. Brackets on means are percentile 95% intervals from 1,000 family bootstrap samples.

| Weak-edge endpoint | Seed 261127 | Seed 261128 |
|---|---:|---:|
| True scale per submission | 5,864/10,000 (58.64%, 57.67%–59.61%) | 5,790/10,000 (57.90%, 56.93%–58.87%) |
| True scale given screen pass | 5,864/8,367 (70.08%, 69.09%–71.06%) | 5,790/8,337 (69.45%, 68.45%–70.44%) |
| True scale given designated desk formed | 5,864/6,086 (96.35%, 95.85%–96.81%) | 5,790/6,012 (96.31%, 95.80%–96.77%) |
| Index 8 given screen pass, same paths | 2,695/8,367 (32.21%, 31.21%–33.22%) | 2,721/8,337 (32.64%, 31.63%–33.66%) |
| True hits by day 100 / 250 / 500 / 1,000 | 0 / 0 / 1572 / 5864 | 0 / 0 / 1592 / 5790 |
| Event-day p10 / median / p90 among hits | 426.0 / 581.0 / 811.0 | 425.5 / 576.0 / 801.0 |
| Population median wait | 761 | 771 |
| Restricted mean wait, sessions | 765 [761, 770] | 767 [762, 771] |
| Mean executed dollars | -1,260 [-1,361, -1,156] | -1,334 [-1,435, -1,237] |
| Executed dollars p10 / median / p90 | -7,500 / 1,176 / 4,534 | -7,500 / 1,050 / 4,552 |
| Families losing money | 4,423/10,000 (44.23%, 43.25%–45.21%) | 4,477/10,000 (44.77%, 43.79%–45.75%) |
| Pilot first-fill day p10 / median / p90 | 251 / 311 / 466 | 251 / 307 / 471 |
| Total fills / conflicts | 3,219,449 / 6,943 | 3,175,880 / 7,285 |
| Idle sessions of 10 million | 6,780,551 | 6,824,120 |
| Mean continuous paper dollars since freeze, formed desks | 6,803 | 6,817 |

The early no-event interval is structural. Formation occurs at day 150. The first 20 fresh five-session blocks finish at day 250, so the earliest effective scale is day 251. A nonstarter pays $7,500 over the 1,000-session ledger. The paper figure conditions on formation and observes the allocated leader continuously, including days before pilot admission and after execution stops. The execution ledger charges fees, actual flattening and a single fixed daily overhead. Scale leaves the one-contract size unchanged.

## Concentration, decay and rare losses

- **261127.** Best-5% deletion rejected 9,852/10,000 concentrated rows at the blind screen. Genuine concentrated scale was 1/145 (0.69%, 0.02%–3.78%) conditional on screening and 1/10,000 (0.01%, 0.00%–0.06%) unconditionally. Decay had zero pre-decay hits; post-decay designated scales were 6/10,000 (0.06%, 0.02%–0.13%) of all families and 6/8,355 (0.07%, 0.03%–0.16%) of designated rows still under observation at day 125. Already-formed, unpromoted desks at day 125 numbered zero; that conditional rate is undefined. Other null winners in the decay arm numbered 0. Rare-loss pilot halts numbered 3,936/5,934, with median first-binding overshoot $4,587.
- **261128.** Best-5% deletion rejected 9,889/10,000 concentrated rows at the blind screen. Genuine concentrated scale was 1/109 (0.92%, 0.02%–5.01%) conditional on screening and 1/10,000 (0.01%, 0.00%–0.06%) unconditionally. Decay had zero pre-decay hits; post-decay designated scales were 4/10,000 (0.04%, 0.01%–0.10%) of all families and 4/8,339 (0.05%, 0.01%–0.12%) of designated rows still under observation at day 125. Already-formed, unpromoted desks at day 125 numbered zero; that conditional rate is undefined. Other null winners in the decay arm numbered 0. Rare-loss pilot halts numbered 3,871/5,882, with median first-binding overshoot $4,585.

A signed loss of $5,000 occurs on an active rare-loss session with probability 0.002, alongside the other P&L. The added active drift of $10 offsets that expectation. Terminal crashes remain in account equity in full, even when the statistical score clips a block. At a fresh, flat block origin a single active crash has probability about 0.79% in five sessions. Its roughly $5,000 loss alone puts expected downside beyond −$500 well above the $5 reserve. The prospective ordinary and rare-loss edge can only fall when a liquidation fee is charged. Conversely the maximum fee of $5 per session cannot erase an $8 enabled alternative in the Gaussian and rare-gain cells. At a permanent halt or pre-entry lockout the desk cannot scale. All pure-null rows are null competitors. In the decay arm, the designated row becomes null on session 126 regardless of its earlier profit.

## Dependence and variance

Disjoint moment verification uses 1,000 families and one million scheduled sessions per cell and seed. The table uses seed 261127. SD and within-block lag-one correlation describe the allocated leader after thinning, before an account intervention. Cross-row Gaussian innovation correlation is fixed at 0.5. The dependent and combined cells use fresh independent block factors. Confidence intervals for differences resample the same family IDs together.

| Forced boundary stress | Allocated mean | Allocated SD | Within-block lag-one correlation | False-rate difference from baseline, percentage points (95% CI) |
|---|---:|---:|---:|---:|
| forced | 0.08 | 44.89 | -0.002 | reference |
| dependent | 0.08 | 44.92 | 0.396 | 0.42 [0.30, 0.56] |
| variance | 0.11 | 67.20 | -0.002 | 0.13 [0.06, 0.21] |
| combined | 0.11 | 67.24 | 0.398 | 0.38 [0.27, 0.51] |

On the first seed the disjoint weak and concentrated paths averaged $7.98 and $8.03 per scheduled session. The rare-loss path averaged −$0.03, and the mismatch stress averaged −$0.76 after its uncompensated failed fills. Achieved weak SD was about $45 after thinning. The $50 figure describes active-session Gaussian noise. A utility claim at an achieved $50 scheduled-session SD remains untested. For dependence stress, zero unconditional drift alone does not provide a conditional downside bound.

## Halt forecast and removal checks

Every forecast entry has 20,000 paths and 20,000 independent realized continuations of the same state and intervention policy. All sessions end flat, and forecast origins are aligned block boundaries. Shared activity and terminal-inclusive priority reduce each joint desk continuation to the filled leader. Estimates at identical synthetic flat origins are reused; the origins do not multiply the validation denominator. Predicted and realized values below are counts per 20,000, followed by their exact one-sided 95% upper limits.

| Seed | Starting drawdown | Stress and limits | Predicted hits (upper) | Independent hits (upper) |
|---|---:|---|---:|---:|
| 261127 | $0 | rare_loss, all | 622 (3.32%) | 615 (3.28%) |
| 261127 | $750 | combined, all | 2 (0.03%) | 4 (0.05%) |
| 261127 | $750 | combined, peak | 173 (0.98%) | 172 (0.98%) |
| 261127 | $0 | heavy, all | 4 (0.05%) | 2 (0.03%) |
| 261128 | $0 | rare_loss, all | 614 (3.28%) | 647 (3.45%) |
| 261128 | $750 | combined, all | 1 (0.02%) | 1 (0.02%) |
| 261128 | $750 | combined, peak | 184 (1.04%) | 161 (0.92%) |
| 261128 | $0 | heavy, all | 9 (0.08%) | 1 (0.02%) |

All nine flat-entry stress estimates met the 5% synthetic predictive cutoff. The rare crash can cross all three floors in one event. At $750 starting drawdown, disabling the tighter floors materially increases peak hits under combined stress. These continuations validate simulation sampling under shared modeling assumptions. They cannot establish the frequency of real gaps, the distribution of a carried open position, or protection during an outage.

The detector sensitivity was declared after the primary runs began. Two distinct partitions trained and checked its threshold. On 250 weak sessions the false alarms were
400/10,000 (one-sided upper 4.34%) and 405/10,000 (one-sided upper 4.39%).
Removal at the next quiescent point left rare-loss false scales at 3709 / 3703 per 10,000. The detector missed many genuine deteriorations. The one-sided futility benchmark has a sub-Gaussian premise and was disabled in the rare-loss sensitivity.

## Screen and conflict sensitivity

- **261127.** The paired test rejected 50/1,000 unbiased null controls and 973/1,000 controls deliberately biased by −$10/session. Replacing the primary block-normal screen with the paired block bootstrap gave weak screen-conditional power of 5,868/8,361 (70.18%, 69.19%–71.16%) and 3,858/10,000 rare-loss false scales. Doubling proposals during occupied slots added 271,550 blocked entries. Every paired desk retained its fills, P&L and scale decision.
- **261128.** The paired test rejected 48/1,000 unbiased null controls and 971/1,000 controls deliberately biased by −$10/session. Replacing the primary block-normal screen with the paired block bootstrap gave weak screen-conditional power of 5,797/8,345 (69.47%, 68.47%–70.45%) and 3,856/10,000 rare-loss false scales. Doubling proposals during occupied slots added 279,119 blocked entries. Every paired desk retained its fills, P&L and scale decision.

## Reproduction and unresolved inputs

The generator, posterior quadrature and accounting implementation landed in `c90d17e` on baseline `b436e3d`. The subsequent trace and adaptive chronology check are in the same local branch. The conditional evidence rule uses the baseline block-selection constants. The initial preregistration and mark clarification precede the first evaluation. The detector, paired-bootstrap and extra-contention analyses are separately dated supplements in the protocol. They do not independently replicate the primary families.

```bash
uv run --frozen python -m scripts.examples.futures_pipeline_sim /tmp/algua-pipeline --workers 7
uv run --frozen python -m scripts.examples.futures_pipeline_report /tmp/algua-pipeline /tmp/pipeline-results.json.gz
```

The commands preserve one compressed array file per seed and cell in the scratch directory. For a formed family, replaying `trial(seed, cell, family, forecast_ok, trace=ledger)` with `ledger = {}` retains the individual daily standalone P&Ls, continuous allocated paper series, competing proposals and daily executed ledger. Subtract $7.50 from each executed day. Use the flat-entry forecast verdict recorded for that seed (true for both measured runs).

The compressed JSON contains each seed separately, every cell's exact numerators and denominators, power intervals, delay, dollar and wait bootstrap intervals, paper and execution endpoints, per-row filters, physical stops, forecast origins, independent validations, and paired effects. Undefined conditional quantiles are null. A denominator of zero has no interval. The operating-characteristic intervals are per cell; none is simultaneous or a lifetime guarantee. [Full numerical results](2026-11-26-pipeline-results.json.gz) · [Preregistration and supplements](2026-11-26-pipeline-protocol.md)

The generator is a common activity clock with abstract P&L marks and a fixed homogeneous domain. The primary screen uses the theoretical synthetic cost/control model. There is no historical train/validation fit, real parameter-neighbour or multi-regime plateau evidence, independent venue fill/gap calibration, or validated posterior block length. The alternative truth is analytic for the enabled priority leader at aligned decision boundaries. Opposite sides are represented by row identities on abstract P&L paths. A common tick-price process for both sides, asynchronous fillability, persistent regimes and revised priorities need separate generators and truth checks. Historical support for a state-conditional downside envelope, persistence after selection, and transport of the halt forecast to MES remain unresolved. The observed rare-loss failure is sufficient to withhold statistical acceptance.
