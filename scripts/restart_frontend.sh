#!/bin/bash

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

COMPOSE_FILE="docker-compose.yml"

docker compose -f "$COMPOSE_FILE" down frontend-react 
docker rmi mindnav-codeagent-frontend-react
./scripts/build.sh frontend-react
docker compose -f "$COMPOSE_FILE" up -d frontend-react

docker ps -a

