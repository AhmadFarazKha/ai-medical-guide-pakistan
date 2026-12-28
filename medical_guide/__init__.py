"""Medical Guide AI — offline-first rule-based triage guidance agent."""
from .agent import run_agent, visit_prep_note, TriageLevel, __version__

__all__ = ["run_agent", "visit_prep_note", "TriageLevel", "__version__"]
