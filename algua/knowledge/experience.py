"""Pure renderer for an optional consolidated campaign-feedback note.

The ``negative_results`` and ``idea_attempts`` tables are the authority; retrieve them with
``research knowledge search``. This module only renders a derived Markdown view for a human to
read and writes nothing itself.
"""

from __future__ import annotations

import json

from algua.knowledge.frontmatter import render_doc


def render_campaign_experience(scorecard: dict) -> str:
    """Consolidate lifetime family notes in the existing experience domain. Pure; no KB writes.

    This derived view is advisory, never a second ledger. Evidence IDs resolve in the same
    registry as the supplied scorecard; preserve that registry's provenance alongside the note.
    """
    parts = ["# Campaign feedback\n\nAdvisory lifetime history. Claims are attempt slots, "
             "not independent statistical trials. Negative logs are context, not alpha verdicts.\n"]
    ideas = scorecard["hypotheses"]
    for family in sorted({i["history_key"] for i in ideas}):
        ids = {i["id"] for i in ideas if i["history_key"] == family}
        counts = scorecard["by_family"].get(family, {})
        parts.append(f"## {family}\n\n```json\n"
                     + json.dumps(counts, sort_keys=True, indent=2) + "\n```\n")
        for a in scorecard["attempts"]:
            if a["idea_id"] in ids:
                assessment = a.get("reported_falsification_assessment", "unknown")
                parts.append(f"- {a['evidence_id']} (ideas:{a['idea_id']}): "
                             f"{a['outcome'] or 'unfinished'} — {a['reason'] or 'no conclusion'}; "
                             f"reported_empirical={assessment} "
                             f"(worker-reported); evidence_ref={a['evidence_ref']}\n")
        for n in scorecard["negative_results"]:
            if ids.intersection(n.get("idea_ids", [])):
                parts.append(f"- {n['evidence_id']} (context): {n['reason']}\n")
    # Keep unattached notes visible rather than inventing a family for them.
    parts.append("## Negative-result context\n")
    for n in scorecard["negative_results"]:
        parts.append(f"- {n['evidence_id']}: {n['verdict']} — {n['reason']}\n")
    return render_doc({"type": "campaign-feedback", "scope": "lifetime", "advisory": True},
                      "\n".join(parts))
