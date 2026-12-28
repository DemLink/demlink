"""Simulated donors who answer the bot while a request is running.

``LiveDonors`` is a messenger. It receives the bot's messages, decides how the
donor behaves (same model as the history), and later sends the answer through
the normal bot router, exactly as Telegram would.
"""

import heapq
import itertools
import random
from collections.abc import Callable
from datetime import datetime, timedelta

from app.adapters.local.console_messenger import RecordingMessenger
from app.adapters.local.fake_donor import FakeDonorDriver
from app.bot.router import handle_update
from app.deps import Deps
from app.domain.enums import ACTIVE_BOOKING_STATUSES, BookingStatus, Intent
from app.domain.models import Booking, Button, SendResult, StaffUser
from app.ports.messenger import Messenger
from app.services.booking import record_outcome
from simulator.behaviour import Behaviour, show_up_probability, simulate_contact
from simulator.config import SimConfig, load_sim_config
from simulator.donors import HiddenTraits

SIMULATED_STAFF = StaffUser(user_id="simulated-staff", groups=["bank_staff"])

_ANSWER_MINUTES = (2, 45)
_NEXT_TAP_MINUTES = (0.5, 3)


class LiveDonors:
    """Messenger that plays the donors listed in ``traits``.

    Messages to other chats go to ``others``, so a real test donor can take
    part in the same request. The same ``seed`` gives the same behaviour per
    donor and request, whatever the recruiting policy does.
    """

    def __init__(
        self,
        traits: dict[str, HiddenTraits],
        seed: int = 0,
        others: Messenger | None = None,
        cfg: SimConfig | None = None,
    ) -> None:
        self.messages_sent = 0
        self._traits = dict(traits)
        self._seed = seed
        self._others = others or RecordingMessenger()
        self._cfg = cfg or load_sim_config()
        self._events: list[tuple[datetime, int, Callable[[], None]]] = []
        self._order = itertools.count()
        self._update_ids = itertools.count(int(datetime.now().timestamp() * 1000))
        self._deps: Deps | None = None

    def add_donors(self, traits: dict[str, HiddenTraits]) -> None:
        """Play more donors, for example after a new simulation."""
        self._traits.update(traits)

    def connect(self, deps: Deps) -> None:
        """Give access to the application, which itself needs this messenger."""
        self._deps = deps

    # --- Messenger port ---

    def send_text(
        self, chat_id: int, text: str, buttons: list[list[Button]] | None = None
    ) -> SendResult:
        donor_id = f"tg-{chat_id}"
        if donor_id not in self._traits:
            return self._others.send_text(chat_id, text, buttons)
        self.messages_sent += 1
        data = [button.data for row in buttons or [] for button in row]
        if data:
            self._react(chat_id, donor_id, data)
        return SendResult(ok=True)

    def request_contact(self, chat_id: int, text: str) -> SendResult:
        return self._others.request_contact(chat_id, text)

    def answer_callback(self, callback_id: str) -> None:
        self._others.answer_callback(callback_id)

    # --- Simulation ---

    def next_event_time(self) -> datetime | None:
        return self._events[0][0] if self._events else None

    def step(self) -> int:
        """Send all answers that are due now. Returns how many were sent."""
        count = 0
        while self._events and self._events[0][0] <= self._deps.clock.now():
            _, _, send = heapq.heappop(self._events)
            send()
            count += 1
        return count

    def behaviour(self, request_id: str, donor_id: str) -> Behaviour:
        """What this donor does for this request. Always the same answer."""
        request = self._deps.repos.requests.get(request_id)
        donor = self._deps.repos.donors.get(donor_id)
        probability = show_up_probability(
            donor, self._traits[donor_id], request, self._deps.areas, self._cfg
        )
        return simulate_contact(probability, self._rng(request_id, donor_id), self._cfg)

    def record_outcomes(self, request_id: str) -> int:
        """Play the staff member who records who came. Returns the number recorded."""
        recorded = 0
        for booking in self._deps.repos.bookings.for_request(request_id):
            if booking.status in ACTIVE_BOOKING_STATUSES and booking.donor_id in self._traits:
                outcome = self._outcome(booking)
                record_outcome(booking.booking_id, outcome.value, SIMULATED_STAFF, self._deps)
                recorded += 1
        return recorded

    def _outcome(self, booking: Booking) -> BookingStatus:
        behaviour = self.behaviour(booking.request_id, booking.donor_id)
        if not behaviour.came:
            return BookingStatus.NO_SHOW
        return BookingStatus.DEFERRED if behaviour.deferred else BookingStatus.DONATED

    def _react(self, chat_id: int, donor_id: str, data: list[str]) -> None:
        """Plan the donor's reaction to a message with buttons."""
        kind = data[0].split(":")[0]
        if kind == "slot":
            request_id = data[0].split(":")[1]
            rng = self._rng(request_id, donor_id, "slot")
            self._later(chat_id, _NEXT_TAP_MINUTES, rng, rng.choice(data))
            return
        if kind not in {"ans", "rc"}:
            return
        request_id = data[0].split(":", 2)[2]
        rng = self._rng(request_id, donor_id, kind)
        behaviour = self.behaviour(request_id, donor_id)
        if kind == "rc":
            answer = "no" if behaviour.cancels else "yes"
            self._later(chat_id, _ANSWER_MINUTES, rng, f"rc:{answer}:{request_id}")
        elif behaviour.answer == Intent.LATER:
            self._later(chat_id, _ANSWER_MINUTES, rng, text="maybe next week")
        elif behaviour.answer != Intent.NONE:
            tap = f"ans:{behaviour.answer.value}:{request_id}"
            self._later(chat_id, _ANSWER_MINUTES, rng, tap)

    def _later(
        self,
        chat_id: int,
        minutes: tuple[float, float],
        rng: random.Random,
        tap: str | None = None,
        text: str | None = None,
    ) -> None:
        driver = FakeDonorDriver(
            chat_id, lambda update: handle_update(update, self._deps), self._update_ids
        )
        at = self._deps.clock.now() + timedelta(minutes=rng.uniform(*minutes))
        action = (lambda: driver.tap(tap)) if tap else (lambda: driver.text(text))
        heapq.heappush(self._events, (at, next(self._order), action))

    def _rng(self, *parts: str) -> random.Random:
        return random.Random(":".join((str(self._seed), *parts)))
