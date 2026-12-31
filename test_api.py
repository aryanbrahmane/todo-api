"""
API, storage, and auth tests for the Task Management & Auth API.

- `TaskApiContractTests`: offline PostgreSQL SQL parameterization, validation, and healthcheck tests.
- `TaskApiAuthTests`: offline end-to-end tests for Supabase Auth routes, middleware guard,
  Swagger HTTPBearer OpenAPI schema, refresh flow, admin 403 authorization, and login 429 rate limiting.
- `TaskApiLivePostgresTests`: live CRUD + persistence integration tests against running PostgreSQL / Docker Compose.
"""

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse

from fastapi import HTTPException
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

import auth
import database
import main


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _can_reach_live_api(base_url: str) -> bool:
    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8000
    try:
        conn = http.client.HTTPConnection(host, port, timeout=1.5)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        conn.close()
        return resp.status == 200
    except Exception:
        return False


def _can_reach_postgres() -> bool:
    try:
        database_url = database.get_database_url()
    except RuntimeError:
        return False
    parsed = urlparse(database_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


class _FakeCursor:
    def __init__(self, row=None, rows=None, rowcount: int = 1):
        self._row = row
        self._rows = rows or []
        self.rowcount = rowcount
        self.executed = []

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)

    def executemany(self, query, params_seq):
        self.executed.append((query, list(params_seq)))


