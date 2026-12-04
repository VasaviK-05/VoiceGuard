from collections import Counter


def replay(conversations, original, updated, *, allow_backend=False):
    comparisons = []
    before_counts, after_counts = Counter(), Counter()
    for conversation in conversations:
        before = original.audit(conversation, allow_backend=allow_backend, timeline=False)
        after = updated.audit(conversation, allow_backend=allow_backend, timeline=False)
        old = {(item["event_id"], item["policy_id"]): item for item in before["findings"]}
        new = {(item["event_id"], item["policy_id"]): item for item in after["findings"]}
        before_counts[before["verdict"]] += 1
        after_counts[after["verdict"]] += 1
        comparisons.append(dict(
            call_id=conversation.call_id, original_verdict=before["verdict"],
            updated_verdict=after["verdict"],
            added=[new[key] for key in sorted(new.keys() - old.keys())],
            removed=[old[key] for key in sorted(old.keys() - new.keys())],
        ))
    total = len(comparisons)
    return dict(original_version=original.policy_set.version, updated_version=updated.policy_set.version,
                changed_verdicts=sum(row["original_verdict"] != row["updated_verdict"] for row in comparisons),
                rate_delta={key: (after_counts[key] - before_counts[key]) / total if total else 0
                            for key in ("PASS", "FAIL", "REVIEW")}, calls=comparisons)
