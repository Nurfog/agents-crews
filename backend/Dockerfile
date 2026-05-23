# Dockerfile para el backend Django + CrewAI
FROM python:3.12-slim

# Variables de entorno para Python
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Instala dependencias del sistema necesarias para psycopg2 y CrewAI
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Directorio de trabajo
WORKDIR /app

# Copia requirements primero para cachear capa de dependencias
COPY backend/requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copia el código del backend
COPY backend/ /app/

# Expone el puerto de Django
EXPOSE 8000

# Entrypoint: migraciones automáticas y luego gunicorn
CMD ["sh", "-c", "python manage.py migrate --noinput && \
    python manage.py collectstatic --noinput && \
    gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4"]
