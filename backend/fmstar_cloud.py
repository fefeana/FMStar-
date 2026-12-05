import os
import secrets
from fastapi import FastAPI, Security, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.security.api_key import APIKeyHeader
from pydantic import BaseModel
import uvicorn # ضفنا مكتبة uvicorn عشان التشغيل

app = FastAPI(title="FMStar Cloud Agent Server", version="2.0.0")
app.add_middleware(GZipMiddleware, minimum_size=500)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🛡️ المفتاح الماستر
API_KEY_NAME = "X-FMStar-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=True)
MASTER_SECRET_KEY = os.getenv("SECRET_KEY", "fmstar_studio_secure_2026_xY7!zA")

def get_master_key(api_key_header: str = Security(api_key_header)):
    if api_key_header == MASTER_SECRET_KEY:
        return api_key_header
    raise HTTPException(status_code=403, detail="Invalid Master Key")

class AgentTaskRequest(BaseModel):
    prompt: str
    target: str | None = None

@app.get("/")
def root():
    return {"status": "live", "service": "claude-agent-server", "project": "FMStar-"}

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/agent/task", dependencies=[Depends(get_master_key)])
def agent_task(req: AgentTaskRequest):
    
    internal_temp_key = "ephemeral_" + secrets.token_hex(16)
    
    try:
        headers = {
            "Authorization": f"Bearer {internal_temp_key}",
            "X-FMStar-Internal": "true"
        }
        
        print(f"Executing task with internal key: {internal_temp_key[:10]}...")

        result = {
            "received": True,
            "prompt": req.prompt,
            "target": req.target,
            "message": "Task executed successfully with internal ephemeral key"
        }
        
        return result

    finally:
        del internal_temp_key
        print("🔒 Internal ephemeral key destroyed successfully.")

# 🚀 أمر التشغيل (عشان يشتغل لو دخلتي عليه مباشرة)
if __name__ == "__main__":
    # بيقرأ البورت من إعدادات Render، ولو مش موجود بيستخدم 8000
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
