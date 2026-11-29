"""Constants of the Steronix integration."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

DOMAIN: Final = "steronix"
MANUFACTURER: Final = "EVO Lab"

CONF_TOKEN: Final = "token"
CONF_URL: Final = "url"

#: Plain polling interval while long polling does not work, in seconds.
CONF_FALLBACK_INTERVAL: Final = "fallback_interval"
DEFAULT_FALLBACK_INTERVAL: Final = 10
MIN_FALLBACK_INTERVAL: Final = 5
MAX_FALLBACK_INTERVAL: Final = 60

RELAYS: Final = (1, 2)
INPUTS: Final = (1, 2)


class GateType(StrEnum):
    """What a relay or an input drives; it picks the icons."""

    SWING = "swing"
    SLIDING = "sliding"
    BARRIER = "barrier"


DEFAULT_GATE_TYPE: Final = GateType.SWING

#: (closed icon, open icon) per gate type. MDI has no sliding gate of its own.
GATE_ICONS: Final[dict[GateType, tuple[str, str]]] = {
    GateType.BARRIER: ("mdi:boom-gate", "mdi:boom-gate-up"),
    GateType.SWING: ("mdi:gate", "mdi:gate-open"),
    GateType.SLIDING: ("mdi:gate", "mdi:gate-arrow-right"),
}


class ClosedMeans(StrEnum):
    """What a closed contact on an input means.

    The device reports an input as active when its pin is pulled low, which
    is a closed contact on the board's pull-up input.
    """

    GATE_CLOSED = "closed"
    GATE_OPEN = "open"


DEFAULT_CLOSED_MEANS: Final = ClosedMeans.GATE_CLOSED


def relay_gate_key(number: int) -> str:
    return f"relay_{number}_gate"


def input_gate_key(number: int) -> str:
    return f"input_{number}_gate"


def input_closed_key(number: int) -> str:
    return f"input_{number}_closed"
