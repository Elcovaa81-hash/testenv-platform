# Платформа автоматического развёртывания тестовых сред

Курсовая работа по дисциплине «Настройка и администрирование сервисного программного обеспечения».
Тема: **Настройка и администрирование инфраструктуры для автоматического развертывания тестовых сред для разработчиков**.

Для каждой ветки или pull request автоматически создаётся **изолированная тестовая среда** в кластере
Docker Swarm: свой набор контейнеров, своя база данных с тестовыми данными, свои секреты и своё доменное имя
(`pr-12.example.com`). После закрытия pull request среда удаляется.

## Состав решения

| Компонент | Технология | Назначение |
|---|---|---|
| `backend/` | Python 3.12, FastAPI, SQLAlchemy | REST API «Трекер задач»: CRUD, регистрация, вход, JWT |
| `frontend/` | nginx + HTML/JS | Веб-интерфейс, проксирует `/api` на backend |
| db | PostgreSQL 16 | Хранение данных, заполняется тестовыми данными |
| adminer | Adminer | Веб-интерфейс к БД для тестировщиков (`db-<среда>.<домен>`) |
| traefik | Traefik v3 | Обратный прокси: маршрутизация `<среда>.<домен>` → нужный стек |
| registry | Docker Registry 2 | Локальный реестр образов (для работы без GitHub) |
| `deploy/` | Docker Swarm stack-файлы | `stack.infra.yml` (общая часть), `stack.app.yml` (шаблон среды) |
| `scripts/` | Bash, Python | Создание/удаление/список сред, smoke-тест |
| `.github/workflows/` | GitHub Actions | Конвейер CI/CD |

## Структура репозитория

```
.
├── backend/                 # API, Dockerfile, автотесты (pytest)
├── frontend/                # статический интерфейс + nginx.conf + Dockerfile
├── deploy/
│   ├── stack.infra.yml      # Traefik + реестр образов (один раз на кластер)
│   └── stack.app.yml        # шаблон тестовой среды (db, backend x2, frontend, adminer)
├── scripts/
│   ├── bootstrap.sh         # swarm init + запуск infra
│   ├── env-create.sh        # создать/обновить среду
│   ├── env-destroy.sh       # удалить среду (--purge: вместе с данными и секретами)
│   ├── env-list.sh          # список сред
│   ├── smoke_test.py        # проверка развёрнутой среды по HTTP
│   └── remote-deploy.sh     # вызывается из CI на сервере
├── .github/workflows/
│   ├── ci-cd.yml            # test → build → deploy-test-env → deploy-remote
│   └── cleanup.yml          # удаление среды при закрытии PR
└── docker-compose.yml       # локальная разработка без Swarm
```

## Быстрый старт

### 1. Локальная разработка (Docker Compose)

```bash
docker compose up --build
# приложение: http://localhost:8080   (вход: demo / demo12345)
# Adminer:    http://localhost:8081   (сервер db, пользователь app, пароль app, БД app)
```

### 2. Тестовые среды в Docker Swarm на своей машине

Требуется Docker (Docker Desktop или Docker Engine) и `openssl`.

```bash
./scripts/bootstrap.sh                                   # swarm + Traefik + реестр образов
BUILD=1 IMAGE_TAG=v1 ./scripts/env-create.sh feature-x   # собрать образы и создать среду
BUILD=1 IMAGE_TAG=v1 ./scripts/env-create.sh feature-y   # вторая, независимая среда

./scripts/env-list.sh
python3 scripts/smoke_test.py --host feature-x.localhost --expect-env feature-x
./scripts/env-destroy.sh --purge feature-x
```

Имена вида `*.localhost` браузеры сами направляют на 127.0.0.1, поэтому
`http://feature-x.localhost` откроется без правки файла `hosts`.
Если Windows не открывает `*.localhost`, добавьте записи вручную в `C:\Windows\System32\drivers\etc\hosts`:
`127.0.0.1 feature-x.localhost db-feature-x.localhost`.

### 3. CI/CD на GitHub

1. Создайте репозиторий на GitHub и отправьте в него проект (`git push`).
2. Откройте любой pull request — запустится конвейер `CI/CD`:
   - **test** — pytest, shellcheck, валидация compose/stack-файлов;
   - **build** — сборка образов и публикация в `ghcr.io/<владелец>/<репозиторий>/{backend,frontend}`;
   - **deploy-test-env** — в самом раннере поднимается Swarm и Traefik, создаётся среда `pr-<номер>`,
     выполняется smoke-тест, в PR добавляется комментарий, среда удаляется;
   - **deploy-remote** — необязательный деплой на ваш сервер (см. ниже).
