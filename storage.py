"""SQLite persistence. One row holds the whole project as JSON."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from models import AttendanceProject, default_project

DB_PATH = Path(__file__).with_name("rollbook.db")


def _connect() -> sqlite3.Connection:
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
