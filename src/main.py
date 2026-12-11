import asyncio, os, uuid
from datetime import datetime, timezone
from typing import Dict, Optional
import psutil
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

SERVICE_PORT = int(os.getenv("SERVICE_PORT", "3005"))
GROUP_CONFIG = {
    3005: {
        "group_id": "G5",
        "project_name": "Control y Operacion Radial",
        "uid_start": 2001,
        "uid_end": 2020,
        "base_tmp": "/tmp/pool_g5_radial",
        "cgroup_root": "/sys/fs/cgroup/ihc_g5_radial",
    },
    3006: {
        "group_id": "G6",
        "project_name": "VOLUNTURNO (Gestor de Turnos)",
        "uid_start": 3001,
        "uid_end": 3020,
        "base_tmp": "/tmp/pool_g6_volunturno",
        "cgroup_root": "/sys/fs/cgroup/ihc_g6_volunturno",
    },
}
CFG = GROUP_CONFIG.get(SERVICE_PORT, GROUP_CONFIG[3005])
app = FastAPI(title=f"AATU - {CFG['group_id']}: {CFG['project_name']}", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
active_sessions: Dict[int, dict] = {}

class ResourceRequirements(BaseModel):
    min_cpu_weight: int = Field(default=100, ge=1, le=10000)
    max_memory_mb: int = Field(default=512, ge=64, le=4096)

class AssignRequest(BaseModel):
    client_id: str
    session_type: str = "operador_cabina"
    operator_name: Optional[str] = "operador_radial"
    resource_requirements: ResourceRequirements = ResourceRequirements()

def init_cgroup_root() -> None:
    os.makedirs(CFG["cgroup_root"], exist_ok=True)
    for subtree_file in ("/sys/fs/cgroup/cgroup.subtree_control", f"{CFG['cgroup_root']}/cgroup.subtree_control"):
        try:
            with open(subtree_file, "w") as f:
                f.write("+cpu +memory")
        except Exception:
            pass

def get_next_available_uid() -> int:
    for uid in range(CFG["uid_start"], CFG["uid_end"] + 1):
        if uid not in active_sessions:
            return uid
    raise HTTPException(status_code=503, detail=f"Pool saturado para {CFG['group_id']}")

def apply_role_policy(session_type: str, req: ResourceRequirements) -> tuple[int, int]:
    role = session_type.lower()
    if "cabina" in role or "transmision" in role or "admin" in role:
        return max(req.min_cpu_weight, 300), max(req.max_memory_mb, 1024)
    if "locutor" in role or "operador" in role:
        return max(req.min_cpu_weight, 150), max(req.max_memory_mb, 512)
    return req.min_cpu_weight, req.max_memory_mb

@app.on_event("startup")
def startup_event():
    os.makedirs(CFG["base_tmp"], exist_ok=True)
    init_cgroup_root()

@app.get("/api/v1/health")
def health_check():
    mem = psutil.virtual_memory()
    return {
        "status": "online",
        "group": CFG["group_id"],
        "project": CFG["project_name"],
        "port": SERVICE_PORT,
        "active_users": len(active_sessions),
        "host_cpu_percent": psutil.cpu_percent(interval=0.1),
        "host_available_memory_mb": round(mem.available / (1024 * 1024), 2),
    }

@app.post("/api/v1/assign")
def assign_user_session(data: AssignRequest):
    uid = get_next_available_uid()
    username = f"radial_op_{uid}" if CFG["group_id"] == "G5" else f"turno_op_{uid}"
    home_dir = f"{CFG['base_tmp']}/{username}"
    cgroup_path = f"{CFG['cgroup_root']}/user_{uid}"
    cpu_weight, memory_max_mb = apply_role_policy(data.session_type, data.resource_requirements)

    os.makedirs(home_dir, exist_ok=True)
    os.makedirs(cgroup_path, exist_ok=True)
    kernel_enforced = False
    try:
        with open(f"{cgroup_path}/cpu.weight", "w") as f:
            f.write(str(cpu_weight))
        with open(f"{cgroup_path}/memory.max", "w") as f:
            f.write(f"{memory_max_mb}M")
        kernel_enforced = True
    except Exception as err:
        print(f"[WARN] cgroups v2: {err}")

    token = f"aatu_{CFG['group_id'].lower()}_{uuid.uuid4().hex[:16]}"
    mem = psutil.virtual_memory()
    record = {
        "uid": uid,
        "linux_username": username,
        "client_id": data.client_id,
        "operator_name": data.operator_name,
        "session_type": data.session_type,
        "home_directory": home_dir,
        "cgroup_path": cgroup_path,
        "session_token": token,
        "cpu_weight": cpu_weight,
        "memory_max_mb": memory_max_mb,
        "kernel_enforced": kernel_enforced,
        "assigned_at": datetime.now(timezone.utc).isoformat(),
    }
    active_sessions[uid] = record
    return {
        "status": "success",
        "group": CFG["group_id"],
        "assigned_uid": uid,
        "linux_username": username,
        "home_directory": home_dir,
        "cgroup_path": cgroup_path,
        "session_token": token,
        "ws_telemetry_path": f"/ws/status/{uid}",
        "kernel_telemetry": {
            "cgroups_v2_enforced": kernel_enforced,
            "cpu_weight_applied": cpu_weight,
            "memory_max_mb": memory_max_mb,
            "host_cpu_load": psutil.cpu_percent(interval=0.1),
            "host_available_memory_mb": round(mem.available / (1024 * 1024), 2),
        },
    }

@app.get("/api/v1/sessions")
def list_active_sessions():
    return {"group": CFG["group_id"], "port": SERVICE_PORT, "total_active": len(active_sessions), "sessions": list(active_sessions.values())}

@app.delete("/api/v1/release/{uid}")
def release_user_session(uid: int):
    if uid not in active_sessions:
        raise HTTPException(status_code=404, detail=f"UID {uid} no activo")
    session = active_sessions.pop(uid)
    try:
        if os.path.exists(session["cgroup_path"]):
            os.rmdir(session["cgroup_path"])
    except Exception:
        pass
    return {"status": "released", "released_uid": uid, "linux_username": session["linux_username"]}

@app.websocket("/ws/status/{uid}")
async def websocket_telemetry(websocket: WebSocket, uid: int):
    await websocket.accept()
    try:
        while True:
            session = active_sessions.get(uid)
            if not session:
                await websocket.send_json({"error": f"Sesión UID {uid} no activa"})
                break
            mem_bytes = 0
            mem_file = f"{session['cgroup_path']}/memory.current"
            if os.path.exists(mem_file):
                try:
                    with open(mem_file, "r") as f:
                        mem_bytes = int(f.read().strip())
                except Exception:
                    pass
            await websocket.send_json({
                "group": CFG["group_id"],
                "uid": uid,
                "linux_username": session["linux_username"],
                "cpu_weight": session["cpu_weight"],
                "memory_max_mb": session["memory_max_mb"],
                "cgroup_memory_current_mb": round(mem_bytes / (1024 * 1024), 2),
                "host_cpu_percent": psutil.cpu_percent(interval=None),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
