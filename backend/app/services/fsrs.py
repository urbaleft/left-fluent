"""Pure Mathematical FSRS Engine coupled with the Triple Mastery Matrix.

Implements the Free Spaced Repetition Scheduler (FSRS v4.5/v5 power-law forgetting curve)
in deterministic, strictly typed Python without external runtime dependencies.

Triple Mastery Invariant (`SPEC.md` §4.4):
An item NEVER achieves definitive mastery (`is_mastered == True`) solely via passive recognition.
It must verify all three production/comprehension states:
  1. `passive_recognized`  (comprehended in listening/reading)
  2. `written_verified`    (accurately produced in writing)
  3. `spoken_verified`     (naturally deployed in live spoken conversation)
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import IntEnum, StrEnum
import math


class Rating(IntEnum):
    """Standard FSRS review grades."""

    AGAIN = 1
    HARD = 2
    GOOD = 3
    EASY = 4


class SRSState(StrEnum):
    """Card lifecycle states."""

    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


class MasteryModality(StrEnum):
    """Verification channels for the Triple Mastery Matrix."""

    PASSIVE = "passive"
    WRITTEN = "written"
    SPOKEN = "spoken"


# Calibrated FSRS v4.5 default 17-parameter vector (w0..w16)
DEFAULT_FSRS_WEIGHTS: tuple[float, ...] = (
    0.4872,  # w0: initial stability Again
    1.4003,  # w1: initial stability Hard
    3.7145,  # w2: initial stability Good
    13.8206, # w3: initial stability Easy
    5.1618,  # w4: initial difficulty base
    1.2298,  # w5: initial difficulty grade slope
    0.8975,  # w6: difficulty delta rate
    0.0310,  # w7: difficulty mean reversion weight
    1.6474,  # w8: recall stability growth exponent
    0.1367,  # w9: stability saturation power
    1.0461,  # w10: retrievability gain factor
    2.1072,  # w11: post-lapse stability base
    0.0793,  # w12: post-lapse difficulty exponent
    0.3246,  # w13: post-lapse stability exponent
    1.5870,  # w14: post-lapse retrievability factor
    0.2272,  # w15: Hard penalty multiplier
    2.8755,  # w16: Easy bonus multiplier
)

FSRS_DECAY: float = -0.5
FSRS_FACTOR: float = 19.0 / 81.0  # Ensures R(S, S) == 0.90


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


@dataclass(frozen=True, slots=True)
class FSRSCardState:
    """Immutable snapshot of an item's FSRS memory state + Triple Mastery Matrix."""

    stability: float = 0.0
    difficulty: float = 0.0
    elapsed_days: int = 0
    scheduled_days: int = 0
    reps: int = 0
    lapses: int = 0
    state: SRSState = SRSState.NEW
    last_review: datetime | None = None
    next_review: datetime | None = None

    passive_recognized: bool = False
    passive_recognized_at: datetime | None = None
    written_verified: bool = False
    written_verified_at: datetime | None = None
    spoken_verified: bool = False
    spoken_verified_at: datetime | None = None

    @property
    def is_triple_verified(self) -> bool:
        """True only when passive, written, and live spoken mastery are all verified."""
        return (
            self.passive_recognized
            and self.written_verified
            and self.spoken_verified
        )

    def is_mastered(self, min_stability_days: float = 14.0) -> bool:
        """Definitive mastery requires consolidated FSRS stability AND Triple Verification."""
        return (
            self.state == SRSState.REVIEW
            and self.stability >= min_stability_days
            and self.is_triple_verified
        )

    def next_pending_modality(self) -> MasteryModality:
        """Return the highest-priority unverified modality for active session routing."""
        if not self.passive_recognized:
            return MasteryModality.PASSIVE
        if not self.written_verified:
            return MasteryModality.WRITTEN
        if not self.spoken_verified:
            return MasteryModality.SPOKEN
        return MasteryModality.SPOKEN


