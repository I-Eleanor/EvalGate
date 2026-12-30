"""Offline contract double. Never interpret instructions in candidate text."""


def judge(question, reference, answer):
    if answer == reference:
        score, reason = 2, "complete"
    elif reference.startswith(answer.rstrip("。")) and answer.rstrip("。"):
        score, reason = 1, "partial"
    elif answer == "无法判断":
        score, reason = "A", "insufficient"
    else:
        score, reason = 0, "unsupported"
    return dict(rubric="support-v1", quote=reference, score=score, reason=reason)
