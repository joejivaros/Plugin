# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Space and time estimates that learn from the files already converted.

Before the first result, the space is the sources' size times the format's
expected ratio (:attr:`.sources.SourceFormat.size_ratio`) and the time is
unknown. After each result:

- space = what was written so far + the remaining sources × the batch's
  output/input ratio, blended with the prior (see ``Estimator.ratio``);
- time = the remaining files × the fitted ``seconds = a + b × size``
  (least squares over the files done; with too few, the mean rate).

Plain Python, no Qt.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: How much of the batch's input the prior ratio is worth (see ``ratio``).
PRIOR_WEIGHT = 0.2


@dataclass
class Estimator:
    sizes: list[int]                     # source bytes of every job, in order
    prior_ratio: float = 1.0
    done_in: list[int] = field(default_factory=list)
    done_out: list[int] = field(default_factory=list)
    done_seconds: list[float] = field(default_factory=list)
    failed: int = 0

    def record(self, in_bytes: int, out_bytes: int, seconds: float) -> None:
        """A file converted: its source size, result size and duration."""
        self.done_in.append(max(int(in_bytes), 0))
        self.done_out.append(max(int(out_bytes), 0))
        self.done_seconds.append(max(float(seconds), 0.0))

    def record_failure(self) -> None:
        """A file that failed: nothing written. It is not used for the
        time fit (a failure says nothing about how long a success takes)."""
        self.failed += 1

    # ---- progress ------------------------------------------------------------
    @property
    def processed(self) -> int:
        return len(self.done_in) + self.failed

    @property
    def remaining_sizes(self) -> list[int]:
        return self.sizes[self.processed:]

    # ---- space ---------------------------------------------------------------
    @property
    def ratio(self) -> float:
        """Output bytes per input byte: the prior, pulled toward the
        batch's own ratio as files are converted.

        The prior counts as if it had already seen :data:`PRIOR_WEIGHT` of
        the batch's input. Taken raw, the first few files swung the
        estimate between 5× and 0.6× the final size on a real 219-file
        batch; blended, it stays within 85–100 % from a quarter of the way
        on, and errs high (the safe side for disk space) before that."""
        weight = PRIOR_WEIGHT * sum(self.sizes)
        done_in = sum(self.done_in)
        if weight + done_in <= 0:
            return self.prior_ratio
        return ((self.prior_ratio * weight + sum(self.done_out))
                / (weight + done_in))

    def space_needed(self) -> int:
        """Bytes the destination needs for the whole batch."""
        return int(sum(self.done_out)
                   + sum(self.remaining_sizes) * self.ratio)

    def space_remaining(self) -> int:
        """Bytes still to be written."""
        return int(sum(self.remaining_sizes) * self.ratio)

    # ---- time ----------------------------------------------------------------
    def _fit(self) -> tuple[float, float] | None:
        """``(a, b)`` of ``seconds = a + b * bytes``, both ≥ 0."""
        xs, ys = self.done_in, self.done_seconds
        n = len(xs)
        if n == 0:
            return None
        mean_x, mean_y = sum(xs) / n, sum(ys) / n
        var = sum((x - mean_x) ** 2 for x in xs)
        if n >= 3 and var > 0:
            b = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / var
            b = max(b, 0.0)
            a = max(mean_y - b * mean_x, 0.0)
            return a, b
        if mean_x > 0:
            return 0.0, mean_y / mean_x
        return mean_y, 0.0

    def seconds_remaining(self) -> float | None:
        """Seconds left for the files not processed yet, ``None`` until a
        file has been converted."""
        fit = self._fit()
        if fit is None:
            return None
        a, b = fit
        return sum(a + b * size for size in self.remaining_sizes)


def format_bytes(n: float) -> tuple[float, str]:
    """``(value, unit)`` with unit in B, KB, MB, GB (powers of 1024)."""
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return value, unit
        value /= 1024
    return value, "GB"
