"""When the agent wakes up next."""

from datetime import datetime, time, timedelta

from app.deps import Deps
from app.domain.models import BloodRequest
from app.localtime import LOCAL_TZ, local_date, to_utc


def next_check(req: BloodRequest, deps: Deps) -> datetime:
    """The normal pause between checks, but never later than the deadline."""
    now = deps.clock.now()
    pause = timedelta(minutes=deps.recruitment.wait_minutes[req.urgency])
    return min(now + _demo_speed(pause, deps), max(req.deadline, now))


def reconfirm_time(req: BloodRequest, deps: Deps) -> datetime:
    """The evening before the deadline, or soon when there is little time (OQ-10)."""
    cfg = deps.recruitment
    now = deps.clock.now()
    day_before = local_date(req.deadline) - timedelta(days=1)
    evening = to_utc(datetime.combine(day_before, time(cfg.reconfirm_hour_local), LOCAL_TZ))
    short_notice = req.deadline - now <= timedelta(hours=cfg.reconfirm_short_notice_hours)
    if short_notice or evening <= now:
        at = now + timedelta(minutes=cfg.reconfirm_short_delay_minutes)
    else:
        at = evening
    latest = req.deadline - timedelta(minutes=cfg.reconfirm_latest_before_minutes)
    return now + _demo_speed(max(min(at, latest) - now, timedelta(0)), deps)


def reconfirm_timeout(req: BloodRequest, deps: Deps) -> datetime:
    """How long donors can answer the reconfirmation question."""
    now = deps.clock.now()
    window = timedelta(minutes=deps.recruitment.reconfirm_window_minutes)
    return min(now + _demo_speed(window, deps), max(req.deadline, now))


def next_allowed_send_time(at: datetime, deps: Deps) -> datetime:
    """Place for quiet hours. They are not used until OQ-20 is decided."""
    return at


def _demo_speed(pause: timedelta, deps: Deps) -> timedelta:
    """Shorten pauses for a live demo on AWS, where the clock cannot be accelerated.

    Locally ``CLOCK=accelerated`` does this job, so the two are never combined.
    """
    config = deps.config
    if config.demo_mode and config.clock == "system" and config.stage != "local":
        return pause / deps.recruitment.demo_time_factor
    return pause
