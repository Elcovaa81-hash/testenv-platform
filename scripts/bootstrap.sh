#!/usr/bin/env bash
# Первичная подготовка узла: инициализация Docker Swarm и запуск общей инфраструктуры
# (Traefik + локальный реестр образов). Повторный запуск безопасен.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]]; then
  echo ">> Инициализация Docker Swarm"
  docker swarm init ${ADVERTISE_ADDR:+--advertise-addr "$ADVERTISE_ADDR"}
else
  echo ">> Docker Swarm уже активен"
fi

echo ">> Развёртывание стека infra (traefik, registry)"
docker stack deploy --compose-file "$ROOT/deploy/stack.infra.yml" infra

echo ">> Ожидание готовности Traefik"
for _ in $(seq 1 60); do
  if [[ "$(docker service ls --filter name=infra_traefik --format '{{.Replicas}}')" == "1/1" ]] \
     && [[ "$(docker service ls --filter name=infra_registry --format '{{.Replicas}}')" == "1/1" ]]; then
    echo ">> Инфраструктура готова"
    docker stack services infra
    exit 0
  fi
  sleep 3
done
echo "!! Traefik не запустился за отведённое время" >&2
docker stack ps infra --no-trunc >&2 || true
exit 1
