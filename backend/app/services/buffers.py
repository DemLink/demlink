"""Confirmation buffer learned from past requests (docs/06-ai-ml.md section 2.9)."""

from collections import defaultdict

from app.domain.enums import FINAL_BOOKING_STATUSES, BookingStatus, RequestStatus
from app.ports.repositories import Repositories

MIN_CONFIRMATIONS = 20
MIN_BUFFER = 1.2
MAX_BUFFER = 2.5


def buffer_from_rate(show_up_rate: float) -> float:
    """How many confirmations one donated unit needs, within safe limits."""
    if show_up_rate <= 0:
        return MAX_BUFFER
    return max(MIN_BUFFER, min(MAX_BUFFER, 1 / show_up_rate))


def learn_buffers(repos: Repositories) -> dict:
    """Buffers per centre and urgency, with the counts behind them.

    A cancelled booking is left out, because its place goes to another donor.
    Groups with fewer than 20 confirmations keep the value from the rules file.
    """
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for booking in repos.bookings.all():
        if (
            booking.status not in FINAL_BOOKING_STATUSES
            or booking.status == BookingStatus.CANCELLED
        ):
            continue
        request = repos.requests.get(booking.request_id)
        if request is None or request.status != RequestStatus.COMPLETED:
            continue
        group = counts[request.centre_id, request.urgency.value]
        group[0] += 1
        group[1] += booking.status == BookingStatus.DONATED

    buffers: dict[str, dict[str, float]] = defaultdict(dict)
    details = []
    for (centre_id, urgency), (confirmed, donated) in sorted(counts.items()):
        used = confirmed >= MIN_CONFIRMATIONS
        if used:
            buffers[centre_id][urgency] = round(buffer_from_rate(donated / confirmed), 2)
        details.append(
            {
                "centre_id": centre_id,
                "urgency": urgency,
                "confirmed": confirmed,
                "donated": donated,
                "used": used,
            }
        )
    return {"kind": "buffer", "buffers": dict(buffers), "details": details}
