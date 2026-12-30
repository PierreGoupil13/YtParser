"""Structured results produced by the shared planning preparation."""

from dataclasses import dataclass

from ytparser.core.models import Tracklist
from ytparser.core.refine import Refinement


@dataclass(frozen=True, slots=True)
class PreparedPlan:
    """Planning data independent from CLI output and HTTP transport."""

    title: str
    duration: float
    source: str
    tracklist: Tracklist
    original_tracklist: Tracklist | None = None
    refinements: tuple[Refinement, ...] = ()
    warnings: tuple[str, ...] = ()

    def as_boundaries(self) -> tuple["RefinedBoundary", ...]:
        """Return the origin/proposal/method details used by future API clients."""
        return tuple(
            RefinedBoundary(
                track=refinement.track,
                original=refinement.original,
                proposed=refinement.refined,
                method=refinement.method,
                warning=refinement.review_reason,
            )
            for refinement in self.refinements
        )


@dataclass(frozen=True, slots=True)
class RefinedBoundary:
    track: int
    original: float
    proposed: float
    method: str
    warning: str | None


def preserve_corrections(prepared: PreparedPlan, corrected: Tracklist) -> PreparedPlan:
    """Keep source, origin and refinement details while replacing the current tracklist."""
    return PreparedPlan(
        title=prepared.title,
        duration=prepared.duration,
        source=prepared.source,
        tracklist=corrected,
        original_tracklist=prepared.original_tracklist,
        refinements=prepared.refinements,
        warnings=prepared.warnings,
    )
