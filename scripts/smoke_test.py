#!/usr/bin/env python3
"""Дымовой (smoke) тест развёрнутого тестового окружения.

Проверяет через реальный HTTP: доступность frontend, health-check backend,
имя окружения, аутентификацию, полный цикл CRUD и защиту от анонимного доступа.
Использует только стандартную библиотеку Python.

Пример:
  python3 scripts/smoke_test.py --base-url http://127.0.0.1 --host pr-12.localhost --expect-env pr-12
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request


class Client:
    def __init__(self, base_url: str, host: str | None):
        self.base_url = base_url.rstrip("/")
        self.host = host
        self.token: str | None = None

    def request(self, method: str, path: str, body: dict | None = None, auth: bool = True):
        headers = {"Content-Type": "application/json"}
        if self.host:
            headers["Host"] = self.host
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw and raw.lstrip()[0] in "[{" else raw)
        except urllib.error.HTTPError as err:
            return err.code, None


def wait_ready(client: Client, timeout: int) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status, _ = client.request("GET", "/api/health", auth=False)
            if status == 200:
                return True
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1")
    parser.add_argument("--host", help="значение заголовка Host (имя окружения для Traefik)")
    parser.add_argument("--expect-env", help="ожидаемое имя окружения в /api/info")
    parser.add_argument("--timeout", type=int, default=120, help="ожидание готовности, сек")
    args = parser.parse_args()

    client = Client(args.base_url, args.host)
    results: list[tuple[str, bool]] = []

    def check(name: str, condition: bool) -> None:
        results.append((name, condition))
        print(f"  [{'OK' if condition else 'FAIL'}] {name}", flush=True)

    print(f"Smoke-тест: {args.base_url} (Host: {args.host or '-'})")
    ready = wait_ready(client, args.timeout)
    check("backend отвечает на /api/health", ready)
    if not ready:
        return 1

    status, page = client.request("GET", "/", auth=False)
    check("frontend отдаёт главную страницу", status == 200 and "Трекер задач" in str(page))

    status, info = client.request("GET", "/api/info", auth=False)
    check("/api/info доступен", status == 200 and isinstance(info, dict))
    if args.expect_env and isinstance(info, dict):
        check(f"окружение называется '{args.expect_env}'", info.get("env_name") == args.expect_env)

    status, _ = client.request("GET", "/api/tasks", auth=False)
    check("анонимный доступ к /api/tasks запрещён (401)", status == 401)

    status, _ = client.request("POST", "/api/auth/login", {"username": "demo", "password": "bad-password"}, auth=False)
    check("неверный пароль отклоняется (401)", status == 401)

    status, tok = client.request("POST", "/api/auth/login", {"username": "demo", "password": "demo12345"}, auth=False)
    check("вход demo/demo12345 выполнен", status == 200 and isinstance(tok, dict) and "access_token" in tok)
    if status != 200:
        return 1
    client.token = tok["access_token"]

    status, tasks = client.request("GET", "/api/tasks")
    check("тестовые данные загружены (>= 7 задач)", status == 200 and isinstance(tasks, list) and len(tasks) >= 7)

    status, created = client.request("POST", "/api/tasks", {"title": "smoke", "description": "", "status": "todo"})
    check("CRUD: создание задачи (201)", status == 201 and isinstance(created, dict))
    if status == 201:
        tid = created["id"]
        status, updated = client.request("PUT", f"/api/tasks/{tid}", {"title": "smoke", "description": "", "status": "done"})
        check("CRUD: обновление задачи", status == 200 and updated["status"] == "done")
        status, _ = client.request("DELETE", f"/api/tasks/{tid}")
        check("CRUD: удаление задачи (204)", status == 204)
        status, _ = client.request("GET", f"/api/tasks/{tid}")
        check("CRUD: удалённая задача не найдена (404)", status == 404)

    failed = [name for name, ok in results if not ok]
    print(f"\nИтог: {len(results) - len(failed)}/{len(results)} проверок пройдено")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
