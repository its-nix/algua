# Within-stream confirmation using a reserve for extreme losses

**Research decision.** Replace the Gaussian likelihood ratio as an offline benchmark. The proposed test can certify a positive average expected net dollar return over the observed confirmation blocks if an explicit dollar bound on tail losses holds. Scaling also needs evidence that the edge persists into the deployment regime. Neither the loss bound nor persistence has been established for MES. Keep E1 blocked on those questions and the full pipeline acceptance cases in the [first component specification](2026-11-26-futures-evidence-statistics.md). The decision here concerns the within-stream calculation in [PRD §9.5](../../PRD.md#95-the-desk-its-admission-and-the-statistics).

## What the judge would count

Freeze one executable desk policy, simulator, cost schedule, claim identity, start session and error weight before receiving its confirmation data. Number every new claim in order, including reselected winners, retries with changed recipes, new priorities and proposed sizes. Reserve αᵢ = 0.05/[i(i+1)] once. An exact replay resumes the same identity, observations, block boundaries and accumulated evidence. An abandoned allocation stays spent.

Start at one unit of evidence. Let X be actual **unclipped** modeled net dollars from five consecutive scheduled exchange sessions on the frozen desk. Replay the whole one-slot policy with joint member signals, skips and limits. Deduct variable costs and frozen overhead once, including on inactive days. Record every dollar of a gap loss in equity, drawdown and the economic estimand. The transformation below affects only statistical evidence. An unknown session invalidates continuation until the original observations are recovered. Skipping it or treating it as flat selects data. Evaluate at completed block ends from session 100 onward, counting all blocks from inception. The separate ≥100 post-freeze trades per proposed member, stability, posterior, halt forecast and later signing requirements still apply.

## Assumption, calculation and lifetime claim

Let F be everything observed across all policies, market state and selection decisions by the start of a block. Write μ = E[X | F] and assume integrability. For the fixture, freeze L = $500, r = $5 per block and λ = 0.0015 per dollar. The substantive premise is

    E[max(−L − X, 0) | F] ≤ r  for every eligible block, almost surely.

This is an upper bound on the **expected dollars below −$500**, including the probability of such a loss. Arbitrarily large losses and serial dependence are allowed if that conditional bound holds. The reserve costs $1 per session of evidence before accounting for variability. Neither a broker stop nor the $400 daily entry limit bounds a gap loss. Empirical estimates on typical sessions cannot establish the bound in a crisis or after adaptive selection.

For each block multiply evidence by G = 1 + λ(max(X, −L) − r). Its minimum is 0.2425. Since max(X, −L) = X + max(−L − X, 0), E[G | F] ≤ 1 + λμ ≤ exp(λμ). Thus the product of G multiplied by exp(−λ times the cumulative sum of μ) starts at one and is a nonnegative supermartingale. Ville's inequality bounds the probability it ever reaches 1/αᵢ by αᵢ, conditional on the stream's start history. Whenever the observable product reaches 1/αᵢ **and the cumulative sum of μ is nonpositive**, the supermartingale also reaches that threshold. Summing these error probabilities over stream indices costs at most 5% over the lifetime of the program. Shared observations, adaptive policy choice based on previous blocks, and optional stopping are covered. Fresh post-freeze observations and validity conditional on the full history are essential. Keeping λ fixed makes the claim about the ordinary unweighted sum of μ. For background on time-uniform betting methods see [Waudby-Smith and Ramdas](https://arxiv.org/abs/2010.09686).

Dividing that sum by elapsed sessions gives the average conditional expected dollars per session to date. Qualification of a future deployment policy requires a justified link between those means and its future mean. A stationary unconditional zero mean can hide a persistent, observable profitable state. Conversely a decayed policy can retain positive cumulative drift after its next-session mean reaches zero. The lifetime proof alone answers neither future-profit question.

## Offline protocol and falsifiers

Reproduce from the roadmap checkout with `uv run --frozen --offline python scripts/examples/futures_block_selection.py --seed 20261127 --trials 10000` after installing the locked dependencies. The script uses NumPy PCG64 with a distinct seed sequence per scenario, batches of 64 and independent replications. Each replication admits all eight policies to confirmation. All-pass makes false crossings observable even if blind screening would have excluded the stream. A full pipeline requiring a crossing can only remove crossings on the same frozen paths. Its power and operational delay require separate measurement.

Use the parent spec's criteria for the five-day correlated null, zero, near-zero, all-pass and adaptive nulls. Each fixture's one-sided exact 95% binomial upper limit on **any** crossing over 1,000 sessions must be ≤5%. For the $8/session persistent edge, the target is ≥50% first-stream power by session 1,000, conditional on entering confirmation. Report exact two-sided 95% intervals and a paired, counterfactual index-8 threshold for the same policy. Censor noncrossers at day 1,000 in restricted mean elapsed sessions. The economic summaries describe unhalted full-horizon modeled paths including initial equity zero. They exclude calendar time spent in prior screening. The experiments assume one trade per session and $150 overhead per 20 sessions.

- Baseline session noise is $50 SD Gaussian, with correlation 0.5 across policies. Near-zero subtracts $0.25 per session. Adaptive adds a ninth claim for the best of eight over the first 100 sessions, restarting its evidence on day 101, with the original eight still observed.
- Five-day uses the exact shock construction in 71cb43d, including reuse of the first day's common normal. Its aligned block SD is $246.81. For a centered Normal with SD s, the expected excess loss beyond L equals sφ(L/s) − LΦ(−L/s), or $1.95 here. Misaligning the block origin would require a new conditional bound.
- The skew null has independent session returns 50(1 − Exp(1)). Its five-day excess loss has expectation 50 E[(Gamma(5,1) − 15)₊] = $0.056. The heavy-tail null repeats an independent variance-standardized Student-t(3) shock over five sessions, with $25 session SD. Integrating the t survival function above $500 gives $0.80 expected excess loss per block. These two fixtures have independent policies.
- Weak adds $8/session to policy 1. Concentrated adds $800 on days 1, 101, …, 901. Decay ends the $8 premium after day 125. The latter fixtures challenge interpreting a crossing as durable profit.
- Rare loss adds $8/session to **every** policy and subtracts $4,000 with 1% probability per block, independently of Gaussian noise. True expected net dollars are zero. Its downside premium is at least $34.60 by conditioning on the crash. The $5 premise fails. The $40 sensitivity covers this mixture by the Gaussian excess-loss formula and retains a positive factor floor. Compare power at the larger reserve on the same weak paths.
- Persistent regime adds $8 or −$8 per session according to the sign of the first common shock, fixed for the entire replication. Its unconditional mean is zero. Crossing in the positive state illustrates the difference between unconditional long-run profitability and conditional evidence in one realized regime.

- Independent review suggested an exact boundary check. In this additional fixture a block returns −$750 with probability 0.02 and +$15/0.98 otherwise. Both its zero mean and $5 expected excess loss hold exactly. Independent blocks and desks make the evidence factor a mean-one fair bet.

## Results

Each row contains 10,000 independent replications. “Any” includes all admitted claims. The upper limit is pointwise per fixture. Other columns describe the predesignated first desk. DD is maximum session-close drawdown from the running peak. Dollars are raw 1,000-session P&L with one Monte Carlo standard error on the mean.

| Scenario | Any crossings | Any rate (95% upper) | First-desk crossing rate | Median day among hits | Restricted mean days | Median DD | Mean net dollars ± SE |
|---|---:|---:|---:|---:|---:|---:|---:|
| zero | 30 | 0.30% (0.41%) | 0.22% | 602.5 | 999.2 | 1,778 | -31 ± 16 |
| near_zero | 19 | 0.19% (0.28%) | 0.14% | 480.0 | 999.4 | 1,848 | -208 ± 16 |
| five_day | 182 | 1.82% (2.06%) | 1.61% | 195.0 | 987.8 | 3,755 | 0 ± 35 |
| skew | 33 | 0.33% (0.44%) | 0.27% | 675.0 | 999.1 | 1,774 | -19 ± 16 |
| adaptive | 26 | 0.26% (0.36%) | 0.22% | 510.0 | 999.0 | 1,748 | 20 ± 16 |
| weak | 9694 | 96.94% (97.22%) | 96.94% | 445.0 | 491.2 | 623 | 8,002 ± 16 |
| concentrated | 6741 | 67.41% (68.18%) | 67.41% | 545.0 | 706.6 | 1,003 | 8,030 ± 16 |
| decay | 245 | 2.45% (2.72%) | 2.43% | 420.0 | 987.0 | 1,650 | 1,009 ± 16 |
| rare_loss | 9472 | 94.72% (95.08%) | 75.19% | 510.0 | 655.4 | 4,982 | 51 ± 59 |
| heavy_tail | 48 | 0.48% (0.61%) | 0.37% | 690.0 | 998.7 | 1,744 | -9 ± 17 |
| persistent_regime | 4875 | 48.75% (49.58%) | 47.50% | 445.0 | 750.0 | 5,133 | -178 ± 82 |
| boundary | 0 | 0.00% (0.03%) | 0.00% | — | 1000.0 | 1,469 | 3 ± 15 |

The original command in 71cb43d reproduced its 6.60% correlated-null failure. Here the correlated-null upper limit is 2.06%. The two runs use different screen assumptions, horizons and looks. On the exact-boundary fixture even 200 straight winning blocks cannot reach the first threshold, so zero crossings reflect limited information, despite each factor having expectation one.

The $8 persistent edge met the conditional utility target at index 1 (96.94%, exact 95% interval 96.58–97.27%) and on the same paths at index 8 (60.68%, 59.71–61.64%). Raising r to $40 cut index-1 weak-edge power to **1.00%** and rare-loss index-1 crossings to **0.45%**. Reserving $40 consumes the entire five-session expected gain of this benchmark. Choosing the smaller reserve because it detects more profitable paths would select the assumption on its answer.

**What would disqualify the method for this desk?**

1. A plausible eligible state or loss mixture with conditional expected excess loss above the frozen reserve invalidates the proof. A single loss exceeding $500 is permitted. Evidence for a real bound would need an external, state-conditional upper envelope for tail probabilities, integrated beyond $500, including gaps, outages and joint losses. Validate against disjoint stress periods and freeze the eligible states and envelope before confirmation. Missing support leaves the result inconclusive. Using an estimated envelope with a chance of failure requires budgeting that error jointly across streams as well.
2. Persistent unobserved regimes or decay can sever the link to the **future** economic null even if every block meets its tail premise. The positive regime and concentrated-profit fixtures cross frequently. In the decay fixture the median crossing among first-desk hits occurred 295 sessions after the premium ended. Reject deployment interpretation without separate persistence, deletion and decay evidence. A screen that also rejects these strategies can cost substantial weak-edge power.
3. Unbounded, unpriced downside makes the economic null untestable uniformly with useful finite-horizon power. For any profitable fixture, mix in a sufficiently rare loss large enough to offset its mean. Over a fixed horizon almost every path can then look identical to the profitable fixture. A finite simulation or empirical percentile cannot rule out that construction. If no defensible reserve both covers plausible tail states and preserves utility, abandon this candidate.
4. This experiment isolates selection after screening. The complete blind holdout, joint desk replay with slot conflicts and inactive sessions, stability, skeptical posterior, intraday stressed halt forecast, futility and false-decay checks still require separate disjoint validation and a full pipeline run. Session-close drawdown cannot validate intraday protection. Synthetic dollars, coverage and timing carry no trading authority.

Independent review checked the supermartingale argument, the interpretation after decay, and the five-day, skew and rare-loss tail calculations. The review identified the distinction between cumulative and future drift as material and proposed the boundary fixture. The research conclusion remains conditional on premises that synthetic runs cannot verify for MES.
