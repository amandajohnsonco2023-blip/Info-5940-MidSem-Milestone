"""Bounded rerun of a use case that lost a uniqueness race (BR-11.1, NFR design D3)."""

import logging
from collections.abc import Callable

from app.errors import RetryLimitReached

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


class Collision(Exception):
    """Raised inside a use case when a simultaneous save took a unique value; triggers a rerun.

    The use case must have rolled back its transaction before raising.
    """


def run_with_rerun[T](use_case: Callable[[], T], attempts: int = MAX_ATTEMPTS) -> T:
    """Run `use_case` up to `attempts` times while it raises `Collision`.

    After the last collision, raise `RetryLimitReached`; nothing was saved.
    """
    for attempt in range(1, attempts + 1):
        try:
            return use_case()
        except Collision:
            log.info("Save collided with a simultaneous request (attempt %d of %d)",
                     attempt, attempts)
    raise RetryLimitReached()
