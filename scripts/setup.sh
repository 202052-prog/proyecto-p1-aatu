#!/usr/bin/env bash
set -e

echo "[1/4] Creando entorno virtual e instalando dependencias..."
mkdir -p /opt/servicio_asignacion
cp -f "$(dirname "$0")/../src/main.py" /opt/servicio_asignacion/main.py
python3 -m venv /opt/servicio_asignacion/venv
/opt/servicio_asignacion/venv/bin/pip install --no-cache-dir fastapi uvicorn psutil websockets

echo "[2/4] Instalando unidad systemd con delegacion cgroups v2..."
cp -f "$(dirname "$0")/../systemd/asignacion-usuarios@.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now asignacion-usuarios@3005.service
systemctl enable --now asignacion-usuarios@3006.service

echo "[3/4] Habilitando puertos en firewall UFW..."
ufw allow 3005/tcp
ufw allow 3006/tcp

echo "[4/4] Verificando servicios activos..."
systemctl is-active asignacion-usuarios@3005.service asignacion-usuarios@3006.service
