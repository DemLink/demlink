"""Domain enumerations for DemLink.

Values match ``docs/04-database.md`` §3 exactly so database records,
API payloads, and internal logic share one canonical vocabulary.
"""

from enum import Enum


class BloodType(str, Enum):
    """ABO/Rh blood types. ``UNKNOWN`` is valid for donors only."""

    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS = "O+"
    O_NEG = "O-"
    UNKNOWN = "unknown"


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"


class Language(str, Enum):
    EN = "en"
    AM = "am"


class WeightBand(str, Enum):
    """Weight bands avoid storing exact medical values."""

    UNDER_45 = "under_45"
    AT_LEAST_45 = "45_or_more"


class LastDonationBand(str, Enum):
    NEVER = "never"
    UNDER_3_MONTHS = "under_3_months"
    THREE_TO_SIX_MONTHS = "3_to_6_months"
    OVER_6_MONTHS = "over_6_months"


class RegistrationState(str, Enum):
    CONSENT = "consent"
    LANGUAGE = "language"
    NAME = "name"
    GENDER = "gender"
    BLOOD_TYPE = "blood_type"
    DOB = "dob"
    WEIGHT = "weight"
    LAST_DONATION = "last_donation"
    AREA = "area"
    PHONE = "phone"
    REVIEW = "review"
    DONE = "done"


class Urgency(str, Enum):
    NORMAL = "normal"
    URGENT = "urgent"


class RequestStatus(str, Enum):
    CREATED = "Created"
    AWAITING_APPROVAL = "AwaitingApproval"
    RECRUITING = "Recruiting"
    ESCALATED = "Escalated"
    BOOKED = "Booked"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


class Intent(str, Enum):
    NONE = "none"
    YES = "yes"
    NO = "no"
    LATER = "later"
    UNCLEAR = "unclear"


class AnswerSource(str, Enum):
    BUTTON = "button"
    TYPED = "typed"
    STAFF = "staff"


class ContactRole(str, Enum):
    NONE = "none"
    PRIMARY = "primary"
    STANDBY = "standby"


class DeliveryStatus(str, Enum):
    SENT = "sent"
    FAILED = "failed"


class WaveSlotKind(str, Enum):
    EXPLOIT = "exploit"
    EXPLORE = "explore"


class BookingStatus(str, Enum):
    BOOKED = "booked"
    RECONFIRMED = "reconfirmed"
    CANCELLED = "cancelled"
    DONATED = "donated"
    DEFERRED = "deferred"
    NO_SHOW = "no_show"


class RecommendationStatus(str, Enum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DONE = "done"


class RecommendationMethod(str, Enum):
    RULE = "rule"
    M1_SHOWUP_SUM = "m1_showup_sum"
    M2_MODEL = "m2_model"


class AgentStep(str, Enum):
    PROPOSE = "propose"
    CHECK = "check"
    RECONFIRM = "reconfirm"
    RECONFIRM_TIMEOUT = "reconfirm_timeout"
    PROMOTE = "promote"


# Groups used by several services.
TERMINAL_REQUEST_STATUSES = frozenset({RequestStatus.COMPLETED, RequestStatus.CANCELLED})
ACTIVE_BOOKING_STATUSES = frozenset({BookingStatus.BOOKED, BookingStatus.RECONFIRMED})
FINAL_BOOKING_STATUSES = frozenset(
    {BookingStatus.DONATED, BookingStatus.DEFERRED, BookingStatus.NO_SHOW}
)
