#!/usr/bin/env python3
import os, subprocess, sys, json, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(ROOT, ".env.agents")
OMNIROUTE = os.getenv("OMNIROUTE_URL", "https://omniroute-1fuz.onrender.com")
WORKER = "https://fmstar-claude.samanatalie3.workers.dev"

def load_env():
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ[k.strip()] = v.strip()

def check_omniroute():
    try:
        with urllib.request.urlopen(f"{OMNIROUTE}/v1/models", timeout=30) as r:
            data = json.loads(r.read())
            models = [m.get("id", "?") for m in data.get("data", [])][:5]
            print(f"✅ OmniRoute: {len(models)} models")
            return True
    except Exception as e:
        print(f"⚠️ {e}")
        return False

def run_agent(name, args):
    env = os.environ.copy()
    env["ANTHROPIC_BASE_URL"] = f"{OMNIROUTE}/v1"
    env["ANTHROPIC_AUTH_TOKEN"] = env.get("OMNIROUTE_API_KEY", "no-key")
    env["GOOGLE_GEMINI_BASE_URL"] = f"{OMNIROUTE}/v1"
    env["GOOGLE_GEMINI_API_KEY"] = env.get("OMNIROUTE_API_KEY", "no-key")
    print(f"▶️ {name}")
    sys.exit(subprocess.call(args, env=env, cwd=ROOT))

if __name__ == "__main__":
    load_env()
    if len(sys.argv) < 2:
        print("Usage: orchestrate.py {health|claude|gemini|status|deploy}")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "health": check_omniroute()
    elif cmd == "status":
        try:
            with urllib.request.urlopen(f"{WORKER}/health", timeout=30) as r:
                print(r.read().decode())
        except Exception as e: print(f"❌ {e}")
    elif cmd == "claude": run_agent("Claude Code", ["claude"] + sys.argv[2:])
    elif cmd == "gemini": run_agent("Gemini CLI", ["gemini"] + sys.argv[2:])
    elif cmd == "deploy":
        subprocess.run(["git", "commit", "--allow-empty", "-m", "chore: rebuild"], cwd=ROOT)
        subprocess.run(["git", "push", "origin", "main"], cwd=ROOT)
