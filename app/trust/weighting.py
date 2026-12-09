"""The weight formula, its constants and the precedence order (BR-U3-3; FR-6.1 to FR-6.4).

Pure and the ONLY place weights are computed (BR-U3-3.1, US-6.2). Change a constant in
`WeightConfig` and the help page, the startup recompute and retrieval all follow it.
"""

from dataclasses import dataclass

from app.sources.enums import SourceKind


@dataclass(frozen=True)
class WeightConfig:
    """business-rules.md 3.2 (Q4: A, Q5: A, Q6: A)."""

    base: float = 1.0
    upvote_bonus: float = 0.5
    upvote_half: float = 5.0  # upvotes that give half the bonus
    flag_bonus: float = 0.25
    flag_half: float = 3.0
    endorse_bonus: float = 0.5
    agreement_span: float = 1.0  # agreement moves the weight by span * (A - prior)
    agreement_prior: float = 0.5
    agreement_strength: float = 4.0
    professor_weight: float = 3.0

    @property
    def min_note_weight(self) -> float:
        return self.base - self.agreement_span * self.agreement_prior

    @property
    def max_note_weight(self) -> float:
        return (self.base + self.upvote_bonus + self.flag_bonus + self.endorse_bonus
                + self.agreement_span * (1 - self.agreement_prior))


DEFAULT_WEIGHT_CONFIG = WeightConfig()


@dataclass(frozen=True)
class WeightInputs:
    """Counts read from the trust tables for one source (domain-entities 3.1)."""

    kind: SourceKind
    upvotes: int = 0
    flags: int = 0
    endorsed: bool = False
    agreed: int = 0
    comparisons: int = 0

    def __post_init__(self) -> None:
        if min(self.upvotes, self.flags, self.agreed, self.comparisons) < 0:
            raise ValueError("Counts can't be negative")
        if self.agreed > self.comparisons:
            raise ValueError("agreed can't exceed comparisons")


def smoothed_score(positives: float, total: float, prior_mean: float,
                   prior_strength: float) -> float:
    """(positives + prior_mean * prior_strength) / (total + prior_strength).

    Equals `prior_mean` when `total` is 0, and lies between `prior_mean` and
    `positives / total` otherwise.
    """
    if prior_strength <= 0:
        raise ValueError("prior_strength must be positive")
    if positives < 0 or total < positives:
        raise ValueError("Need 0 <= positives <= total")
    return (positives + prior_mean * prior_strength) / (total + prior_strength)


def compute_weight(inputs: WeightInputs, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float:
    """BR-U3-3.1. Instructor material is fixed; notes and website sources use the formula."""
    if inputs.kind is SourceKind.professor_material:
        return config.professor_weight
    upvotes = smoothed_score(inputs.upvotes, inputs.upvotes, 0.0, config.upvote_half)
    flags = smoothed_score(inputs.flags, inputs.flags, 0.0, config.flag_half)
    endorsed = 1.0 if inputs.endorsed else 0.0
    agreement = smoothed_score(inputs.agreed, inputs.comparisons, config.agreement_prior,
                               config.agreement_strength)
    return (config.base + config.upvote_bonus * upvotes + config.flag_bonus * flags
            + config.endorse_bonus * endorsed
            + config.agreement_span * (agreement - config.agreement_prior))


def initial_weight(kind: SourceKind, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float:
    """The weight of a new source with no signals (1.0 for notes, 3.0 for instructor material)."""
    return compute_weight(WeightInputs(kind=kind), config)


def normalized_weight(weight: float, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float:
    """Map the weight range [min note weight, professor weight] onto [0, 1] (BR-U3-4.6)."""
    low, high = config.min_note_weight, config.professor_weight
    return min(1.0, max(0.0, (weight - low) / (high - low)))


def upvote_score(upvotes: int, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float:
    return smoothed_score(upvotes, upvotes, 0.0, config.upvote_half)


def precedence_rank(kind: SourceKind, endorsed: bool, in_majority: bool,
                    slides_flagged: bool, upvote: float) -> tuple[bool, bool, bool, bool, float]:
    """FR-6.1 order as a sort key; higher sorts first (use `sorted(..., reverse=True)`).

    Lexicographic, so a higher category always wins regardless of the lower ones (BR-U3-3.7).
    """
    return (kind is SourceKind.professor_material, endorsed, in_majority, slides_flagged,
            upvote)


PRECEDENCE = (
    "Instructor material",
    "Notes endorsed by course staff",
    "What most notes say (the majority version)",
    "Notes classmates marked as matching the posted slides",
    "Upvotes",
)


def _num(value: float) -> str:
    return str(float(value))


def _count(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def ranking_lines(config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> tuple[str, ...]:
    """Plain-language description of the formula for the help page (FR-6.4, US-6.1)."""
    return (
        f"Every note starts with a trust weight of {_num(config.base)}.",
        f"Upvotes add up to {_num(config.upvote_bonus)}. {_count(config.upvote_half)} upvotes give "
        "half of that, so a few early votes can't swing a note.",
        f"\"Matches the posted slides\" flags add up to {_num(config.flag_bonus)}; "
        f"{_count(config.flag_half)} flags give half of that.",
        f"An endorsement from course staff adds {_num(config.endorse_bonus)}.",
        "When notes disagree on a fact, notes that match the majority version gain a little "
        "trust and notes that don't lose a little. One comparison moves a note by at most "
        f"{_num(_one_comparison_effect(config))}.",
        f"Note weights stay between {_num(config.min_note_weight)} and "
        f"{_num(config.max_note_weight)}. "
        f"Instructor material always has {_num(config.professor_weight)}, above every note.",
        "Course website pages are weighted like notes.",
        "Weights are calculated by fixed rules in code, never by the AI.",
    )


def _one_comparison_effect(config: WeightConfig) -> float:
    moved = smoothed_score(1, 1, config.agreement_prior, config.agreement_strength)
    return round(config.agreement_span * (moved - config.agreement_prior), 3)


SEARCH_LINE = ("Search ranks passages mostly by how relevant they are to the question; "
               "trust only breaks near-ties, so a trusted but off-topic note can't outrank a "
               "relevant one.")
