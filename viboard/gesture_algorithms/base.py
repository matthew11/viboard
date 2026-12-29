"""Abstract contract for gesture decoding algorithms.

Algorithms are loaded lazily by :mod:`viboard.gesture_algorithms.loader` and
evicted again when no longer active.  This module intentionally contains only
the contract and no implementation imports so it stays safe to keep loaded
across algorithm eviction.
"""

from abc import ABC, abstractmethod

from ..gesture_model import GestureRequest


class GestureAlgorithm(ABC):
    """Contract implemented by every swipe decoding algorithm.

    Instances must be constructible without arguments.  They may keep internal
    caches between gestures, but must never mutate the request, its layout or
    the shared lexicon word list.
    """

    @abstractmethod
    def decode(self, request: GestureRequest) -> list[str]:
        """Return ordered candidate words for one completed swipe.

        The result contains at most ``request.limit`` words.  Requests with an
        unusable trace, an empty lexicon or a non-positive limit must return
        an empty list without blocking on dictionary loading.
        """

    @abstractmethod
    def reset(self) -> None:
        """Clear layout- and lexicon-dependent caches.

        Called before reusing an algorithm after a lexicon or layout change.
        The operation must be cheap, idempotent and must not raise.
        """

    @abstractmethod
    def close(self) -> None:
        """Release large caches and resources owned by the algorithm.

        The operation must be idempotent and must not raise.  The instance is
        discarded after this call; ``reset()`` is not required to make it
        usable again.
        """
