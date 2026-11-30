"""水鱼 B50 拆分与写成绩路径：预览与守卫。

纯函数与内存库，不发网络请求。
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from miruku.domain.df_rating import split_b50
from miruku.store import divingfish as df

ROOT = Path(__file__).resolve().parents[2]


def _records() -> list[dict]:
    """造 90 条成绩：30 条新曲、60 条旧曲。"""
    rows = []
    for i in range(30):
        rows.append({
            "song_id": i, "type": "DX", "title": f"NEW{i}", "level_index": 3,
            "level": "13", "level_label": "Master", "achievements": 100.0,
            "ra": 300 + i, "ds": 13.0,
        })
    for i in range(60):
        rows.append({
            "song_id": 1000 + i, "type": "SD", "title": f"OLD{i}", "level_index": 3,
            "level": "13", "level_label": "Master", "achievements": 99.5,
            "ra": 200 + i % 20, "ds": 13.0,
        })
    return rows


def _lookup() -> dict[tuple[int, str], dict]:
    """造 sheet_id → 谱面信息的查表。"""
    out = {}
    for i in range(30):
        out[(i, "DX")] = {"is_new": i < 25, "version": "MAGiCAL", "title": f"NEW{i}"}
    for i in range(60):
        out[(1000 + i, "SD")] = {"is_new": False, "version": "GreeN", "title": f"OLD{i}"}
    return out


def test_split_b50_caps_and_order() -> None:
    """两段各自按 ra 降序取前 15 / 前 35，新曲标记只出现在 B15。"""
    out = split_b50(_records(), _lookup())
    assert out["b15_count"] == 15 and out["b35_count"] == 35
    assert out["b15"][0]["ra"] >= out["b15"][-1]["ra"]
    assert out["b35"][0]["ra"] >= out["b35"][-1]["ra"]
    assert out["b15"][0]["is_new"] is True
    assert all(not r["is_new"] for r in out["b35"])
    assert out["rating_total"] == out["b15_sum"] + out["b35_sum"]


def test_split_b50_tolerates_missing_song_ids() -> None:
    """查不到谱面的成绩直接跳过，不抛错也不算进两段。"""
    records = [{"song_id": 99999, "type": "DX", "ra": 100, "title": "X"}]
    out = split_b50(records, {})
    assert out["b15_count"] == 0 and out["b35_count"] == 1


def _load_df_sync():
    """按路径加载脚本模块：脚本不在包内，不能直接 import。"""
    spec = importlib.util.spec_from_file_location("df_sync_test", ROOT / "scripts" / "df_sync.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mem_conn_with_snapshot() -> sqlite3.Connection:
    """内存库加一份成绩快照，用于预览路径。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    df.init_schema(conn)
    payload = {"username": "tester", "rating": 12345, "records": _records()}
    conn.execute(
        "INSERT INTO df_player_snapshot(username, fetched_at, rating, record_count, filters, payload, source_url)"
        " VALUES (?,?,?,?,?,?,?)",
        ("tester", "2026-12-04T00:00:00+08:00", 12345, len(_records()), "{}", json.dumps(payload), "test"),
    )
    conn.commit()
    return conn


def test_upload_guard_requires_enable_write(monkeypatch) -> None:
    """未开启写入时停在 guard，不进入预览。"""
    mod = _load_df_sync()
    monkeypatch.setattr(mod, "get_settings", lambda: SimpleNamespace(
        divingfish_enable_write=False, divingfish_subject_ref="ref:x",
        divingfish_client_id="cid", divingfish_client_secret="",
        divingfish_client_mode="public", divingfish_token_store=Path("x"),
    ))
    args = SimpleNamespace(subject="default", file="", title="T", type="DX", level_index=3,
                           achievements=100.0, fc="", fs="", confirm=False,
                           delete_all=False, yes="")
    out = mod.upload_cmd(args, _mem_conn_with_snapshot())
    assert out["stage"] == "guard"


def test_upload_preview_does_not_write(monkeypatch) -> None:
    """预览给出新旧达成率，但不落盘。"""
    mod = _load_df_sync()
    monkeypatch.setattr(mod, "get_settings", lambda: SimpleNamespace(
        divingfish_enable_write=True, divingfish_subject_ref="ref:x",
        divingfish_client_id="cid", divingfish_client_secret="",
        divingfish_client_mode="public", divingfish_token_store=Path("x"),
    ))
    args = SimpleNamespace(subject="default", file="", title="NEW0", type="DX", level_index=3,
                           achievements=100.5, fc="", fs="", confirm=False,
                           delete_all=False, yes="")
    out = mod.upload_cmd(args, _mem_conn_with_snapshot())
    assert out["stage"] == "preview"
    assert out["preview"][0]["row"]["achievements"] == 100.5
    assert out["preview"][0]["old_achievements"] == 100.0
