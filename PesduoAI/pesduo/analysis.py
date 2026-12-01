from collections import Counter, defaultdict
from math import ceil, sqrt
from statistics import mean, median

from .new_families import CATALOG
from .truth import CATEGORIES

MIN_BLIND_SPOT = 5
BLIND_SPOT_THRESHOLD = 0.35
SCORED = {"correct", "incorrect"}
TASK_LABELS = CATEGORIES | {
    key: text for family in CATALOG.values() for key, text in family["categories"].items()
}


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def wilson(successes, trials):
    if not trials:
        return None
    z = 1.95996398454
    p = successes / trials
    scale = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / scale
    margin = z * sqrt((p * (1 - p) + z * z / (4 * trials)) / trials) / scale
    return [max(0.0, center - margin), min(1.0, center + margin)]


def summary(responses, eligible=None):
    counts = Counter(response["status"] for response in responses)
    correct, incorrect = counts["correct"], counts["incorrect"]
    scored = correct + incorrect
    latency = sorted(r["latency_ms"] for r in responses if r["latency_ms"] is not None)
    total = len(responses) if eligible is None else eligible
    usage_rows = [
        item["usage"]["total_tokens"]
        for item in responses
        if "total_tokens" in item.get("usage", {})
    ]
    return {
        "eligible": total,
        "processed": len(responses),
        "scored": scored,
        "correct": correct,
        "incorrect": incorrect,
        "unparseable": counts["unparseable"],
        "refused": counts["refused"],
        "provider_error": counts["provider_error"],
        "invalid_artifact": counts["invalid_artifact"],
        "accuracy": rate(correct, scored),
        "accuracy_interval_95": wilson(correct, scored),
        "coverage": rate(scored, total),
        "reliability": rate(
            len(responses) - counts["provider_error"] - counts["invalid_artifact"],
            len(responses) - counts["invalid_artifact"],
        ),
        "latency_mean_ms": mean(latency) if latency else None,
        "latency_median_ms": median(latency) if latency else None,
        "latency_p95_ms": latency[ceil(len(latency) * 0.95) - 1] if latency else None,
        "reported_total_tokens": sum(usage_rows) if usage_rows else None,
        "token_observation_count": len(usage_rows),
    }


def breakdown(responses, field):
    grouped = defaultdict(list)
    for item in responses:
        grouped[item[field]].append(item)
    return [
        {"key": key, "label": TASK_LABELS.get(key, key), **summary(group)}
        for key, group in sorted(grouped.items())
    ]


def blind_spots(responses):
    categories = breakdown(responses, "category")
    for group in categories:
        wrong, scored = group["incorrect"], group["scored"]
        group["failure_rate"] = rate(wrong, scored)
        group["failure_interval_95"] = wilson(wrong, scored)
        group["signal"] = (
            "insufficient"
            if scored < MIN_BLIND_SPOT
            else "elevated"
            if group["failure_rate"] >= BLIND_SPOT_THRESHOLD
            else "no_elevation"
        )
        group["examples"] = [
            response
            for response in responses
            if response["category"] == group["key"] and response["status"] == "incorrect"
        ][:5]
    return {
        "minimum_scored": MIN_BLIND_SPOT,
        "threshold": BLIND_SPOT_THRESHOLD,
        "categories": categories,
    }
