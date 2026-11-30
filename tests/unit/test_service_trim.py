"""会话裁剪与 tool 配对修复。

`_trim_rounds` 原来按消息条数裁（limit=20）：一个工具密集回合占 8 条，8 轮 73 条被裁到
19 条、只剩 2 个 user 轮，用户感受到的是「它忘了我刚说的分数」。现在按 user 轮次保留最近 8 轮。
"""

from __future__ import annotations

from miruku.service import _repair_tool_pairs, _trim_rounds


def _rounds(count: int, tools_per_round: int) -> list[dict]:
    """造 count 轮、每轮带 tools_per_round 个工具调用的消息。"""
    msgs: list[dict] = [{"role": "system", "content": "sys"}]
    for r in range(count):
        msgs.append({"role": "user", "content": f"q{r}"})
        msgs.append({
            "role": "assistant", "content": "",
            "tool_calls": [{"id": f"c{r}-{k}", "type": "function"} for k in range(tools_per_round)],
        })
        for k in range(tools_per_round):
            msgs.append({"role": "tool", "tool_call_id": f"c{r}-{k}", "content": "{}"})
        msgs.append({"role": "assistant", "content": f"a{r}"})
    return msgs


def test_trim_keeps_last_rounds_not_last_messages() -> None:
    """裁的是轮次不是条数：保留最近 8 个 user 轮，系统消息留着。"""
    messages = _rounds(12, tools_per_round=6)          # 12 轮 × 8 条 = 97 条
    trimmed = _trim_rounds(messages)

    users = [m["content"] for m in trimmed if m.get("role") == "user"]
    assert users == [f"q{r}" for r in range(4, 12)], "应当保留最近 8 个 user 轮"
    assert trimmed[0]["role"] == "system"
    # 修前按 20 条裁：只剩 q10 / q11 两轮
    assert len(users) == 8


def test_trim_keeps_tool_pairs_intact() -> None:
    """裁完不留孤儿：每个 tool 结果都有对应 tool_call，反之亦然。"""
    trimmed = _trim_rounds(_rounds(10, tools_per_round=3), limit_rounds=4)
    assert trimmed[0]["role"] == "system"
    assert trimmed[1]["role"] == "user"
    pending: set[str] = set()
    for msg in trimmed[1:]:
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            pending |= {c["id"] for c in msg["tool_calls"]}
        elif msg.get("role") == "tool":
            assert msg["tool_call_id"] in pending, "tool 结果没有对应的 tool_call"
            pending.discard(msg["tool_call_id"])
    assert not pending, "tool_call 少了结果"


def test_trim_short_history_is_untouched() -> None:
    """短历史原样返回。"""
    messages = _rounds(3, tools_per_round=1)
    assert _trim_rounds(messages) == messages


def test_trim_handles_no_user_round() -> None:
    """没有 user 轮的历史原样返回，不裁成空。"""
    messages = [{"role": "system", "content": "sys"}, {"role": "assistant", "content": "hi"}]
    assert _trim_rounds(messages) == messages


def _calls(*ids: str) -> list[dict]:
    """按 id 造 tool_calls 列表。"""
    return [{"id": cid, "type": "function"} for cid in ids]


def test_repair_drops_assistant_and_its_returned_tool_result() -> None:
    """一轮里只回了一半结果时，assistant 与已回的结果一起丢掉。"""
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "assistant", "content": "", "tool_calls": _calls("c1", "c2")},
        {"role": "tool", "tool_call_id": "c1", "content": "{}"},
    ]
    cleaned = _repair_tool_pairs(messages)
    assert [m["role"] for m in cleaned] == ["system"], f"留下了孤儿 tool 消息：{cleaned}"


def test_repair_drops_assistant_with_no_result() -> None:
    """没有任何结果的 assistant 轮整轮删掉。"""
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "assistant", "content": "", "tool_calls": _calls("c1")},
    ]
    assert [m["role"] for m in _repair_tool_pairs(messages)] == ["system"]


def test_repair_keeps_complete_pairs() -> None:
    """完整配对原样保留。"""
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "", "tool_calls": _calls("c1", "c2")},
        {"role": "tool", "tool_call_id": "c1", "content": "{}"},
        {"role": "tool", "tool_call_id": "c2", "content": "{}"},
        {"role": "assistant", "content": "done"},
    ]
    assert _repair_tool_pairs(messages) == messages


def test_repair_keeps_previous_rounds() -> None:
    """只丢坏的那一轮，前面完整的轮次不能被连带删。"""
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "q0"},
        {"role": "assistant", "content": "", "tool_calls": _calls("c0")},
        {"role": "tool", "tool_call_id": "c0", "content": "{}"},
        {"role": "assistant", "content": "a0"},
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "", "tool_calls": _calls("c1")},
    ]
    cleaned = _repair_tool_pairs(messages)
    assert [m.get("content") for m in cleaned] == ["sys", "q0", "", "{}", "a0", "q1"]
