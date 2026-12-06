"""画像持久化：SQLite 单表，整份画像存成 JSON 字符串。

为什么存 JSON 而不是拆成多列：
- 画像字段还会增加（关注行业、持仓、收益预期），拆列就要改表结构
- 画像永远是整体读写，不需要按字段查询
- 换版 Pydantic 模型时，旧数据能平滑兼容
"""
import sqlite3
from pathlib import Path

from memory.profile import UserProfile

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "profiles.db"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id      TEXT PRIMARY KEY,
                profile_json TEXT NOT NULL,
                updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


def save_profile(profile: UserProfile) -> None:
    """存在则覆盖，不存在则插入（upsert）。"""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO profiles (user_id, profile_json, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(user_id) DO UPDATE SET
                profile_json = excluded.profile_json,
                updated_at   = excluded.updated_at
            """,
            (profile.user_id, profile.model_dump_json()),
        )


def load_profile(user_id: str) -> UserProfile | None:
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT profile_json FROM profiles WHERE user_id = ?", (user_id,)
        ).fetchone()
    if row is None:
        return None
    return UserProfile.model_validate_json(row["profile_json"])