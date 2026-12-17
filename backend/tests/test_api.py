"""Модульные и интеграционные тесты REST API."""


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_info_shows_environment(client):
    data = client.get("/api/info").json()
    assert data["env_name"] == "pytest" and data["seed_data"] is True


def test_register_and_duplicate(client):
    body = {"username": "newuser", "password": "secret123"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_register_validation(client):
    r = client.post("/api/auth/register", json={"username": "a", "password": "123"})
    assert r.status_code == 422


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"username": "demo", "password": "wrong-pass"})
    assert r.status_code == 401


def test_tasks_require_auth(client):
    assert client.get("/api/tasks").status_code == 401
    r = client.get("/api/tasks", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


def test_me(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["username"] == "demo"


def test_seed_data_present(client, auth):
    tasks = client.get("/api/tasks", headers=auth).json()
    assert len(tasks) >= 7


def test_crud_cycle(client, auth):
    created = client.post("/api/tasks", headers=auth,
                          json={"title": "Тест", "description": "d", "status": "todo"})
    assert created.status_code == 201
    tid = created.json()["id"]

    assert client.get(f"/api/tasks/{tid}", headers=auth).json()["title"] == "Тест"

    upd = client.put(f"/api/tasks/{tid}", headers=auth,
                     json={"title": "Тест 2", "description": "d", "status": "done"})
    assert upd.status_code == 200 and upd.json()["status"] == "done"

    assert client.delete(f"/api/tasks/{tid}", headers=auth).status_code == 204
    assert client.get(f"/api/tasks/{tid}", headers=auth).status_code == 404


def test_invalid_status_rejected(client, auth):
    r = client.post("/api/tasks", headers=auth, json={"title": "x", "status": "unknown"})
    assert r.status_code == 422


def test_user_cannot_access_foreign_task(client, auth):
    tid = client.get("/api/tasks", headers=auth).json()[0]["id"]
    other = client.post("/api/auth/login", json={"username": "tester", "password": "tester12345"})
    other_h = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/tasks/{tid}", headers=other_h).status_code == 404
