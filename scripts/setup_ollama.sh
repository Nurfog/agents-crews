#!/usr/bin/env bash
# ============================================
# setup_ollama.sh - Instala y configura Ollama
# ============================================
set -euo pipefail

ROJO='\033[0;31m'
VERDE='\033[0;32m'
AMARILLO='\033[1;33m'
AZUL='\033[0;34m'
NC='\033[0m'

log()  { echo -e "${AZUL}[INFO]${NC} $1"; }
ok()   { echo -e "${VERDE}[OK]${NC} $1"; }
warn() { echo -e "${AMARILLO}[WARN]${NC} $1"; }

# Detecta el sistema operativo
OS="$(uname -s)"

case "$OS" in
    Linux)
        log "Instalando Ollama en Linux..."
        if command -v ollama &>/dev/null; then
            ok "Ollama ya está instalado"
        else
            curl -fsSL https://ollama.com/install.sh | sh
            ok "Ollama instalado"
        fi
        ;;
    Darwin)
        log "Instalando Ollama en macOS..."
        if command -v ollama &>/dev/null; then
            ok "Ollama ya está instalado"
        else
            if command -v brew &>/dev/null; then
                brew install ollama
                ok "Ollama instalado via Homebrew"
            else
                error "Instala Homebrew primero: https://brew.sh"
            fi
        fi
        ;;
    *)
        error "Sistema operativo no soportado: $OS. Instala Ollama manualmente: https://ollama.com"
        ;;
esac

# Pregunta qué modelo descargar
echo ""
warn "Ollama instalado. ¿Qué modelo quieres descargar? (default: llama3)"
read -r MODEL
MODEL=${MODEL:-llama3}

log "Descargando modelo $MODEL (puede tomar varios minutos)..."
ollama pull "$MODEL"
ok "Modelo $MODEL descargado"

# Verifica que Ollama esté corriendo
if ! curl -s http://localhost:11434/api/tags &>/dev/null; then
    warn "Ollama no está corriendo. Inícialo con: ollama serve"
else
    ok "Ollama está corriendo en http://localhost:11434"
fi

echo ""
echo -e "${VERDE}================================================"
echo "  ✅ Ollama listo"
echo "  Modelo: $MODEL"
echo "  URL:    http://localhost:11434"
echo "================================================"
echo -e "${NC}"
