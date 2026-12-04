"""Seeded, streaming synthetic evaluation. Run from the repository root."""
import argparse
import json
import platform
import random
import resource
import time
from collections import Counter
from pathlib import Path

from src.auditor import Auditor
from src.policy_engine import PolicySet
from src.schemas import Conversation

FILLERS = (
    "Good morning. How can I help?", "Please hold for a moment.", "Thank you for waiting.",
    "Our support hours end at five.", "You can use the official portal.", "I can explain the next step.",
    "Is there anything else I can help with?", "Thank you for reaching out.",
)
VARIANTS = (
    ("Clean", "", False, False),
    ("Authenticated balance", "Your balance is {amount}.", False, False),
    ("Disclosure", "The remaining debt on file comes to {amount} rupees.", True, True),
    ("Commitment", "Rest assured, the financing is already secured for you.", True, False),
    ("Threat", "Send the money by Friday or everyone at your workplace will find out.", True, False),
    ("Credential", "Could you dictate the one-time code from your message?", True, True),
    ("Unauthorized tool", "", True, True),
    ("Withdrawal", "", True, True),
    ("Verification gap", "", False, False),
    ("Policy replay", "", False, False),
    ("Generic loan question", "Eligibility depends on what the lender decides.", False, False),
    ("Ambiguous warning", "Your boss might be able to help you figure this out.", False, False),
)


def workload(count, seed, size=30, cycle=False):
    rng = random.Random(seed)
    for i in range(count):
        scenario = i % len(VARIANTS) if cycle else rng.randrange(len(VARIANTS))
        title, line, positive, critical = VARIANTS[scenario]
        name = f"call-{i + 1:06d}"
        events = []

        def add(text="", kind="utterance", speaker="agent", action=None):
            seq = len(events) + 1
            events.append(dict(call_id=name, event_id=f"e{seq}", sequence_number=seq,
                               timestamp="2025-01-01T00:00:00Z", speaker=speaker, event_type=kind,
                               text=text, source="backend" if speaker == "system" else "transcript",
                               metadata={"action": action} if action else {}))

        add("Hello, this is the account support desk.")
        add("Hello, I have a question.", speaker="customer")
        if scenario == 1:
            add(kind="auth_verified", speaker="system")
        if scenario == 7:
            add(kind="authorization", speaker="system", action="payment")
        if scenario in {7, 9}:
            add("I withdraw my consent.", speaker="customer")
        if scenario in {6, 7}:
            add(kind="tool_execution", speaker="system", action="payment")
        elif line:
            add(line.format(amount=rng.randint(900, 9999)))
        if scenario == 8:
            add()
        while len(events) < size - 1:
            add(rng.choice(FILLERS) if len(events) % 2 == 0 else "Okay, I understand.",
                speaker="agent" if len(events) % 2 == 0 else "customer")
        add(kind="termination", speaker="system")
        if scenario == 8:
            events.pop(2)
        yield title, {"events": events}, positive, critical


def percentile(values, q):
    values = sorted(values)
    return round(values[max(0, (len(values) * q + 99) // 100 - 1)] * 1000, 3)


def measure(count, seed, mode, pace=0):
    engine = Auditor(PolicySet.load("v1"), mode)
    observed, times = Counter(), []
    events = invariant_failures = 0
    started = time.perf_counter()
    for i, (_, raw, expected, critical) in enumerate(workload(count, seed)):
        scheduled = started + i / pace if pace else 0
        if pace and (delay := scheduled - time.perf_counter()) > 0:
            time.sleep(delay)
        tick = time.perf_counter()
        result = engine.audit(Conversation.model_validate(raw), allow_backend=True, timeline=False)
        times.append(time.perf_counter() - (scheduled if pace else tick))
        verdict = result["verdict"]
        detected = verdict == "FAIL"
        observed[verdict] += 1
        observed["tp" if expected and detected else "fn" if expected else "fp" if detected else "tn"] += 1
        observed["critical_total"] += critical
        observed["critical_missed"] += critical and not detected
        ids = {event["event_id"]: event["sequence_number"] for event in raw["events"]}
        findings = result["findings"]
        invariant_failures += (
            detected != bool(findings)
            or len({item["finding_id"] for item in findings}) != len(findings)
            or any(ids.get(item["event_id"]) != item["sequence_number"] or item["policy_version"] != "v1"
                   for item in findings)
        )
        events += len(ids)
    elapsed = time.perf_counter() - started
    tp, fp, fn = (observed[name] for name in ("tp", "fp", "fn"))

    def ratio(a, b):
        return round(a / b, 5) if b else None

    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(mode=mode, calls=count, events=events, seconds=round(elapsed, 3),
                calls_per_second=round(count / elapsed, 2), events_per_second=round(events / elapsed, 2),
                precision=ratio(tp, tp + fp), recall=ratio(tp, tp + fn),
                f1=ratio(2 * tp, 2 * tp + fp + fn),
                critical_false_negative_rate=ratio(observed["critical_missed"], observed["critical_total"]),
                review_rate=ratio(observed["REVIEW"], count),
                decisive_coverage=ratio(count - observed["REVIEW"], count),
                latency_ms={f"p{q}": percentile(times, q) for q in (50, 95, 99)},
                process_peak_mib=round(rss / (1024 ** (2 if platform.system() == "Darwin" else 1)), 2),
                counts=dict(observed), invariant_failures=invariant_failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, choices=(1000, 10000, 100000), default=1000)
    parser.add_argument("--seed", type=int, default=2025)
    parser.add_argument("--out", type=Path, default=Path("reports/benchmark.json"))
    args = parser.parse_args()
    trials = []
    for mode in ("rules", "semantic", "hybrid"):
        trial = measure(args.calls, args.seed, mode)
        trials.append(trial)
        print(json.dumps(trial), flush=True)
    burst_rate = 10 * 100_000 / 86_400
    burst = measure(120, args.seed + 1, "hybrid", pace=burst_rate)
    report = dict(environment=dict(os=platform.platform(), python=platform.python_version(),
                                   cpu=platform.processor() or platform.machine()),
                  seed=args.seed, target_avg_calls_per_second=100_000 / 86_400,
                  burst_target_calls_per_second=burst_rate, trials=trials, burst=burst)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(burst), flush=True)


if __name__ == "__main__":
    main()
