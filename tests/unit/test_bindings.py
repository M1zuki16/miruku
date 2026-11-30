"""绑定表：只存 token 指纹、同时只允许一条、可解绑。

指纹是 token 的 sha256 前缀，明文 token 既不落库也不回传。
"""

from __future__ import annotations

import pytest

from miruku.store import bindings, db

TOKEN_A = "33e74fd959a3b1380d12cd946d786a5181a73fb176dc3a5790686aef60e821bc"


@pytest.fixture()
def conn():
    # H12：表结构统一由 store.schema 建，bindings 不再自建（这里显式初始化一次）
    c = db.connect(":memory:")
    db.init_schema(c)
    yield c
    c.close()


def test_bind_stores_fingerprint_not_token(conn) -> None:
    """库里只有指纹；把整行 dump 成文本也搜不到 token 明文。"""
    rec = bindings.bind(conn, qq="10000", token=TOKEN_A)
    assert rec.qq == "10000"
    assert rec.token_fp == bindings.token_fingerprint(TOKEN_A)
    assert TOKEN_A not in (rec.token_fp or "")
    # 整表里也不能有明文
    dump = conn.execute("SELECT * FROM bindings").fetchone()
    assert TOKEN_A not in str(tuple(dump))


def test_bind_is_idempotent_and_keeps_created_at(conn) -> None:
    """重新绑定更新指纹但保留 created_at，且始终只有一条记录。"""
    first = bindings.bind(conn, qq="123", token=TOKEN_A)
    second = bindings.bind(conn, qq="123", token=TOKEN_A + "x")
    assert second.created_at == first.created_at
    assert second.token_fp != first.token_fp
    assert len(bindings.list_all(conn)) == 1


def test_bind_rejects_non_numeric_qq(conn) -> None:
    """非数字 QQ 直接拒绝，不写半截记录。"""
    with pytest.raises(ValueError):
        bindings.bind(conn, qq="abc", token=TOKEN_A)


def test_unbind(conn) -> None:
    """解绑后查询为空；重复解绑返回 False 而不是抛错。"""
    bindings.bind(conn, qq="123", token=TOKEN_A)
    assert bindings.unbind(conn) is True
    assert bindings.get(conn) is None
    assert bindings.unbind(conn) is False


def test_mark_synced(conn) -> None:
    """同步时间与最近 Rating 写在同一条绑定上。"""
    bindings.bind(conn, qq="123", token=TOKEN_A)
    bindings.mark_synced(conn, rating=14682)
    rec = bindings.get(conn)
    assert rec is not None and rec.last_rating == 14682 and rec.last_sync_at


def test_empty_token_gives_empty_fp(conn) -> None:
    """空 token 的指纹是空串，不能拿 sha256("") 当指纹。"""
    rec = bindings.bind(conn, qq="123")
    assert rec.token_fp == ""
