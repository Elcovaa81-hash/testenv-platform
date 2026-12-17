// Клиентская часть: SPA без сборки, общается с REST API по пути /api.
const $ = (id) => document.getElementById(id);
const STATUS = { todo: "К выполнению", in_progress: "В работе", done: "Готово" };
let token = sessionStorage.getItem("token");

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers["Authorization"] = "Bearer " + token;
  const res = await fetch("/api" + path, { ...options, headers });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? "Проверьте введённые данные" : data.detail;
    throw new Error(detail || "Ошибка запроса (" + res.status + ")");
  }
  return data;
}

function show(box, text, ok = false) {
  const el = $(box);
  el.textContent = text || "";
  el.className = "msg" + (ok ? " ok" : "");
}

async function loadInfo() {
  try {
    const info = await api("/info");
    $("env-badge").textContent = "среда: " + info.env_name + " · " + info.version;
  } catch { $("env-badge").textContent = "среда: недоступна"; }
}

async function auth(kind) {
  const body = JSON.stringify({ username: $("username").value.trim(), password: $("password").value });
  try {
    if (kind === "register") {
      await api("/auth/register", { method: "POST", body });
      show("auth-msg", "Пользователь создан, выполняется вход…", true);
    }
    const t = await api("/auth/login", { method: "POST", body });
    token = t.access_token;
    sessionStorage.setItem("token", token);
    await enterApp();
  } catch (e) { show("auth-msg", e.message); }
}

async function enterApp() {
  try {
    const me = await api("/auth/me");
    $("whoami").textContent = me.username;
    $("auth-box").classList.add("hidden");
    $("app-box").classList.remove("hidden");
    await loadTasks();
  } catch { logout(); }
}

function logout() {
  token = null;
  sessionStorage.removeItem("token");
  $("app-box").classList.add("hidden");
  $("auth-box").classList.remove("hidden");
}

async function loadTasks() {
  try {
    const tasks = await api("/tasks");
    const tbody = $("tasks");
    tbody.innerHTML = "";
    for (const t of tasks) {
      const tr = document.createElement("tr");
      const cells = [t.id, t.title, t.description];
      for (const c of cells) { const td = document.createElement("td"); td.textContent = c; tr.appendChild(td); }
      const st = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = "status " + t.status;
      badge.textContent = STATUS[t.status] || t.status;
      st.appendChild(badge);
      tr.appendChild(st);
      const act = document.createElement("td");
      act.className = "actions";
      const edit = document.createElement("button");
      edit.className = "secondary"; edit.textContent = "Изменить";
      edit.onclick = () => startEdit(t);
      const del = document.createElement("button");
      del.className = "danger"; del.textContent = "Удалить";
      del.onclick = () => removeTask(t.id);
      act.append(edit, del);
      tr.appendChild(act);
      tbody.appendChild(tr);
    }
    show("app-msg", "Задач: " + tasks.length, true);
  } catch (e) { show("app-msg", e.message); }
}

function startEdit(t) {
  $("t-id").value = t.id; $("t-title").value = t.title;
  $("t-desc").value = t.description; $("t-status").value = t.status;
  $("btn-save").textContent = "Сохранить"; $("btn-cancel").classList.remove("hidden");
}

function resetForm() {
  $("task-form").reset(); $("t-id").value = "";
  $("btn-save").textContent = "Добавить"; $("btn-cancel").classList.add("hidden");
}

async function saveTask(ev) {
  ev.preventDefault();
  const id = $("t-id").value;
  const body = JSON.stringify({ title: $("t-title").value.trim(), description: $("t-desc").value, status: $("t-status").value });
  try {
    await api(id ? "/tasks/" + id : "/tasks", { method: id ? "PUT" : "POST", body });
    resetForm(); await loadTasks();
  } catch (e) { show("app-msg", e.message); }
}

async function removeTask(id) {
  if (!confirm("Удалить задачу #" + id + "?")) return;
  try { await api("/tasks/" + id, { method: "DELETE" }); await loadTasks(); }
  catch (e) { show("app-msg", e.message); }
}

$("btn-login").onclick = () => auth("login");
$("btn-register").onclick = () => auth("register");
$("btn-logout").onclick = logout;
$("btn-cancel").onclick = resetForm;
$("task-form").addEventListener("submit", saveTask);

loadInfo();
if (token) enterApp();
