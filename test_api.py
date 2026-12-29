"""
End-to-end API and persistence tests for the Task Management API.
Proves that all Assignment 1 endpoints, status codes, and payload shapes
work identically on top of SQLite and survive server restarts.
"""

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TaskApiPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_tasks.db"
        self.port = _free_port()
        self.server_proc = None
        try:
            self._start_server()
        except Exception:
            self._stop_server()
            self.temp_dir.cleanup()
            raise

    def tearDown(self) -> None:
        self._stop_server()
        self.temp_dir.cleanup()

    def _start_server(self) -> None:
        env = os.environ.copy()
        env["TASKS_DB_PATH"] = str(self.db_path)
        self.server_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
            ],
            cwd=str(Path(__file__).resolve().parent),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.time() + 10
        last_err = None
        while time.time() < deadline:
            if self.server_proc.poll() is not None:
                err_out = self.server_proc.stderr.read() if self.server_proc.stderr else ""
                raise RuntimeError(f"Server exited early ({self.server_proc.returncode}): {err_out}")
            try:
                status_code, _ = self._request("GET", "/health")
                if status_code == 200:
                    return
            except Exception as exc:
                last_err = exc
                time.sleep(0.15)
        raise RuntimeError(f"Server failed to start within 10 seconds (last_err={last_err})")

    def _stop_server(self) -> None:
        if self.server_proc is not None:
            if self.server_proc.poll() is None:
                self.server_proc.terminate()
                try:
                    self.server_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.server_proc.kill()
                    self.server_proc.wait(timeout=5)
            if self.server_proc.stderr is not None:
                self.server_proc.stderr.close()
        self.server_proc = None

    def _restart_server(self) -> None:
        self._stop_server()
        self._start_server()

    def _request(self, method: str, path: str, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
        finally:
            conn.close()

    def test_seed_only_runs_once_across_restarts(self) -> None:
        self.assertTrue(self.db_path.exists())
        status_code, tasks = self._request("GET", "/tasks")
        self.assertEqual(status_code, 200)
        self.assertEqual(len(tasks), 3)

        self._restart_server()
        self._restart_server()

        status_code, tasks_after = self._request("GET", "/tasks")
        self.assertEqual(status_code, 200)
        self.assertEqual(len(tasks_after), 3)

    def test_full_crud_and_persistence_across_restart(self) -> None:
        # Create
        status_code, created = self._request("POST", "/tasks", {"title": "  Buy milk  "})
        self.assertEqual(status_code, 201)
        self.assertEqual(created["title"], "Buy milk")
        self.assertFalse(created["done"])
        self.assertIn("created_at", created)
        self.assertIn("updated_at", created)
        task_id = created["id"]

        # Read single + 404
        status_code, fetched = self._request("GET", f"/tasks/{task_id}")
        self.assertEqual(status_code, 200)
        self.assertEqual(fetched["title"], "Buy milk")

        status_code, missing = self._request("GET", "/tasks/9999")
        self.assertEqual(status_code, 404)
        self.assertIn("detail", missing)

        # Update
        status_code, updated = self._request("PUT", f"/tasks/{task_id}", {"done": True})
        self.assertEqual(status_code, 200)
        self.assertTrue(updated["done"])

        # Restart and confirm persistence
        self._restart_server()
        status_code, persisted = self._request("GET", f"/tasks/{task_id}")
        self.assertEqual(status_code, 200)
        self.assertEqual(persisted["title"], "Buy milk")
        self.assertTrue(persisted["done"])

        # Delete + verify 204 empty body and 404 afterward
        status_code, deleted = self._request("DELETE", f"/tasks/{task_id}")
        self.assertEqual(status_code, 204)
        self.assertIsNone(deleted)

        status_code, after_delete = self._request("GET", f"/tasks/{task_id}")
        self.assertEqual(status_code, 404)

    def test_validation_filters_sort_stats_and_reset(self) -> None:
        # Validation 400 checks
        for bad in [{}, {"title": ""}, {"title": "   "}]:
            status_code, _ = self._request("POST", "/tasks", bad)
            self.assertEqual(status_code, 400)

        for bad_put in [{}, {"title": "   "}]:
            status_code, _ = self._request("PUT", "/tasks/1", bad_put)
            self.assertEqual(status_code, 400)

        # Create extra task starting with 'A' to test sorting + search + filter
        self._request("POST", "/tasks", {"title": "Alpha SQLite task"})

        status_code, done_tasks = self._request("GET", "/tasks?done=true")
        self.assertEqual(status_code, 200)
        self.assertTrue(all(t["done"] for t in done_tasks))

        status_code, searched = self._request("GET", "/tasks?search=sqlite")
        self.assertEqual(status_code, 200)
        self.assertEqual(len(searched), 1)
        self.assertEqual(searched[0]["title"], "Alpha SQLite task")

        status_code, sorted_tasks = self._request("GET", "/tasks?sort=title")
        self.assertEqual(status_code, 200)
        self.assertEqual(sorted_tasks[0]["title"], "Alpha SQLite task")

        status_code, bad_sort = self._request("GET", "/tasks?sort=unknown")
        self.assertEqual(status_code, 400)

        status_code, stats = self._request("GET", "/stats")
        self.assertEqual(status_code, 200)
        self.assertEqual(stats, {"total": 4, "done": 1, "open": 3})

        status_code, reset_resp = self._request("POST", "/reset")
        self.assertEqual(status_code, 200)
        self.assertEqual(reset_resp["count"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
