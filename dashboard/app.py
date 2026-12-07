"""Pipeline dashboard. Start:  .venv\\Scripts\\python -m dashboard.app   then open http://localhost:8080
Login password = DASHBOARD_PASSWORD in .env."""
import hmac, json, os, secrets, sys, time
from pathlib import Path
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline import db, config, strategy  # noqa: E402

secret_file = ROOT / "data" / ".session_secret"
secret_file.parent.mkdir(exist_ok=True)
if not secret_file.exists():
    secret_file.write_text(secrets.token_hex(32))

app = FastAPI(docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=secret_file.read_text(), max_age=7 * 24 * 3600, same_site="strict")
HERE = Path(__file__).parent

def authed(req):
    return req.session.get("ok") is True

@app.get("/login", response_class=HTMLResponse)
def login_page(error: str = ""):
    html = (HERE / "login.html").read_text(encoding="utf-8")
    msg = {"bad": "Wrong password.", "unset": "Set DASHBOARD_PASSWORD in .env first, then restart."}.get(error, "")
    return html.replace("{{error}}", msg)

@app.post("/login")
def login(req: Request, password: str = Form(...)):
    want = os.getenv("DASHBOARD_PASSWORD", "")
    if not want:
        return RedirectResponse("/login?error=unset", status_code=303)
    if not hmac.compare_digest(password.encode(), want.encode()):
        time.sleep(1)
        return RedirectResponse("/login?error=bad", status_code=303)
    req.session["ok"] = True
    return RedirectResponse("/", status_code=303)

@app.get("/logout")
def logout(req: Request):
    req.session.clear()
    return RedirectResponse("/login", status_code=303)

@app.get("/")
def index(req: Request):
    if not authed(req):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(HERE / "index.html")

@app.get("/media/{item_id}/{name}")
def media(req: Request, item_id: int, name: str):
    if not authed(req) or name not in ("video.mp4", "thumb.png", "cover.jpg"):
        return JSONResponse({"error": "no"}, status_code=403)
    p = ROOT / "output" / str(item_id) / name
    return FileResponse(p) if p.exists() else JSONResponse({"error": "missing"}, status_code=404)

@app.get("/api/state")
def state(req: Request):
    if not authed(req):
        return JSONResponse({"error": "login"}, status_code=401)
    from pipeline import state as st
    return st.build()

if __name__ == "__main__":
    import uvicorn
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")  # set 0.0.0.0 to reach it from your phone on home Wi-Fi
    # pythonw (used by the logon task) has no console, so uvicorn's default log config fails
    log_config = uvicorn.config.LOGGING_CONFIG if sys.stderr else None
    uvicorn.run(app, host=host, port=int(os.getenv("DASHBOARD_PORT", "8080")), log_config=log_config)
