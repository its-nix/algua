"""One intraday MES idea per file. Contract: docs/research/futures-ideas.md.

Each module defines ``META`` (id = file name, family, mechanism, source, integer ``params``) and
``rule(bars, ctx, params) -> list[Candidate]`` with the ``intraday_search`` signature. Files are
never edited after scoring: a changed file is a new, counted variant.
"""
