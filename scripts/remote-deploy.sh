#!/usr/bin/env bash
# Выполняется на сервере из CI (по SSH): авторизация в реестре и создание окружения.
# Токен реестра читается из stdin. Обязательные переменные: GHCR_USER, ENV_NAME,
# IMAGE_REGISTRY, IMAGE_TAG, BASE_DOMAIN.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

: "${GHCR_USER:?}" "${ENV_NAME:?}" "${IMAGE_REGISTRY:?}" "${IMAGE_TAG:?}" "${BASE_DOMAIN:?}"

registry_host="${IMAGE_REGISTRY%%/*}"
docker login "$registry_host" -u "$GHCR_USER" --password-stdin
./scripts/env-create.sh "$ENV_NAME"
