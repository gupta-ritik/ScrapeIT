from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from statistics import median_low

from .schemas import HistoryPoint, PriceAnalysis


@dataclass(frozen=True)
class Sample:
    day: date
    price: int


def analyze(history: list[HistoryPoint], provider: str, current: int) -> PriceAnalysis:
    cutoff = datetime.now(UTC).date() - timedelta(days=30)
    grouped: dict[date, list[int]] = defaultdict(list)
    for point in history:
        day = point.observed_at.astimezone(UTC).date()
        if point.source == "live" and point.provider == provider and day >= cutoff:
            grouped[day].append(point.total_minor)
    samples = [Sample(day, min(prices)) for day, prices in sorted(grouped.items())]
    result = PriceAnalysis(sample_days=len(samples))
    if len(samples) < 5:
        return result
    result.historical_median_minor = median_low([sample.price for sample in samples])
    result.difference_minor = result.historical_median_minor - current

    # Compare both one-day methods on the same consecutive holdout days.
    trend_errors = []
    baseline_errors = []
    for first, second, actual in zip(samples, samples[1:], samples[2:], strict=False):
        if (actual.day - first.day).days != 2:
            continue
        trend_errors.append(abs(max(0, 2 * second.price - first.price) - actual.price))
        baseline_errors.append(abs(second.price - actual.price))
    if len(trend_errors) >= 10 and (samples[-1].day - samples[-2].day).days == 1:
        if sum(trend_errors) < sum(baseline_errors):
            result.next_day_estimate_minor = max(0, 2 * samples[-1].price - samples[-2].price)
            result.backtest_mae_minor = sum(trend_errors) // len(trend_errors)
            result.forecast_for = samples[-1].day + timedelta(days=1)
    return result
