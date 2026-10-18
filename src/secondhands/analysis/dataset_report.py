"""Automated analysis across every stored session, for the data-collection dashboard.

`dataset_report(records)` turns the stored session rows (see `SessionStore.all_records`)
into the numbers a team needs while collecting data: how many sessions per protocol and
per day, completion and quality, which flags fire most, model latency and agreement, how
complete the collected data is (keypoint traces, stopwatch references), and, where a
stopwatch reference time was entered, agreement between the app's time and the reference:
bias, standard deviation, Bland-Altman 95% limits, mean absolute error and the share
within half a second. Pure functions over plain dicts; no I/O.

These are descriptive engineering statistics on whatever was collected. They are not a
clinical validation and do not by themselves establish accuracy for any population.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean, median, pstdev
from typing import Any

WITHIN_MS = 500


def session_total_ms(summary: dict[str, Any]) -> int | None:
    """The app's headline time for a session: the protocol score, else the session span."""
    score = summary.get("score") or {}
    if isinstance(score.get("total_s"), (int, float)):
        return round(score["total_s"] * 1000)
    return None


def _quartiles(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    ordered = sorted(values)

    def at(q: float) -> float:
        position = q * (len(ordered) - 1)
        low = int(position)
        high = min(low + 1, len(ordered) - 1)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return {
        "min": round(ordered[0], 2),
        "q1": round(at(0.25), 2),
        "median": round(at(0.5), 2),
        "q3": round(at(0.75), 2),
        "max": round(ordered[-1], 2),
    }


def agreement(pairs: list[tuple[float, float]]) -> dict[str, Any] | None:
    """Bland-Altman style agreement of app time against reference time, both in ms."""
    if not pairs:
        return None
    diffs = [app - ref for app, ref in pairs]
    bias = mean(diffs)
    sd = pstdev(diffs) if len(diffs) > 1 else 0.0
    return {
        "n": len(pairs),
        "bias_ms": round(bias, 1),
        "sd_ms": round(sd, 1),
        "loa_low_ms": round(bias - 1.96 * sd, 1),
        "loa_high_ms": round(bias + 1.96 * sd, 1),
        "mae_ms": round(mean(abs(d) for d in diffs), 1),
        "within_500ms": round(sum(1 for d in diffs if abs(d) <= WITHIN_MS) / len(diffs), 3),
    }


def dataset_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summaries across sessions; `records` carry the stored row plus a parsed `summary`.

    Sessions a reviewer rejected are left out of every statistic and counted separately.
    """
    rejected = [r for r in records if r.get("review_status") == "rejected"]
    review_counts = Counter(r.get("review_status") or "unreviewed" for r in records)
    records = [r for r in records if r.get("review_status") != "rejected"]
    by_protocol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_protocol[record["protocol"]].append(record)

    protocols = []
    all_pairs: list[dict[str, Any]] = []
    flags: Counter[str] = Counter()
    for protocol, rows in sorted(by_protocol.items()):
        totals, inference, agreements, pairs = [], [], [], []
        quality: Counter[str] = Counter()
        for row in rows:
            summary = row.get("summary") or {}
            quality[row.get("quality") or summary.get("quality") or "unknown"] += 1
            flags.update(summary.get("flags") or [])
            total = session_total_ms(summary)
            if total is not None:
                totals.append(total / 1000)
            if row.get("median_inference_ms") is not None:
                inference.append(float(row["median_inference_ms"]))
            if summary.get("classifier_agreement") is not None:
                agreements.append(float(summary["classifier_agreement"]))
            if total is not None and row.get("reference_ms"):
                pairs.append((float(total), float(row["reference_ms"])))
                all_pairs.append(
                    {
                        "session_id": row["id"],
                        "protocol": protocol,
                        "participant_label": row.get("participant_label"),
                        "app_ms": total,
                        "reference_ms": row["reference_ms"],
                        "difference_ms": total - row["reference_ms"],
                    }
                )
        reps = [row.get("reps") or 0 for row in rows]
        protocols.append(
            {
                "protocol": protocol,
                "sessions": len(rows),
                "participants": len({row.get("participant_label") for row in rows}),
                "quality": dict(quality),
                "pass_rate": round(quality.get("pass", 0) / len(rows), 3) if rows else None,
                "reps_median": median(reps) if reps else None,
                "total_s": _quartiles(totals),
                "inference_ms_median": round(median(inference), 2) if inference else None,
                "classifier_agreement_median": round(median(agreements), 3) if agreements else None,
                "with_trace": sum(1 for row in rows if row.get("trace_file")),
                "with_reference": sum(1 for row in rows if row.get("reference_ms")),
                "agreement": agreement(pairs),
            }
        )

    per_day: Counter[str] = Counter((record.get("started_at") or "")[:10] for record in records)
    per_hour: Counter[str] = Counter((record.get("started_at") or "")[:13] for record in records)
    participants: dict[str, dict[str, Any]] = {}
    for record in records:
        label = record.get("participant_label") or "unknown"
        entry = participants.setdefault(
            label, {"participant_label": label, "sessions": 0, "protocols": set()}
        )
        entry["sessions"] += 1
        entry["protocols"].add(record["protocol"])
    total_with_reference = sum(1 for r in records if r.get("reference_ms"))
    return {
        "sessions": len(records),
        "participants": len(participants),
        "protocols": protocols,
        "flags": dict(flags.most_common()),
        "per_day": dict(sorted(per_day.items())),
        "per_hour": dict(sorted(per_hour.items())[-24:]),
        "by_participant": sorted(
            ({**entry, "protocols": sorted(entry["protocols"])} for entry in participants.values()),
            key=lambda e: -e["sessions"],
        ),
        "completeness": {
            "with_trace": sum(1 for r in records if r.get("trace_file")),
            "with_reference": total_with_reference,
            "with_note": sum(1 for r in records if r.get("note")),
        },
        "agreement_overall": agreement([(p["app_ms"], p["reference_ms"]) for p in all_pairs]),
        "review": {**dict(review_counts), "excluded_rejected": len(rejected)},
        "pairs": all_pairs[-500:],
        "note": "Descriptive statistics on collected sessions; not a clinical validation.",
    }
