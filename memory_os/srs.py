"""Spaced-repetition logic preserved from the user's original scheduler.

The cumulative interval model is intentional: high grades increase the target
cumulative interval, and the next gap is the difference from the previous one.
A reset/step-back grade schedules the reduced interval from the review moment.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

MASTERY_HOURS = 365 * 24
GRADE_MULTIPLIERS = {3: 2.29, 4: 2.52, 5: 2.75}
STEP_BACK_DIVISOR = 2.29
MIN_TOTAL_HOURS = 1.0


@dataclass(frozen=True)
class GradeResult:
    old_total_hours: float
    new_total_hours: float
    gap_hours: float
    mastered: bool


def apply_grade(old_total_hours: float, grade: int) -> GradeResult:
    if grade not in (1, 2, 3, 4, 5):
        raise ValueError("grade must be an integer from 1 to 5")
    if old_total_hours <= 0:
        old_total_hours = MIN_TOTAL_HOURS

    if grade == 1:
        new_total = MIN_TOTAL_HOURS
    elif grade == 2:
        new_total = max(old_total_hours / STEP_BACK_DIVISOR, MIN_TOTAL_HOURS)
    else:
        new_total = old_total_hours * GRADE_MULTIPLIERS[grade]

    # Equality is a reset/step-back at the 1-hour floor, not a zero-hour gap.
    gap = new_total - old_total_hours if new_total > old_total_hours else new_total
    mastered = new_total >= MASTERY_HOURS
    return GradeResult(old_total_hours, new_total, gap, mastered)


def first_review_at(created_at: datetime | None = None) -> datetime:
    now = created_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc) + timedelta(hours=1)


def next_review_at(gap_hours: float, now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc) + timedelta(hours=max(0.0, gap_hours))