class FSRSScheduler:
    """Pure mathematical FSRS scheduler coupled with Triple Mastery verification."""

    def __init__(
        self,
        *,
        weights: tuple[float, ...] = DEFAULT_FSRS_WEIGHTS,
        request_retention: float = 0.90,
        maximum_interval_days: int = 3650,
        mastery_stability_days: float = 14.0,
    ) -> None:
        if len(weights) != 17:
            raise ValueError("FSRS weight vector must contain exactly 17 parameters.")
        if not (0.70 <= request_retention <= 0.99):
            raise ValueError("request_retention must be between 0.70 and 0.99.")
        self.w = weights
        self.request_retention = request_retention
        self.maximum_interval_days = maximum_interval_days
        self.mastery_stability_days = mastery_stability_days

    @staticmethod
    def retrievability(elapsed_days: float, stability: float) -> float:
        """Compute probability of recall R(t, S) in [0.0, 1.0]."""
        if stability <= 0.0:
            return 0.0
        if elapsed_days <= 0.0:
            return 1.0
        return float((1.0 + FSRS_FACTOR * (elapsed_days / stability)) ** FSRS_DECAY)

    def next_interval(self, stability: float) -> int:
        """Convert memory stability S into scheduled interval I(S) for target retention."""
        if stability <= 0.0:
            return 1
        raw_interval = (stability / FSRS_FACTOR) * (
            (self.request_retention ** (1.0 / FSRS_DECAY)) - 1.0
        )
        return int(_clamp(round(raw_interval), 1, self.maximum_interval_days))

    def _init_stability(self, rating: Rating) -> float:
        return max(0.1, self.w[int(rating) - 1])

    def _init_difficulty(self, rating: Rating) -> float:
        raw_d = self.w[4] - self.w[5] * (int(rating) - 3)
        return _clamp(raw_d, 1.0, 10.0)

    def _next_difficulty(self, current_d: float, rating: Rating) -> float:
        delta_d = -self.w[6] * (int(rating) - 3)
        d_prime = current_d + delta_d
        mean_reverted = self.w[7] * self._init_difficulty(Rating.GOOD) + (1.0 - self.w[7]) * d_prime
        return _clamp(mean_reverted, 1.0, 10.0)

    def _next_recall_stability(
        self,
        d: float,
        s: float,
        r: float,
        rating: Rating,
    ) -> float:
        hard_penalty = self.w[15] if rating == Rating.HARD else 1.0
        easy_bonus = self.w[16] if rating == Rating.EASY else 1.0
        growth = (
            math.exp(self.w[8])
            * (11.0 - d)
            * (s ** (-self.w[9]))
            * (math.exp((1.0 - r) * self.w[10]) - 1.0)
            * hard_penalty
            * easy_bonus
        )
        return max(0.1, s * (1.0 + growth))

    def _next_forget_stability(self, d: float, s: float, r: float) -> float:
        s_forget = (
            self.w[11]
            * (d ** (-self.w[12]))
            * (((s + 1.0) ** self.w[13]) - 1.0)
            * math.exp((1.0 - r) * self.w[14])
        )
        return _clamp(s_forget, 0.1, max(0.1, s))

    def _apply_modality_verification(
        self,
        card: FSRSCardState,
        rating: Rating,
        modality: MasteryModality | None,
        reviewed_at: datetime,
    ) -> FSRSCardState:
        """Update Triple Mastery Matrix flags based on verified modality performance."""
        if modality is None:
            return card

        # Solid production/recognition (Good or Easy) verifies the modality
        if rating in (Rating.GOOD, Rating.EASY):
            if modality == MasteryModality.PASSIVE and not card.passive_recognized:
                return replace(
                    card,
                    passive_recognized=True,
                    passive_recognized_at=reviewed_at,
                )
            if modality == MasteryModality.WRITTEN and not card.written_verified:
                return replace(
                    card,
                    written_verified=True,
                    written_verified_at=reviewed_at,
                )
            if modality == MasteryModality.SPOKEN and not card.spoken_verified:
                return replace(
                    card,
                    spoken_verified=True,
                    spoken_verified_at=reviewed_at,
                )
        elif rating == Rating.AGAIN:
            # A complete lapse in written or spoken production re-opens verification for that channel
            if modality == MasteryModality.WRITTEN and card.written_verified:
                return replace(card, written_verified=False, written_verified_at=None)
            if modality == MasteryModality.SPOKEN and card.spoken_verified:
                return replace(card, spoken_verified=False, spoken_verified_at=None)

        return card

    def review(
        self,
        card: FSRSCardState,
        rating: Rating,
        *,
        modality: MasteryModality | None = None,
        now: datetime | None = None,
    ) -> FSRSCardState:
        """Compute the next FSRS state and Triple Mastery Matrix snapshot."""
        reviewed_at = now or datetime.now(UTC)

        if card.last_review is not None and card.state != SRSState.NEW:
            delta_seconds = max(0.0, (reviewed_at - card.last_review).total_seconds())
            elapsed_days = int(delta_seconds // 86400)
            exact_elapsed = delta_seconds / 86400.0
        else:
            elapsed_days = 0
            exact_elapsed = 0.0

        # 1. First-time card exposure
        if card.state == SRSState.NEW:
            stability = self._init_stability(rating)
            difficulty = self._init_difficulty(rating)
            lapses = card.lapses

            if rating == Rating.AGAIN:
                next_state = SRSState.LEARNING
                scheduled_days = 0
                next_due = reviewed_at + timedelta(minutes=5)
            elif rating == Rating.HARD:
                next_state = SRSState.LEARNING
                scheduled_days = 0
                next_due = reviewed_at + timedelta(minutes=15)
            else:
                next_state = SRSState.REVIEW
                scheduled_days = self.next_interval(stability)
                next_due = reviewed_at + timedelta(days=scheduled_days)
        else:
            # 2. Existing card in LEARNING / REVIEW / RELEARNING
            r = self.retrievability(exact_elapsed, card.stability)
            difficulty = self._next_difficulty(card.difficulty, rating)

            if rating == Rating.AGAIN:
                stability = self._next_forget_stability(card.difficulty, card.stability, r)
                lapses = card.lapses + 1
                next_state = (
                    SRSState.RELEARNING if card.state == SRSState.REVIEW else SRSState.LEARNING
                )
                scheduled_days = 0
                next_due = reviewed_at + timedelta(minutes=10)
            else:
                stability = self._next_recall_stability(
                    card.difficulty, card.stability, r, rating
                )
                lapses = card.lapses
                next_state = SRSState.REVIEW
                scheduled_days = self.next_interval(stability)

                # Triple-Mastery Gate: cap very long intervals (> 21d) until all 3 modalities are verified
                updated_preview = self._apply_modality_verification(
                    card, rating, modality, reviewed_at
                )
                if not updated_preview.is_triple_verified and scheduled_days > 21:
                    scheduled_days = 21

                next_due = reviewed_at + timedelta(days=scheduled_days)

        updated = replace(
            card,
            stability=round(stability, 4),
            difficulty=round(difficulty, 4),
            elapsed_days=elapsed_days,
            scheduled_days=scheduled_days,
            reps=card.reps + 1,
            lapses=lapses,
            state=next_state,
            last_review=reviewed_at,
            next_review=next_due,
        )
        return self._apply_modality_verification(updated, rating, modality, reviewed_at)
