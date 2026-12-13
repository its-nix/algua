You are one of several expert panelists (different AI models) designing the idea-generation stage of an automated futures-research system. This is round 1 of a moderated back-and-forth: later rounds will show you the other panelists' answers. Reply with an answer only: do not edit files, run commands, browse a repo, or start other agents. Be concrete, creative and critical. Under 900 words.

GOAL
The owner wants the end of the funnel to produce trading strategies that survive live trading and make money (as personal trading, a fund, or a strategy/signal service). The owner believes the idea generator is where the edge comes from, and wants it designed as well as possible, using as many idea sources as make sense (papers, practitioner books/blogs, YouTube, Reddit, X/Twitter, forums, podcasts, anything else).

THE FUNNEL TODAY
- An LLM "idea worker" runs several times a day. Each cycle it gets one outside source (an arXiv paper or a YouTube transcript, queued by trusted fetchers), a rotating focus, and a summary of past results. It writes about 5 ideas, each a small Python rule with metadata (family, "who pays us and why", source, a few integer parameters). It cannot see market data.
- Each rule is scored on minute bars for micro E-mini S&P futures, with same-minute context from Treasury notes, crude, euro, yen, gold, copper, natural gas (Nasdaq data also owned). Train 2010-06 to 2023-11, a validation year to 2024-11, and a sealed exam 2024-11 to 2026-11 that research never reads.
- Screen: tries up to nine parameter settings, keeps the best train t-stat; pass needs t >= 2.70 plus robustness checks (most nearby settings positive, beats random entry timing, not carried by one quarter, positive in calm and volatile halves). Calibrated on synthetic fake edges: worthless ideas pass 0.73% of the time.
- Final exam: one replay on the sealed period; pass = positive sealed result and t >= 3 over all years together (about an annual Sharpe of 0.75). One attempt per idea.
- Results so far: 857 ideas, 6 screen passes (about what luck predicts), 0 exam passes. Median train t was about 0. Early lessons: reversion-after-shock and breakout ideas were worst; busy rules lose to costs; the best old idea used the overnight move.

ALREADY DECIDED (you may challenge, but say why)
- The test bench gets frozen; only the generator changes, so improvements can be attributed to it.
- Ideas will be tested on several markets (fixed market groups per idea type, scored as a risk-scaled daily portfolio), and a separate track will allow holding up to about 10 days.
- A pilot compares 100 documented-effect ideas vs 100 LLM-invented ideas, judged on the validation year, not train scores.
- The generator will see only training results averaged per idea family, never per-idea numbers and never validation or exam results. A fixed research plan (families x market groups x holding periods, equal budget per cell) replaces the rotating focus. A family is closed after clear failure (e.g. 20 ideas, none passing, mean train t below 0).

HARD LIMITS
No trading or broker access in research; the sealed period is never read; licensed market data never goes into prompts or the repo; modest budget (the owner is not yet at fund or prop-account scale).

QUESTIONS
1. Sources: which outside sources would most raise the share of real, durable edges, and which would mostly add noise? Be specific (named venues, communities, data such as COT reports, exchange notices, job posts, conference talks, broker research, regulatory filings). How should Reddit/X/forums be used, if at all?
2. Generator design: how should ideas be produced? E.g. mechanism-first ("who is forced to trade and when"), structural/flow constraints, replicating documented effects faithfully, cross-market analogues, adversarial critic agents, multiple models or personas, evolutionary recombination, human seeding. What architecture would you build?
3. Filtering before the expensive test: what cheap checks should kill weak ideas before they consume a trial (prior plausibility, capacity, cost math, duplication/correlation with past ideas, data feasibility)?
4. Learning without overfitting: given the agreed limits on feedback, how should the generator improve over time? How should we measure that a generator change truly helped?
5. Your top 5 changes, ranked by expected effect on "strategies that make money live", each with its main risk. Also name 2 things that sound attractive but you expect to fail.
