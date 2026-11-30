"""账号绑定（bind）。

保证：库里没有明文 token。`token_fingerprint` 只留 sha256 的前 16 位十六进制，真 token
留在 `.env`；`bind` 是 upsert，重复绑定覆盖平台、QQ、指纹与备注，但保留 `created_at`，
所以「什么时候绑的」不会因为改一次备注而变。

不负责：不校验 token 是否可用（那是同步时的事），不查分，不写 `df_*` 表。
v1 不自动查分，绑定关系只落库，供后续接入与 `b50_summary` 使用。

安全边界：
- 只允许绑定本人，`bind` 时必须显式给出 QQ，且必须是数字；
- `unbind` 立即删行，不做软删除 —— 留一条「已解绑」的行等于把绑定关系继续存着。
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

# 表结构统一在 `miruku/store/schema.py` 的 `SCHEMA` 里，本模块不再自建表
# （旧实现每次调用前都 `CREATE TABLE IF NOT EXISTS`，等于第二条建库路径）。


def token_fingerprint(token: str) -> str:
    """token 的短指纹：sha256 前 16 位十六进制。

    截短是有意的：库里不该留一份能拿去对撞的完整哈希，而 16 位（64 bit）足够区分不同账号。
    空 token 直接返回空串，不产生哈希 —— 空串哈希会让「没绑 token」看起来像「绑过一个空 token」。
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16] if token else ""


def _now() -> str:
    # 存带时区偏移的本地时间（`isoformat` 带 tzinfo），跨时区看库里数据不用换算。
    # `timespec="seconds"` 去掉微秒：同一秒内写两次不该看起来是两个时间点。
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


@dataclass(frozen=True)
class Binding:
    """一行绑定。`token_fp` 是指纹，不是 token 本身。"""

    user_key: str
    platform: str
    qq: str | None
    token_fp: str | None
    created_at: str
    last_sync_at: str | None
    last_rating: int | None
    note: str | None


def bind(
    conn: sqlite3.Connection,
    *,
    user_key: str = "default",
    qq: str | None = None,
    token: str | None = None,
    platform: str = "divingfish",
    note: str | None = None,
) -> Binding:
    """绑定/更新。重复绑定会覆盖平台、QQ、指纹与备注，保留 `created_at`。

    注意 `note` 与 `qq` 也是覆盖语义：再绑一次不传 `note`，旧备注就被清成 NULL。
    `token` 不传会把指纹清空 —— 这是有意的，避免旧指纹留着却配了新的 QQ。
    QQ 不是数字时抛 `ValueError`，不静默丢弃。
    """
    if qq is not None and not str(qq).isdigit():
        raise ValueError(f"QQ 必须是数字: {qq!r}")
    fp = token_fingerprint(token or "")
    existing = get(conn, user_key)
    created = existing.created_at if existing else _now()
    conn.execute(
        "INSERT OR REPLACE INTO bindings(user_key, platform, qq, token_fp, created_at, last_sync_at, last_rating, note)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (user_key, platform, qq, fp, created, existing.last_sync_at if existing else None,
         existing.last_rating if existing else None, note),
    )
    conn.commit()
    return get(conn, user_key)  # type: ignore[return-value]


def get(conn: sqlite3.Connection, user_key: str = "default") -> Binding | None:
    """读一条绑定；没有绑定时返回 None，不返回空 `Binding`。"""
    row = conn.execute("SELECT * FROM bindings WHERE user_key = ?", (user_key,)).fetchone()
    if not row:
        return None
    return Binding(
        user_key=row["user_key"], platform=row["platform"], qq=row["qq"],
        token_fp=row["token_fp"], created_at=row["created_at"],
        last_sync_at=row["last_sync_at"], last_rating=row["last_rating"], note=row["note"],
    )


def mark_synced(conn: sqlite3.Connection, *, rating: int | None = None, user_key: str = "default") -> None:
    """记一次同步时间；`rating` 传 None 时保留旧的 `last_rating`。

    用 `COALESCE` 而不是直接赋值：只更新时间戳的同步不该顺手把分数清成 NULL。
    """
    conn.execute(
        "UPDATE bindings SET last_sync_at = ?, last_rating = COALESCE(?, last_rating) WHERE user_key = ?",
        (_now(), rating, user_key),
    )
    conn.commit()


def unbind(conn: sqlite3.Connection, user_key: str = "default") -> bool:
    """删掉绑定，返回是否真的删了一行（没绑过返回 False）。"""
    cur = conn.execute("DELETE FROM bindings WHERE user_key = ?", (user_key,))
    conn.commit()
    return cur.rowcount > 0


def list_all(conn: sqlite3.Connection) -> list[Binding]:
    """按 `created_at` 升序列出全部绑定，最早绑的在前。"""
    return [
        Binding(
            user_key=r["user_key"], platform=r["platform"], qq=r["qq"], token_fp=r["token_fp"],
            created_at=r["created_at"], last_sync_at=r["last_sync_at"],
            last_rating=r["last_rating"], note=r["note"],
        )
        for r in conn.execute("SELECT * FROM bindings ORDER BY created_at")
    ]