3. Результат: вкладка **Actions** → запуск → **Summary**.

#### Постоянные среды на сервере (необязательно)

Нужен Linux-сервер с Docker, `git`, `openssl` и DNS-записью `*.test.example.com` на его адрес.

```bash
# на сервере, один раз
git clone <url-репозитория> /opt/testenv-platform
cd /opt/testenv-platform && ./scripts/bootstrap.sh
```

В репозитории (Settings → Secrets and variables → Actions):

| Тип | Имя | Значение |
|---|---|---|
| Variable | `DEPLOY_ENABLED` | `true` |
| Variable | `DEPLOY_HOST` | адрес сервера |
| Variable | `DEPLOY_USER` | пользователь SSH (должен иметь доступ к Docker) |
| Variable | `BASE_DOMAIN` | например `test.example.com` |
| Secret | `DEPLOY_SSH_KEY` | приватный ключ SSH |
| Secret (по желанию) | `GHCR_PAT` | токен с правом `read:packages`, если образы приватные и нужны перезапуски на других узлах |

## Как это работает

1. Разработчик открывает pull request.
2. CI прогоняет тесты, собирает образы с тегом `sha-<коммит>` и публикует их в реестр.
3. `env-create.sh pr-<N>` генерирует секреты и выполняет `docker stack deploy` шаблона `stack.app.yml`
   со стеком `testenv-pr-<N>`: создаются изолированная сеть `internal`, том с БД, сервисы и Traefik-метки.
4. Traefik обнаруживает новые сервисы и начинает маршрутизировать `pr-<N>.<домен>` на frontend этого стека.
5. `smoke_test.py` проверяет доступность, вход, тестовые данные и CRUD.
6. При закрытии PR workflow `cleanup.yml` вызывает `env-destroy.sh --purge pr-<N>`.

Сетевое взаимодействие внутри среды: `Traefik → frontend (nginx) → backend (x2 реплики) → db`.
Backend доступен только из внутренней сети стека, база данных наружу не публикуется.

## REST API

| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/health` | проверка работоспособности (включает запрос к БД) |
| GET | `/api/info` | имя среды и версия |
| POST | `/api/auth/register` | регистрация |
| POST | `/api/auth/login` | вход, возвращает JWT |
| GET | `/api/auth/me` | текущий пользователь |
| GET/POST | `/api/tasks` | список / создание задач |
| GET/PUT/DELETE | `/api/tasks/{id}` | чтение / изменение / удаление |

Интерактивная документация: `/api/docs` (Swagger UI; нужен доступ в интернет для загрузки его скриптов).

Тестовые пользователи (создаются при `SEED_DATA=true`): `demo / demo12345`, `tester / tester12345`.

## Запуск автотестов

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

## Типичные проблемы

| Симптом | Причина и решение |
|---|---|
| `docker stack deploy`: `image ... not found` | Образы не собраны/не отправлены. Запустите `env-create.sh` с `BUILD=1` или проверьте `IMAGE_REGISTRY`/`IMAGE_TAG` |
| Адрес среды возвращает `404 page not found` | Traefik ещё не увидел сервис (подождите 5–10 с) или не совпадает `BASE_DOMAIN` с адресом в браузере |
| `network proxy not found` | Не выполнен `bootstrap.sh` (стек `infra` не создан) |
| Сервис backend перезапускается | `docker service logs testenv-<среда>_backend` — чаще всего БД ещё не готова или неверен пароль в сохранённом томе: `env-destroy.sh --purge` |
| Порт 80 занят | Остановите веб-сервер на хосте или измените `published` в `deploy/stack.infra.yml` |
| Ошибка pull с `ghcr.io` (denied) | Пакет приватный: войдите `docker login ghcr.io` или сделайте пакет публичным в настройках GitHub |

## Безопасность

- Пароль БД и ключ JWT передаются как Docker secrets (файлы в `/run/secrets`), генерируются отдельно для каждой среды.
- Контейнер backend работает от непривилегированного пользователя.
- Пароли пользователей хранятся как PBKDF2-HMAC-SHA256 с солью.
- Панель Traefik (порт 8080) включена только для демонстрации — на сервере закройте её файрволом.
- Для HTTPS на сервере добавьте в Traefik точку входа `websecure` и ACME (Let's Encrypt); в учебной версии используется HTTP.

Тестовое изменение для демонстрации CI/CD.
