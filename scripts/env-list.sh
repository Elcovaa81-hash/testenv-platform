#!/usr/bin/env bash
# Список активных тестовых окружений и их адреса.
set -euo pipefail
BASE_DOMAIN="${BASE_DOMAIN:-localhost}"

printf '%-24s %-10s %s\n' "ОКРУЖЕНИЕ" "СЕРВИСОВ" "АДРЕС"
docker stack ls --format '{{.Name}} {{.Services}}' | while read -r stack services; do
  [[ "$stack" == testenv-* ]] || continue
  env="${stack#testenv-}"
  printf '%-24s %-10s %s\n' "$env" "$services" "http://$env.$BASE_DOMAIN"
done
