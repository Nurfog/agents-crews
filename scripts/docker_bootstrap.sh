#!/usr/bin/env bash
# ============================================
# docker_bootstrap.sh - Instalación con Docker
# ============================================
# Uso: bash scripts/docker_bootstrap.sh
# Levanta Django + Postgres + Redis + Ollama
# ============================================
set -euo pipefail

ROJO='\033[0;31m'
VERDE='\033[0;32m'
AZUL='\033[0;34m'
NC='\033[0m'

log() { echo -e "${AZUL}[INFO]${NC} $1"; }
ok()  { echo -e "${VERDE}[OK]${NC} $1"; }

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

echo -e "${AZUL}"
echo "================================================"
echo "  🐳 Agentes IA - Docker Bootstrap"
echo "================================================"
echo -e "${NC}"

# Verifica Docker
if ! command -v docker &>/dev/null; then
    echo -e "${ROJO}[ERROR] Docker no está instalado. https://docs.docker.com/get-docker/${NC}"
    exit 1
fi

log "Creando archivo .env si no existe..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    DJANGO_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")
    sed -i "s/\"cambia-esto-por-una-clave-segura\"/\"$DJANGO_SECRET\"/" .env
    ok ".env creado"
else
    ok ".env ya existe"
fi

log "Levantando contenedores con Docker Compose..."
docker compose up -d --build

echo ""
ok "Contenedores levantados:"
docker compose ps

echo ""
echo -e "${VERDE}================================================"
echo "  ✅ Docker Bootstrap completado"
echo "================================================"
echo -e "${NC}"
echo "  Django:  http://localhost:8000"
echo "  Ollama:  http://localhost:11434"
echo "  Admin:   http://localhost:8000/admin/"
echo ""
echo "  Para crear superusuario:"
echo "    docker compose exec django python manage.py createsuperuser"
echo ""
echo "  Para ver logs:"
echo "    docker compose logs -f django"
echo ""
echo "  Para detener:"
echo "    docker compose down"
echo "================================================"
