from __future__ import annotations

import os
import time
from typing import TypeAlias

PathValue: TypeAlias = str | os.PathLike[str]

WINDOWS_REPLACE_ATTEMPTS = 10
WINDOWS_REPLACE_BASE_DELAY_SECONDS = 0.01


def replace_atomic(source: PathValue, destination: PathValue) -> None:
    """Atomically replace/publish a path with bounded WinError 5 retry.

    Only Windows access-denied PermissionError (winerror=5) is retried.
    Other failures are raised immediately. Exhaustion re-raises the final
    PermissionError; caller-owned cleanup and recovery semantics are unchanged.
    """
    for attempt in range(WINDOWS_REPLACE_ATTEMPTS):
        try:
            os.replace(source, destination)
            return
        except PermissionError as exc:
            if (
                getattr(exc, "winerror", None) != 5
                or attempt + 1 >= WINDOWS_REPLACE_ATTEMPTS
            ):
                raise
            time.sleep(WINDOWS_REPLACE_BASE_DELAY_SECONDS * (attempt + 1))
