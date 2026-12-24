from __future__ import annotations

from .contracts import Decision, Outcome, Reason


class CompletionStrategy:
    """Bounded completion intervention (C1).

    A turn that changed project state must record a completion checkpoint
    before it may finish. The agent is corrected at most ``correction_bound``
    times; after that the turn is reported as unresolved instead of looping.
    """

    def __init__(self, correction_bound: int) -> None:
        if correction_bound < 1:
            raise ValueError("correction_bound must be positive")
        self.correction_bound = correction_bound

    def evaluate(self, *, checkpoint_consumed: bool, correction_count: int) -> Decision:
        if checkpoint_consumed:
            return Decision(Outcome.ALLOW, Reason.ALLOWED, "completion")
        if correction_count < self.correction_bound:
            return Decision(Outcome.CORRECT, Reason.AUTHORITY_MISSING, "completion")
        return Decision(Outcome.BLOCK, Reason.CORRECTION_EXHAUSTED, "completion")
