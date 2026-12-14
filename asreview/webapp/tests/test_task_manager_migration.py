import sqlite3
from datetime import datetime

import pytest

from asreview.webapp._task_manager.task_manager import TaskManager

# Queue table as created by ASReview LAB before the created_at column existed.
OLD_QUEUE_SCHEMA = """
CREATE TABLE queue (
    id INTEGER NOT NULL,
    project_id VARCHAR(250) NOT NULL,
    simulation BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (project_id)
)
"""


@pytest.fixture
def queue_path(tmp_path, monkeypatch):
    monkeypatch.setenv("ASREVIEW_PATH", str(tmp_path))
    return tmp_path / "queue.sqlite"


def _create_old_queue(queue_path, project_ids):
    con = sqlite3.connect(queue_path)
    con.execute(OLD_QUEUE_SCHEMA)
    con.executemany(
        "INSERT INTO queue (project_id, simulation) VALUES (?, 0)",
        [(p,) for p in project_ids],
    )
    con.commit()
    con.close()


def _queue_columns(queue_path):
    con = sqlite3.connect(queue_path)
    columns = [row[1] for row in con.execute("PRAGMA table_info(queue)")]
    con.close()
    return columns


@pytest.mark.parametrize("waiting", [[], ["project-a", "project-b"]])
def test_migrate_old_queue(queue_path, waiting):
    # SQLite refuses to add a column with a non-constant default to a table
    # with rows, so a queue with waiting projects must migrate as well.
    _create_old_queue(queue_path, waiting)

    tm = TaskManager()

    assert "created_at" in _queue_columns(queue_path)
    assert tm.waiting == waiting

    tm.insert_in_waiting("project-new", False)
    assert tm.waiting == waiting + ["project-new"]

    con = sqlite3.connect(queue_path)
    created_at = [r[0] for r in con.execute("SELECT created_at FROM queue")]
    con.close()
    assert all(isinstance(datetime.fromisoformat(c), datetime) for c in created_at)


def test_new_queue_has_created_at(queue_path):
    tm = TaskManager()

    assert "created_at" in _queue_columns(queue_path)
    assert tm.waiting == []


def test_migration_runs_once(queue_path):
    _create_old_queue(queue_path, ["project-a"])

    TaskManager()
    tm = TaskManager()

    assert _queue_columns(queue_path).count("created_at") == 1
    assert tm.waiting == ["project-a"]
