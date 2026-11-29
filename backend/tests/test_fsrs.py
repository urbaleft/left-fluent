"""Unit tests for the pure mathematical FSRS scheduler + Triple Mastery Matrix."""

from datetime import UTC, datetime, timedelta

from app.services.fsrs import (
    FSRSCardState,
    FSRSScheduler,
    MasteryModality,
    Rating,
    SRSState,
)


def test_fsrs_initial_grades_and_retrievability() -> None:
    scheduler = FSRSScheduler()
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    card = FSRSCardState()

    again_card = scheduler.review(card, Rating.AGAIN, now=now)
    good_card = scheduler.review(card, Rating.GOOD, now=now)
    easy_card = scheduler.review(card, Rating.EASY, now=now)

    assert again_card.state == SRSState.LEARNING
    assert good_card.state == SRSState.REVIEW
    assert easy_card.state == SRSState.REVIEW
    assert again_card.stability < good_card.stability < easy_card.stability
    assert easy_card.difficulty < good_card.difficulty < again_card.difficulty

    # At elapsed_days == stability, retrievability R(S, S) must equal 0.90
    r_at_s = scheduler.retrievability(good_card.stability, good_card.stability)
    assert abs(r_at_s - 0.90) < 1e-6


def test_triple_mastery_gate_blocks_full_mastery_until_all_three_channels_verified() -> None:
    scheduler = FSRSScheduler(mastery_stability_days=14.0)
    t0 = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    card = FSRSCardState()

    # Repeatedly ace passive drills -> high stability, but NOT written/spoken verified
    for step in range(4):
        review_time = t0 + timedelta(days=step * 10)
        card = scheduler.review(
            card,
            Rating.EASY,
            modality=MasteryModality.PASSIVE,
            now=review_time,
        )

    assert card.passive_recognized is True
    assert card.written_verified is False
    assert card.spoken_verified is False
    assert card.is_triple_verified is False
    assert card.is_mastered() is False
    assert card.scheduled_days <= 21
    assert card.next_pending_modality() == MasteryModality.WRITTEN

    # Verify written production
    t_written = t0 + timedelta(days=45)
    card = scheduler.review(
        card,
        Rating.GOOD,
        modality=MasteryModality.WRITTEN,
        now=t_written,
    )
    assert card.written_verified is True
    assert card.is_mastered() is False
    assert card.next_pending_modality() == MasteryModality.SPOKEN

    # Verify live spoken production -> Triple Mastery unlocked!
    t_spoken = t0 + timedelta(days=65)
    card = scheduler.review(
        card,
        Rating.GOOD,
        modality=MasteryModality.SPOKEN,
        now=t_spoken,
    )
    assert card.spoken_verified is True
    assert card.is_triple_verified is True
    assert card.is_mastered() is True
    assert card.scheduled_days > 21


def test_lapse_in_spoken_modality_increments_lapses_and_reopens_spoken_verification() -> None:
    scheduler = FSRSScheduler()
    t0 = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    card = FSRSCardState()

    card = scheduler.review(card, Rating.GOOD, modality=MasteryModality.PASSIVE, now=t0)
    card = scheduler.review(
        card, Rating.GOOD, modality=MasteryModality.WRITTEN, now=t0 + timedelta(days=4)
    )
    card = scheduler.review(
        card, Rating.GOOD, modality=MasteryModality.SPOKEN, now=t0 + timedelta(days=10)
    )
    assert card.is_triple_verified is True

    lapsed = scheduler.review(
        card,
        Rating.AGAIN,
        modality=MasteryModality.SPOKEN,
        now=t0 + timedelta(days=20),
    )
    assert lapsed.lapses == 1
    assert lapsed.state == SRSState.RELEARNING
    assert lapsed.spoken_verified is False
    assert lapsed.is_triple_verified is False
