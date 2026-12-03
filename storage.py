"""Persistent conversation storage for the CityCot University chatbot.

Uses SQLite from the Python standard library, so no extra packages are needed.
The database file is created automatically on first run (``chatbot.db`` next to
this file, or the path in the ``CHATBOT_DB`` environment variable).

Schema changes are applied as numbered migrations tracked with SQLite's
``PRAGMA user_version``. To change the schema later, append a new SQL string to
``MIGRATIONS``; existing databases are upgraded automatically on start-up.
"""

import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone

DB_PATH = os.environ.get("CHATBOT_DB") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "chatbot.db"
)

MIGRATIONS = [
    # 1: conversations and their messages
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id          TEXT PRIMARY KEY,
        user_id     TEXT NOT NULL,
        title       TEXT NOT NULL,
        language    TEXT NOT NULL DEFAULT 'en',
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_conversations_user_updated
        ON conversations (user_id, updated_at DESC);

    CREATE TABLE IF NOT EXISTS messages (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
        role            TEXT NOT NULL CHECK (role IN ('user', 'bot')),
        content         TEXT NOT NULL,
        created_at      TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_messages_conversation
        ON messages (conversation_id, id);
    """,
    # 2: registered user accounts
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
]

TITLE_MAX = 60


def now_iso():
    """Current UTC time as an ISO-8601 string with a trailing Z."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the database (if needed) and apply any pending migrations."""
    folder = os.path.dirname(DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = _connect()
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for number, sql in enumerate(MIGRATIONS, start=1):
            if number > version:
                conn.executescript(sql)
                conn.execute(f"PRAGMA user_version = {number}")
        conn.commit()
    finally:
        conn.close()


def make_title(question):
    """Build a short conversation title from the user's first question."""
    text = re.sub(r"\s+", " ", str(question or "")).strip()
    text = text.strip(" \"'“”‘’")
    text = re.sub(r"[?.!,;:]+$", "", text).strip()
    if not text:
        return "New conversation"
    text = text[0].upper() + text[1:]
    if len(text) > TITLE_MAX:
        cut = text[:TITLE_MAX].rsplit(" ", 1)[0] or text[:TITLE_MAX]
        text = cut.rstrip(" ,;:-") + "…"
    return text


def _conversation_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "language": row["language"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _message_dict(row):
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "created_at": row["created_at"],
    }


def list_conversations(user_id):
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
        return [_conversation_dict(r) for r in rows]
    finally:
        conn.close()


def get_conversation(user_id, conversation_id):
    """Return {conversation, messages} or None if it does not belong to the user."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if row is None:
            return None
        messages = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()
        return {
            "conversation": _conversation_dict(row),
            "messages": [_message_dict(m) for m in messages],
        }
    finally:
        conn.close()


def save_exchange(user_id, conversation_id, question, answer, language):
    """Store one question/answer pair.

    Appends to ``conversation_id`` when it exists for this user; otherwise a new
    conversation is created with a title generated from the question.
    Returns {conversation, messages, created}.
    """
    conn = _connect()
    try:
        with conn:  # one transaction: all or nothing
            row = None
            if conversation_id:
                row = conn.execute(
                    "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
                    (conversation_id, user_id),
                ).fetchone()
            created = row is None
            asked_at = now_iso()
            if created:
                conversation_id = uuid.uuid4().hex
                conn.execute(
                    "INSERT INTO conversations (id, user_id, title, language, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (conversation_id, user_id, make_title(question), language, asked_at, asked_at),
                )
            cur = conn.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
                (conversation_id, question, asked_at),
            )
            user_msg_id = cur.lastrowid
            answered_at = now_iso()
            cur = conn.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, 'bot', ?, ?)",
                (conversation_id, answer, answered_at),
            )
            bot_msg_id = cur.lastrowid
            conn.execute(
                "UPDATE conversations SET updated_at = ?, language = ? WHERE id = ?",
                (answered_at, language, conversation_id),
            )
        conv = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return {
            "conversation": _conversation_dict(conv),
            "messages": [
                {"id": user_msg_id, "role": "user", "content": question, "created_at": asked_at},
                {"id": bot_msg_id, "role": "bot", "content": answer, "created_at": answered_at},
            ],
            "created": created,
        }
    finally:
        conn.close()


def delete_conversation(user_id, conversation_id):
    """Delete one conversation and its messages. Returns True if something was deleted."""
    conn = _connect()
    try:
        with conn:
            owned = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()
            if not owned:
                return False
            # Messages are removed explicitly as well as by ON DELETE CASCADE.
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return True
    finally:
        conn.close()


def create_user(name, email, password_hash):
    """Create a registered user. Returns False when the email already exists."""
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (name.strip(), email.strip().lower(), password_hash, now_iso()),
            )
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_user_by_email(email):
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ? COLLATE NOCASE",
            (email.strip().lower(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
