import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        PRAGMA busy_timeout=5000;
        CREATE TABLE IF NOT EXISTS workers(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, worker_id TEXT NOT NULL
          REFERENCES workers(id), status TEXT NOT NULL, data TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS task_worker ON tasks(worker_id,status);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, task_id TEXT REFERENCES tasks(id),
          timestamp TEXT NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY, task_id TEXT NOT NULL
          REFERENCES tasks(id), path TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(task_id,path));
        CREATE INDEX IF NOT EXISTS artifact_task ON artifacts(task_id);
        CREATE TABLE IF NOT EXISTS skills(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS skill_version ON skills(
          json_extract(data,'$.skill_id'), json_extract(data,'$.version'));
        PRAGMA user_version=1;
        """)

    @contextmanager
    def transaction(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def get(self, table, key):
        if table not in {"workers", "tasks", "artifacts", "skills"}:
            raise ValueError("Invalid registry table")
        row = self.conn.execute(f"SELECT data FROM {table} WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self, table):
        if table not in {"workers", "tasks", "artifacts", "skills"}:
            raise ValueError("Invalid registry table")
        return [json.loads(r[0]) for r in self.conn.execute(f"SELECT data FROM {table} ORDER BY rowid")]

    def active_workers(self):
        return [json.loads(row[0]) for row in self.conn.execute(
            "SELECT data FROM workers WHERE COALESCE(json_extract(data,'$.archived'),0)=0 ORDER BY rowid")]

    def interrupted_tasks(self):
        return [json.loads(row[0]) for row in self.conn.execute(
            "SELECT data FROM tasks WHERE status IN ('QUEUED','STARTING','RUNNING')")]

    def task_artifacts(self, task_id):
        return [json.loads(row[0]) for row in self.conn.execute(
            "SELECT data FROM artifacts WHERE task_id=? ORDER BY rowid", (task_id,))]

    def worker_artifacts(self, worker_id, task_id, offset, limit):
        rows = self.conn.execute("SELECT a.data FROM artifacts a JOIN tasks t ON t.id=a.task_id "
            "WHERE t.worker_id=? AND (? IS NULL OR a.task_id=?) ORDER BY a.rowid LIMIT ? OFFSET ?",
            (worker_id, task_id, task_id, limit, offset))
        return [json.loads(row[0]) for row in rows]

    def artifact_by_path(self, task_id, path):
        row = self.conn.execute("SELECT data FROM artifacts WHERE task_id=? AND path=?",
                                (task_id, path)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, table, value):
        blob = json.dumps(value, ensure_ascii=True)
        if table == "tasks":
            self.conn.execute("INSERT INTO tasks VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                              "status=excluded.status,data=excluded.data",
                              (value["id"], value["worker_id"], value["status"], blob))
        elif table == "artifacts":
            self.conn.execute("INSERT INTO artifacts VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                              "data=excluded.data", (value["id"], value["task_id"], value["relative_path"], blob))
        else:
            self.conn.execute(f"INSERT INTO {table} VALUES(?,?) ON CONFLICT(id) DO UPDATE SET "
                              "data=excluded.data", (value["id"], blob))

    def event(self, task, event, data=None):
        self.conn.execute("INSERT INTO events(task_id,timestamp,event,data) VALUES(?,?,?,?)",
                          (task, now(), event, json.dumps(data or {})))
