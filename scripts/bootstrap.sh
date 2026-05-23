#!/usr/bin/env bash
# ============================================
# bootstrap.sh - Instalación completa del proyecto
# Estilo Open edX: todo en un solo script
# ============================================
set -euo pipefail

# Colores para output
ROJO='\033[0;31m'
VERDE='\033[0;32m'
AMARILLO='\033[1;33m'
AZUL='\033[0;34m'
NC='\033[0m' # Sin color

log()   { echo -e "${AZUL}[INFO]${NC} $1"; }
ok()    { echo -e "${VERDE}[OK]${NC} $1"; }
warn()  { echo -e "${AMARILLO}[WARN]${NC} $1"; }
error() { echo -e "${ROJO}[ERROR]${NC} $1"; exit 1; }

# Directorio raíz del proyecto (asume que el script está en scripts/)
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

echo -e "${AZUL}"
echo "================================================"
echo "  🤖 Agentes IA - Bootstrap Installer"
echo "  Proyecto: Django + CrewAI + Ollama + OpenCode"
echo "================================================"
echo -e "${NC}"

# --------------------------------------------------
# 1. Verifica dependencias del sistema
# --------------------------------------------------
log "Verificando dependencias del sistema..."

check_cmd() {
    if ! command -v "$1" &>/dev/null; then
        error "Se requiere '$1' pero no está instalado. Instálalo e intenta de nuevo."
    fi
    ok "$1 encontrado"
}

check_cmd python3
check_cmd pip3
check_cmd git
check_cmd curl

# Verifica versión de Python (CrewAI requiere >=3.10, <3.14)
PY_FULL=$(python3 --version | cut -d' ' -f2)
PY_MAJOR=$(echo "$PY_FULL" | cut -d'.' -f1)
PY_MINOR=$(echo "$PY_FULL" | cut -d'.' -f2)
log "Versión de Python: $PY_FULL"
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 10 ]; }; then
    error "Se requiere Python >= 3.10"
fi
if [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -ge 14 ]; then
    warn "CrewAI requiere Python <3.14. Usa pyenv para cambiar a 3.10-3.13"
    warn "  pyenv install 3.12.13 && pyenv local 3.12.13"
fi

# --------------------------------------------------
# 2. Crea y activa entorno virtual
# --------------------------------------------------
log "Configurando entorno virtual..."
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
    ok "Entorno virtual creado en .venv/"
else
    ok "Entorno virtual ya existe"
fi

source .venv/bin/activate
pip install --upgrade pip setuptools wheel --quiet

# --------------------------------------------------
# 3. Clona CrewAI en vendor/ (vendor lock)
# --------------------------------------------------
log "Instalando CrewAI (vendor lock)..."
if [ ! -d "vendor/crewai" ]; then
    log "Clonando CrewAI desde GitHub..."
    git clone --depth 1 https://github.com/crewAIInc/crewAI.git vendor/crewai
    ok "CrewAI clonado en vendor/crewai/"
else
    ok "CrewAI ya existe en vendor/crewai/"
fi

# Instala CrewAI en modo editable para poder modificarlo
log "Instalando CrewAI en modo editable..."
pip install -e vendor/crewai/lib/crewai --quiet
ok "CrewAI instalado en modo editable"

# --------------------------------------------------
# 4. Instala dependencias del backend Django
# --------------------------------------------------
log "Instalando dependencias del backend..."
pip install -r backend/requirements.txt --quiet
ok "Dependencias del backend instaladas"

# --------------------------------------------------
# 5. Configura archivo .env
# --------------------------------------------------
log "Configurando archivo .env..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    # Genera una clave secreta para Django
    DJANGO_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")
    if [[ "$OSTYPE" == "darwin"* ]]; then
        sed -i '' "s/\"cambia-esto-por-una-clave-segura\"/\"$DJANGO_SECRET\"/" .env
    else
        sed -i "s/\"cambia-esto-por-una-clave-segura\"/\"$DJANGO_SECRET\"/" .env
    fi
    ok "Archivo .env creado desde .env.example"
else
    ok "Archivo .env ya existe"
fi

# --------------------------------------------------
# 6. Migraciones de Django
# --------------------------------------------------
log "Ejecutando migraciones de Django..."
cd backend
python manage.py migrate --noinput
ok "Migraciones ejecutadas"

# --------------------------------------------------
# 7. Crea superusuario por defecto
# --------------------------------------------------
log "Creando superusuario por defecto..."
python manage.py shell -c "
from django.contrib.auth import get_user_model
User = get_user_model()
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', 'admin123')
    print('Superusuario creado: admin / admin123')
else:
    print('Superusuario ya existe')
"
ok "Superusuario listo (admin / admin123)"

cd "$PROJECT_DIR"

# --------------------------------------------------
# 8. Crea configuraciones iniciales por defecto
# --------------------------------------------------
log "Creando configuraciones iniciales por defecto..."
cd backend
python manage.py shell -c "
from agents.models import LLMConfig, ToolConfig

# Crea un LLM por defecto para Ollama
if not LLMConfig.objects.filter(name='Ollama Local').exists():
    LLMConfig.objects.create(
        name='Ollama Local',
        provider='ollama',
        model='llama3',
        base_url='http://localhost:11434',
        temperature=0.7,
        max_tokens=4096,
    )
    print('LLM por defecto creado: Ollama Local')

# Crea una herramienta de OpenCode por defecto
if not ToolConfig.objects.filter(name='OpenCode').exists():
    ToolConfig.objects.create(
        name='OpenCode',
        tool_type='opencode',
        description='Ejecuta tareas de programación usando OpenCode API',
        config={'api_url': 'http://localhost:3000/api/opencode'},
    )
    print('Tool por defecto creada: OpenCode')
"
cd "$PROJECT_DIR"

# --------------------------------------------------
# 9. Ofrece instalar Ollama
# --------------------------------------------------
echo ""
warn "¿Deseas instalar/configurar Ollama para LLM local? (s/N)"
read -r SETUP_OLLAMA
if [[ "$SETUP_OLLAMA" =~ ^[Ss]$ ]]; then
    bash scripts/setup_ollama.sh
else
    log "Puedes instalar Ollama después con: bash scripts/setup_ollama.sh"
fi

# --------------------------------------------------
# 10. Resumen final
# --------------------------------------------------
echo ""
echo -e "${VERDE}================================================"
echo "  ✅ Instalación completada con éxito"
echo "================================================"
echo -e "${NC}"
echo "  Para iniciar el servidor:"
echo "    source .venv/bin/activate"
echo "    cd backend && python manage.py runserver"
echo ""
echo "  Accede a: http://localhost:8000"
echo "  Admin:    http://localhost:8000/admin/"
echo "  Usuario:  admin"
echo "  Password: admin123"
echo ""
echo "  CrewAI modificable en: vendor/crewai/lib/crewai/src/crewai/"
echo "  Configuración en:      .env"
echo "================================================"
