#!/usr/bin/env bash
# Создание (или обновление) изолированного тестового окружения.
#
# Использование:
#   ./scripts/env-create.sh <имя-окружения>
#
# Параметры (переменные окружения, все необязательные):
#   IMAGE_REGISTRY  префикс реестра образов     (по умолчанию localhost:5001/testenv)
#   IMAGE_TAG       тег образов                  (по умолчанию latest)
#   BASE_DOMAIN     базовый домен                (по умолчанию localhost)
#   SEED_DATA       заполнить БД тестовыми данными (по умолчанию true)
#   SECRETS_ROOT    каталог для секретов         (по умолчанию ~/.testenv/secrets)
#   BUILD=1         собрать образы локально и отправить в IMAGE_REGISTRY
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_NAME="${1:-${ENV_NAME:-}}"

if [[ -z "$ENV_NAME" ]]; then
  echo "Использование: $0 <имя-окружения>" >&2
  exit 2
fi
if ! [[ "$ENV_NAME" =~ ^[a-z0-9]([a-z0-9-]{0,28}[a-z0-9])?$ ]]; then
  echo "Недопустимое имя '$ENV_NAME': только a-z, 0-9 и '-', длина до 30 символов" >&2
  exit 2
fi

export ENV_NAME
export IMAGE_REGISTRY="${IMAGE_REGISTRY:-localhost:5001/testenv}"
export IMAGE_TAG="${IMAGE_TAG:-latest}"
export BASE_DOMAIN="${BASE_DOMAIN:-localhost}"
export SEED_DATA="${SEED_DATA:-true}"
SECRETS_ROOT="${SECRETS_ROOT:-$HOME/.testenv/secrets}"
export SECRETS_PATH="$SECRETS_ROOT/$ENV_NAME"
STACK="testenv-$ENV_NAME"

# --- 1. Секреты окружения (генерируются один раз, затем переиспользуются) ---
mkdir -p "$SECRETS_PATH"
chmod 700 "$SECRETS_PATH"
for name in db_password jwt_secret; do
  if [[ ! -s "$SECRETS_PATH/$name" ]]; then
    (umask 077; openssl rand -hex 24 > "$SECRETS_PATH/$name")
  fi
done

# --- 2. Сборка образов (только для локального режима) ---
if [[ "${BUILD:-0}" == "1" ]]; then
  echo ">> Сборка образов $IMAGE_REGISTRY/*:$IMAGE_TAG"
  docker build -t "$IMAGE_REGISTRY/backend:$IMAGE_TAG" --build-arg APP_VERSION="$IMAGE_TAG" "$ROOT/backend"
  docker build -t "$IMAGE_REGISTRY/frontend:$IMAGE_TAG" "$ROOT/frontend"
  for img in backend frontend; do
    for try in 1 2 3 4 5; do
      docker push "$IMAGE_REGISTRY/$img:$IMAGE_TAG" && break
      echo "!! push не удался (попытка $try/5), реестр ещё стартует — повтор через 3 с" >&2
      sleep 3
      [[ $try -lt 5 ]] || exit 1
    done
  done
fi

# --- 3. Развёртывание стека ---
echo ">> Развёртывание окружения '$ENV_NAME' (стек $STACK)"
docker stack deploy --with-registry-auth --prune \
  --compose-file "$ROOT/deploy/stack.app.yml" "$STACK"

# --- 4. Ожидание готовности всех сервисов ---
echo ">> Ожидание запуска сервисов (до 5 минут)"
deadline=$((SECONDS + 300))
while (( SECONDS < deadline )); do
  replicas=()
  while IFS= read -r line; do replicas+=("$line"); done < <(docker stack services --format '{{.Replicas}}' "$STACK")
  ready=1
  (( ${#replicas[@]} > 0 )) || ready=0
  for r in ${replicas[@]+"${replicas[@]}"}; do
    running="${r%%/*}"; rest="${r#*/}"; desired="${rest%% *}"
    [[ "$running" == "$desired" && "$desired" != "0" ]] || ready=0
  done
  if (( ready )); then
    echo ">> Все сервисы запущены"
    docker stack services "$STACK"
    echo
    echo "Приложение : http://$ENV_NAME.$BASE_DOMAIN"
    echo "Adminer    : http://db-$ENV_NAME.$BASE_DOMAIN  (сервер: db, пользователь: app, БД: app)"
    echo "Пароль БД  : $SECRETS_PATH/db_password"
    exit 0
  fi
  sleep 3
done

echo "!! Окружение '$ENV_NAME' не стало готовым за отведённое время" >&2
docker stack ps "$STACK" --no-trunc >&2 || true
exit 1
