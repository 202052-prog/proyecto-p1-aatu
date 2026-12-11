# Proyecto P1: Algoritmo de Asignación Transparente de Usuarios (AATU)

**Universidad Nacional Micaela Bastidas de Apurímac (UNAMBA)**  
**Escuela Profesional de Ingeniería Informática y Sistemas (EPIIS)**  
**Asignatura:** Sistemas Operativos — **Docente:** Mag. Betsabe Milagros Ccolqque Ruiz  

## Integrantes del Equipo (P1)
- Emerson Delgado Huamaní
- Jhojan Javier Huaman Molina
- Kevin Leandro Rivero Huillcapuma

## Grupos de IHC Integrados y Puertos
- **Grupo 5 (Control y Operación Radial – Radio EPIIS):** Puerto `:3005`
- **Grupo 6 (VOLUNTURNO – Gestor de Turnos):** Puerto `:3006`

## Estructura del Repositorio
- `/src`: Código fuente del microservicio FastAPI (`main.py`) con asignación dinámica de UIDs, inodos aislados en `/tmp/` y control de cuotas en `cgroups v2`.
- `/systemd`: Unidad plantilla instanciable (`asignacion-usuarios@.service`) con `Delegate=yes` y `Restart=always`.
- `/scripts`: Script automatizado de despliegue y reglas de firewall (`setup.sh`).
- `/docs`: Informe técnico final en formato PDF.
- `/slides`: Diapositivas ejecutivas de sustentación.

## Despliegue Rápido en Ubuntu Server

    cd scripts
    chmod +x setup.sh
    sudo ./setup.sh

## Verificación y Endpoints
- **Estado del servicio:** `systemctl status asignacion-usuarios@3005.service`
- **Salud del microservicio:** `curl http://localhost:3005/api/v1/health`
- **Asignar sesión:** `POST /api/v1/assign`
- **Listar sesiones activas:** `GET /api/v1/sessions`
- **Liberar sesión y cgroup:** `DELETE /api/v1/release/{uid}`
- **Telemetría en vivo:** `WS /ws/status/{uid}`
