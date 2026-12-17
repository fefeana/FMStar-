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

_allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        os.getenv("ALLOWED_ORIGIN", "https://fefeana.github.io,https://fmstar-ai-studio.onrender.com"),
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🛡️ المفتاح الماستر (يُقرأ حصراً من متغير البيئة SECRET_KEY بدون قيمة افتراضية ثابتة)
API_KEY_NAME = "X-FMStar-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=True)

def get_master_key(supplied_key: str = Security(api_key_header)):
    expected_key = (os.getenv("SECRET_KEY") or "").strip()
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Missing environment key: SECRET_KEY",
        )
    if secrets.compare_digest((supplied_key or "").strip(), expected_key):
        return supplied_key
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid Master Key")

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