class _FakeConnection:
    def __init__(self, responses):
        self.responses = list(responses)
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))
        return self.responses.pop(0) if self.responses else _FakeCursor()

    def cursor(self):
        return self

    def executemany(self, query, params_seq):
        self.executed.append((query, list(params_seq)))

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TaskApiContractTests(unittest.TestCase):
    def test_database_url_normalization_and_missing_guard(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://user:pw@db:5432/tasks"}, clear=False):
            self.assertEqual(
                database.get_database_url(),
                "postgresql://user:pw@db:5432/tasks",
            )
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                database.get_database_url()

    def test_parameterized_queries_and_healthcheck(self) -> None:
        fake_conn = _FakeConnection(
            [
                _FakeCursor(
                    rows=[
                        {
                            "id": 1,
                            "title": "Buy milk",
                            "done": False,
                            "created_at": "2026-12-30T11:00:00Z",
                            "updated_at": "2026-12-30T11:00:00Z",
                        }
                    ]
                ),
                _FakeCursor(row={"ok": 1}),
                _FakeCursor(row=None),
            ]
        )

        class _Ctx:
            def __enter__(self_inner):
                return fake_conn

            def __exit__(self_inner, *_args):
                return False

        with patch("database.get_connection", return_value=_Ctx()):
            tasks = database.list_tasks(done=False, search="100%_milk", sort="title")
            self.assertEqual(len(tasks), 1)
            sql, params = fake_conn.executed[0]
            self.assertIn("%s", sql)
            self.assertEqual(params, [False, "%100!%!_milk%"])

            self.assertEqual(main.get_health(), {"status": "ok", "db": "ok"})
            with self.assertRaises(HTTPException) as ctx:
                main.get_task(999)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_validation_guards(self) -> None:
        with self.assertRaises(HTTPException) as empty_create:
            main.create_task(main.TaskCreate(title="   "))
        self.assertEqual(empty_create.exception.status_code, 400)

        with self.assertRaises(HTTPException) as empty_update:
            main.update_task(1, main.TaskUpdate())
        self.assertEqual(empty_update.exception.status_code, 400)

        with self.assertRaises(HTTPException) as bad_sort:
            main.get_tasks(sort="invalid")
        self.assertEqual(bad_sort.exception.status_code, 400)


class TaskApiAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        auth.login_rate_limiter.reset("testclient")
        self.client = TestClient(main.app)
        self.fake_user = SimpleNamespace(
            id="user-123",
            email="test@example.com",
            role="authenticated",
            created_at="2026-12-31T08:00:00Z",
            app_metadata={},
        )
        self.admin_user = SimpleNamespace(
            id="admin-1",
            email="admin@example.com",
            role="authenticated",
            created_at="2026-12-31T08:00:00Z",
            app_metadata={"role": "admin"},
        )
        self.fake_session = SimpleNamespace(
            access_token="jwt.access.token",
            refresh_token="refresh.token.123",
            token_type="bearer",
            expires_in=3600,
        )
        self.mock_supabase = MagicMock()
        self.mock_supabase.auth.sign_up.return_value = SimpleNamespace(
            user=self.fake_user,
            session=None,
        )
        self.mock_supabase.auth.sign_in_with_password.return_value = SimpleNamespace(
            user=self.fake_user,
            session=self.fake_session,
        )
        self.mock_supabase.auth.refresh_session.return_value = SimpleNamespace(
            user=self.fake_user,
            session=SimpleNamespace(
                access_token="jwt.refreshed.token",
                refresh_token="refresh.token.456",
                token_type="bearer",
                expires_in=3600,
            ),
        )
        self.mock_supabase.auth.get_user.return_value = SimpleNamespace(user=self.fake_user)

    def test_signup_login_refresh_and_logout(self) -> None:
        with patch("auth.get_supabase_client", return_value=self.mock_supabase):
            # Missing fields -> 400
            bad_signup = self.client.post("/auth/signup", json={"email": "test@example.com"})
            self.assertEqual(bad_signup.status_code, 400)
            self.assertIn("error", bad_signup.json())

            # Valid signup -> 201
            ok_signup = self.client.post(
                "/auth/signup",
                json={"email": "test@example.com", "password": "password123"},
            )
            self.assertEqual(ok_signup.status_code, 201)
            self.assertEqual(ok_signup.json()["user"]["email"], "test@example.com")

            # Valid login -> 200 with tokens
            ok_login = self.client.post(
                "/auth/login",
                json={"email": "test@example.com", "password": "password123"},
            )
            self.assertEqual(ok_login.status_code, 200)
            self.assertEqual(ok_login.json()["access_token"], "jwt.access.token")
            self.assertEqual(ok_login.json()["refresh_token"], "refresh.token.123")

            # Refresh -> 200 with fresh tokens
            bad_refresh = self.client.post("/auth/refresh", json={})
            self.assertEqual(bad_refresh.status_code, 400)
            ok_refresh = self.client.post(
                "/auth/refresh",
                json={"refresh_token": "refresh.token.123"},
            )
            self.assertEqual(ok_refresh.status_code, 200)
            self.assertEqual(ok_refresh.json()["access_token"], "jwt.refreshed.token")

            # Logout -> 204 empty body
            logout_resp = self.client.post(
                "/auth/logout",
                headers={"Authorization": "Bearer jwt.access.token"},
            )
            self.assertEqual(logout_resp.status_code, 204)
            self.assertEqual(logout_resp.content, b"")
            self.mock_supabase.auth.admin.sign_out.assert_called_once_with(
                "jwt.access.token",
                "global",
            )

    def test_public_protected_admin_and_rate_limit(self) -> None:
        pub = self.client.get("/public/info")
        self.assertEqual(pub.status_code, 200)
        self.assertEqual(pub.json(), {"message": "Welcome stranger! This info is public."})

        # Missing or malformed Authorization header -> 401
        for path in ("/protected/profile", "/protected/dashboard", "/protected/admin"):
            for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}):
                resp = self.client.get(path, headers=headers)
                self.assertEqual(resp.status_code, 401)
                self.assertEqual(resp.json(), {"error": "Access token required"})

        with patch("auth.get_supabase_client", return_value=self.mock_supabase):
            # Valid token -> 200 on profile and dashboard, 403 on admin for regular user
            prof = self.client.get(
                "/protected/profile",
                headers={"Authorization": "Bearer jwt.access.token"},
            )
            self.assertEqual(prof.status_code, 200)
            self.assertEqual(prof.json()["user"]["email"], "test@example.com")

            dash = self.client.get(
                "/protected/dashboard",
                headers={"Authorization": "Bearer jwt.access.token"},
            )
            self.assertEqual(dash.status_code, 200)
            self.assertIn("test@example.com", dash.json()["message"])

            non_admin = self.client.get(
                "/protected/admin",
                headers={"Authorization": "Bearer jwt.access.token"},
            )
            self.assertEqual(non_admin.status_code, 403)
            self.assertEqual(non_admin.json(), {"error": "Forbidden: admin access required"})

            # Admin user -> 200
            self.mock_supabase.auth.get_user.return_value = SimpleNamespace(user=self.admin_user)
            admin_ok = self.client.get(
                "/protected/admin",
                headers={"Authorization": "Bearer admin.jwt.token"},
            )
            self.assertEqual(admin_ok.status_code, 200)

            # Tampered/expired token -> 401
            self.mock_supabase.auth.get_user.side_effect = AuthApiError("invalid", 401, None)
            tampered = self.client.get(
                "/protected/profile",
                headers={"Authorization": "Bearer tampered.jwt"},
            )
            self.assertEqual(tampered.status_code, 401)
            self.assertEqual(tampered.json(), {"error": "Invalid or expired token"})

            # Brute-force rate limiter -> 401 five times, then 429
            self.mock_supabase.auth.sign_in_with_password.side_effect = AuthApiError(
                "Invalid login credentials", 400, None
            )
            for _ in range(5):
                fail = self.client.post(
                    "/auth/login",
                    json={"email": "test@example.com", "password": "wrong"},
                )
                self.assertEqual(fail.status_code, 401)
            blocked = self.client.post(
                "/auth/login",
                json={"email": "test@example.com", "password": "wrong"},
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("Too many failed login attempts", blocked.json()["error"])

    def test_swagger_openapi_bearer_security_scheme(self) -> None:
        spec = self.client.get("/openapi.json").json()
        schemes = spec["components"]["securitySchemes"]
        self.assertIn("HTTPBearer", schemes)
        self.assertEqual(schemes["HTTPBearer"]["scheme"], "bearer")
        for path, method in (
            ("/protected/profile", "get"),
            ("/protected/dashboard", "get"),
            ("/protected/admin", "get"),
            ("/auth/logout", "post"),
        ):
            self.assertIn("security", spec["paths"][path][method])
        self.assertNotIn("security", spec["paths"]["/public/info"]["get"])


class TaskApiLivePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server_proc = None
        env_url = os.getenv("API_BASE_URL")
        if env_url and _can_reach_live_api(env_url):
            parsed = urlparse(env_url)
            cls.host = parsed.hostname or "127.0.0.1"
            cls.port = parsed.port or 8000
            return

        if _can_reach_live_api("http://127.0.0.1:8000"):
            cls.host = "127.0.0.1"
            cls.port = 8000
            return

        if not _can_reach_postgres():
            raise unittest.SkipTest(
                "Live PostgreSQL stack not running; start with `docker compose up` to run live integration tests."
            )

        cls.host = "127.0.0.1"
        cls.port = _free_port()
        cls.server_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                cls.host,
                "--port",
                str(cls.port),
            ],
            cwd=str(Path(__file__).resolve().parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.time() + 15
        while time.time() < deadline:
            if _can_reach_live_api(f"http://{cls.host}:{cls.port}"):
                return
            time.sleep(0.2)
        raise RuntimeError("API server failed to start against PostgreSQL within 15s")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.server_proc is not None:
            if cls.server_proc.poll() is None:
                cls.server_proc.terminate()
                cls.server_proc.wait(timeout=5)
            if cls.server_proc.stderr is not None:
                cls.server_proc.stderr.close()

    def _request(self, method: str, path: str, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        conn = http.client.HTTPConnection(self.host, self.port, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
        finally:
            conn.close()

    def test_full_crud_cycle_and_filters_on_postgres(self) -> None:
        status_code, health = self._request("GET", "/health")
        self.assertEqual(status_code, 200)
        self.assertEqual(health, {"status": "ok", "db": "ok"})

        status_code, reset_resp = self._request("POST", "/reset")
        self.assertEqual(status_code, 200)
        self.assertEqual(reset_resp["count"], 3)

        status_code, created = self._request("POST", "/tasks", {"title": "  Buy milk  "})
        self.assertEqual(status_code, 201)
        self.assertEqual(created["title"], "Buy milk")
        self.assertFalse(created["done"])
        task_id = created["id"]

        status_code, fetched = self._request("GET", f"/tasks/{task_id}")
        self.assertEqual(status_code, 200)
        self.assertEqual(fetched["title"], "Buy milk")

        status_code, updated = self._request("PUT", f"/tasks/{task_id}", {"done": True})
        self.assertEqual(status_code, 200)
        self.assertTrue(updated["done"])

        status_code, searched = self._request("GET", "/tasks?search=milk&done=true")
        self.assertEqual(status_code, 200)
        self.assertEqual(len(searched), 1)
        self.assertEqual(searched[0]["id"], task_id)

        status_code, stats = self._request("GET", "/stats")
        self.assertEqual(status_code, 200)
        self.assertEqual(stats, {"total": 4, "done": 2, "open": 2})

        status_code, deleted = self._request("DELETE", f"/tasks/{task_id}")
        self.assertEqual(status_code, 204)
        self.assertIsNone(deleted)

        status_code, missing = self._request("GET", f"/tasks/{task_id}")
        self.assertEqual(status_code, 404)
        self.assertIn("detail", missing)

        for bad in [{}, {"title": ""}, {"title": "   "}]:
            status_code, _ = self._request("POST", "/tasks", bad)
            self.assertEqual(status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
