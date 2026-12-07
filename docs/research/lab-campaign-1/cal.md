# Calendar, event, and flow timing

The final `algua lab report` rejected all 10 hypotheses at 225 global trials. This campaign
contributed 10 base trials and 20 parameter neighbours. Sharpe ratios are annualized and net of
the lab's trading costs. Alpha uses the lab's SPY close-to-close benchmark in all modes.

| ID | Mechanism | Source | Verdict | Train Sharpe | Train alpha t | Validation Sharpe | Placebo p | Failed checks |
|---|---|---|---|---:|---:|---:|---:|---|
| `cal_halloween` | Equity demand returns after summer vacations. | [Bouman & Jacobsen (2002)](https://doi.org/10.1257/000282802762024683) | Rejected | 0.689 | 2.25 | 1.521 | 0.0099 | Deflated Sharpe |
| `cal_pre_fomc` | Hold SPY overnight as uncertainty falls ahead of scheduled Fed decisions. | [Lucca & Moench (2015)](https://www.newyorkfed.org/research/staff_reports/sr512.html), [Ai & Bansal (2018)](https://www.nber.org/papers/w22527), [Fed schedule](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm), [historical archive](https://www.federalreserve.gov/monetarypolicy/fomc_historical.htm) | Rejected | 0.373 | 1.78 | 0.523 | 0.0099 | Train alpha t, deflated Sharpe |
| `cal_turn_of_month` | Buy equities as institutional selling to fund month-end payments subsides. | [Lakonishok & Smidt (1988)](https://doi.org/10.1093/rfs/1.4.403), [Etula et al.](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2528692) | Rejected | 0.271 | 0.13 | 0.459 | 0.2475 | Train alpha t, placebo, deflated Sharpe, validation |
| `cal_treasury_extension` | Hold long Treasury duration against short maturities ahead of index tracker demand. | [Bloomberg Barclays index methodology (2017)](https://data.bloomberglp.com/professional/sites/10/2017/03/Index-Methodology-2017-03-17-FINAL-FINAL.pdf#page=54) | Rejected | -0.126 | -0.27 | 0.296 | 0.5050 | 2× cost, train alpha t, placebo, plateau, deflated Sharpe |
| `cal_january_tax_rebound` | Buy small versus large caps as year-end tax-loss selling ends. | [Poterba & Weisbenner (2001)](https://www.nber.org/papers/w6616), Keim (1983) | Rejected | -0.053 | -0.32 | -0.535 | 0.4356 | 2× cost, train alpha t, placebo, plateau, deflated Sharpe, validation |
| `cal_preholiday` | Buy SPY intraday as shorts cover ahead of scheduled market holidays. | [Ariel (1990)](https://doi.org/10.1111/j.1540-6261.1990.tb03731.x) | Rejected | -0.212 | -1.53 | 0.751 | 0.5248 | 2× cost, train alpha t, placebo, plateau, deflated Sharpe |
| `cal_option_expiry` | Hold equities while dealers unwind short-stock options hedges into monthly expiry. | [Stivers & Sun (2013)](https://doi.org/10.1016/j.jbankfin.2013.07.030) | Rejected | -0.031 | -2.02 | -0.100 | 0.9505 | 2× cost, train alpha t, placebo, deflated Sharpe, validation |
| `cal_quarter_window_dressing` | Fade sector winners after fund reporting demand passes at quarter-end. | [Brown et al. (2017)](https://doi.org/10.1016/j.jbankfin.2017.05.013) | Rejected | -0.604 | -3.23 | 0.249 | 1.0000 | 2× cost, train alpha t, placebo, plateau, deflated Sharpe |
| `cal_weekend_bad_news` | Short the regular weekend gap to capture markdowns from adverse off-hours news. | [French (1980)](https://doi.org/10.1016/0304-405X(80)90021-5) | Rejected | -0.980 | -4.33 | -1.316 | 0.5050 | 2× cost, train alpha t, placebo, plateau, deflated Sharpe, validation |
| `cal_overnight_tug` | Fade persistent overnight sector winners in the following intraday session. | [Lou, Polk & Skouras (2019)](https://eprints.lse.ac.uk/87481/7/Polk_Tug%20of%20War.pdf) | Rejected | -1.224 | -6.96 | -3.669 | 0.0099 | 2× cost, train alpha t, plateau, deflated Sharpe, validation |

## Lessons

- Halloween showed the strongest evidence, with positive validation and train alpha t of 2.25.
  Deflated Sharpe of 0.794 fell short of 0.95. The validation window contains only two winter
  seasons. A cross-market test tied to local participation or flows would test the vacation mechanism
  directly.
- The scheduled FOMC overnight proxy beat the timing placebo but fell short on train alpha and
  deflated Sharpe. Timestamped quotes could isolate the original pre-announcement window and test
  whether the drift accrues after the open, which this proxy omits.
- Seven hypotheses failed cost stress, including the sector overnight-to-intraday reversal despite its
  strong gross timing placebo. Gross timing evidence can coexist with a negative net result.
- The date-only proxies for Treasury index extensions, option expiry, fund disclosures, and tax
  selling all missed the train alpha gate. Observed duration changes, dealer exposure, fund
  holdings, or realized-loss pressure would identify which assets are actually exposed to the
  proposed flows.
- All ten passed the lab causality check and 40 additional prefix comparisons across selected
  dates. All 237 active FOMC decisions mapped to the scheduled next session. The 13 traded ETFs
  had zero duplicate consecutive open/close/volume triplets, zero OHLC range violations, and zero
  zero-volume or missing-forward bars on active legs. SPY's fixed identity avoids ranking ETFs
  selected with hindsight for Halloween. The fixed ETF universe still limits broader inference.

## Lab finding

Forced reruns undercount multiplicity. The [base insert](../../../algua/lab/runner.py#L109) replaces
the row for an identical variant and the [neighbour insert](../../../algua/lab/runner.py#L116)
ignores duplicates. Writing the same synthetic base and two neighbours into a temporary ledger
twice left its count at three. Record each scoring attempt under its own identity while keeping the
variant key for unchanged-code detection. This campaign scored each variant once.
