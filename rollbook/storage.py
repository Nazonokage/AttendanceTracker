"""SQLite persistence. One row holds the whole project as JSON."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from .models import AttendanceProject, default_project


def _resolve_db_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Rollbook"
        return base / "rollbook.db"
    return Path(__file__).resolve().parent.parent / "rollbook.db"


DB_PATH = _resolve_db_path()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        create table if not exists project (
            id integer primary key check (id = 1),
            payload text not null
        )
        """
    )
    return conn


def has_saved_project() -> bool:
    if not DB_PATH.exists():
        return False
    conn = _connect()
    try:
        row = conn.execute("select 1 from project where id = 1").fetchone()
        return row is not None
    finally:
        conn.close()


def load_project() -> AttendanceProject:
    conn = _connect()
    try:
        row = conn.execute("select payload from project where id = 1").fetchone()
        if not row:
            project = default_project()
            save_project(project)
            return project
        return AttendanceProject.from_json_str(row[0])
    finally:
        conn.close()


def save_project(project: AttendanceProject) -> None:
    conn = _connect()
    try:
        conn.execute(
            """
            insert into project (id, payload) values (1, ?)
            on conflict(id) do update set payload = excluded.payload
            """,
            (project.to_json_str(),),
        )
        conn.commit()
    finally:
        conn.close()
