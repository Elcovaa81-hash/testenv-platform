#!/usr/bin/env bash
# Удаление тестового окружения.
# Использование: ./scripts/env-destroy.sh [--purge] <имя-окружения>
#   --purge  дополнительно удалить том с данными БД и сгенерированные секреты
set -euo pipefail

PURGE=0
if [[ "${1:-}" == "--purge" ]]; then PURGE=1; shift; fi
ENV_NAME="${1:-${ENV_NAME:-}}"
[[ -n "$ENV_NAME" ]] || { echo "Использование: $0 [--purge] <имя-окружения>" >&2; exit 2; }

STACK="testenv-$ENV_NAME"
SECRETS_ROOT="${SECRETS_ROOT:-$HOME/.testenv/secrets}"

if ! docker stack ls --format '{{.Name}}' | grep -qx "$STACK"; then
  echo ">> Стек $STACK не найден — удалять нечего"
else
  echo ">> Удаление стека $STACK"
  docker stack rm "$STACK"
  # Ожидание полного освобождения ресурсов (иначе том и сеть удалить не удастся)
  for _ in $(seq 1 60); do
    if [[ -z "$(docker ps -q --filter "label=com.docker.stack.namespace=$STACK")" ]] \
       && ! docker network ls --format '{{.Name}}' | grep -qx "${STACK}_internal"; then
      break
    fi
    sleep 2
  done
fi

if (( PURGE )); then
  docker volume rm "${STACK}_db_data" >/dev/null 2>&1 && echo ">> Том ${STACK}_db_data удалён" || true
  rm -rf "${SECRETS_ROOT:?}/$ENV_NAME"
  echo ">> Секреты окружения удалены"
fi
echo ">> Готово"
