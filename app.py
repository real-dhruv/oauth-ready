"""Web app: library, guide pages, live generation."""
import asyncio, json, os, time, uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

import guide

ROOT = Path(__file__).parent
CATALOG = json.loads((ROOT / "catalog.json").read_text())  # Composio's managed-auth directory, see README
BY_SLUG = {guide.slugify(c["name"]): c for c in CATALOG}
PER_VISITOR, PER_DAY = int(os.environ.get("PER_VISITOR", 5)), int(os.environ.get("PER_DAY", 40))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
tpl = Jinja2Templates(ROOT / "templates")
tpl.env.filters["safe_url"] = lambda u: u if str(u).startswith(("https://", "http://")) else ""
# ponytail: jobs and limits live in this process; move to a table if this ever runs on more than one worker
jobs: dict[str, dict] = {}
used: dict[tuple, int] = defaultdict(int)
slots = asyncio.Semaphore(2)

LEVELS = {"self-serve": "Do it yourself", "light-review": "Light review", "formal-review": "Formal review", "gated": "Access is gated"}
OWNERS = {"agent": "Agent can do it", "you": "Needs you", "together": "Agent drafts, you submit"}
BASIS = {"provider-stated": "stated by the provider", "estimate": "our estimate", "unknown": "not published", "none": "no review found"}
tpl.env.globals |= {"LEVELS": LEVELS, "OWNERS": OWNERS, "BASIS": BASIS}


@app.get("/")
def home(request: Request):
    lib = guide.library()
    have = {g["slug"] for g in lib}
    names = [{"n": c["name"], "s": s, "g": s in have, "m": c["managed"]} for s, c in BY_SLUG.items()]
    names += [{"n": g["app"], "s": g["slug"], "g": True, "m": False} for g in lib if g["slug"] not in BY_SLUG]
    return tpl.TemplateResponse(request, "home.html", {"library": lib, "names": names, "total": len(CATALOG)})


def _slug(name: str) -> str:
    host = name.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
    return guide.slugify(host.rsplit(".", 1)[0] if "." in host and " " not in host else name)


async def _run(job: dict, name: str, slug: str):
    def note(m):
        job["log"].append({"t": round(time.time() - job["start"]), "m": m})
    try:
        if slots.locked():
            note("Two other guides are being written. Yours is next")
        async with slots:
            job["start"] = time.time()
            g = await guide.investigate(name, note)
            guide.save(g, slug)
        job["done"] = f"/g/{slug}"
    except TimeoutError:
        job["error"] = "This took longer than 8 minutes, so we stopped it. Try the app's developer site address instead of its name."
    except RuntimeError as e:
        job["error"] = str(e)
    except Exception as e:
        print("job failed:", repr(e), flush=True)
        job["error"] = "Something broke on our side while writing this guide. Nothing was saved."


@app.post("/investigate")
async def start(request: Request, name: str = Form(max_length=100)):
    name = " ".join(name.split())
    slug = _slug(name)
    if not slug:
        return RedirectResponse("/", 303)
    if guide.load(slug):
        return RedirectResponse(f"/g/{slug}", 303)
    for jid, j in jobs.items():
        if j["slug"] == slug and not (j["done"] or j["error"]):
            return RedirectResponse(f"/live/{jid}", 303)
    ip, today = request.client.host, date.today()
    if used[ip, today] >= PER_VISITOR or used["all", today] >= PER_DAY:
        raise HTTPException(429, "Daily limit for live guides reached. The library still works, and limits reset tomorrow.")
    used[ip, today] += 1
    used["all", today] += 1
    jid = uuid.uuid4().hex[:12]
    jobs[jid] = {"slug": slug, "name": name, "log": [], "done": "", "error": "", "start": time.time()}
    jobs[jid]["task"] = asyncio.create_task(_run(jobs[jid], name, slug))
    return RedirectResponse(f"/live/{jid}", 303)


@app.get("/live/{jid}")
def live(request: Request, jid: str):
    if jid not in jobs:
        raise HTTPException(404, "That run is gone. If it finished, the guide is in the library.")
    return tpl.TemplateResponse(request, "live.html", {"jid": jid, "name": jobs[jid]["name"]})


@app.get("/api/live/{jid}")
def live_state(jid: str):
    if jid not in jobs:
        raise HTTPException(404)
    j = jobs[jid]
    return {k: j[k] for k in ("log", "done", "error")} | {"elapsed": round(time.time() - j["start"])}


def _context(slug: str) -> dict:
    g = guide.load(slug)
    if not g:
        raise HTTPException(404, "No guide for that app yet. Search for it on the home page to have one written.")
    order = [c["id"] for c in g["claims"]]
    counts = {s: sum(c["status"] == s for c in g["claims"]) for s in ("tested", "sourced", "uncertain")}
    return {"g": g, "slug": slug, "num": {i: n + 1 for n, i in enumerate(order)}, "status": {c["id"]: c["status"] for c in g["claims"]},
            "counts": counts, "composio": BY_SLUG.get(slug)}


@app.get("/g/{slug}.md")
def as_markdown(request: Request, slug: str):
    text = tpl.get_template("guide.md").render(**_context(slug), url=str(request.base_url) + f"g/{slug}")
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")


@app.get("/g/{slug}")
def show(request: Request, slug: str):
    return tpl.TemplateResponse(request, "guide.html", _context(slug))


@app.exception_handler(HTTPException)
def oops(request: Request, e: HTTPException):
    if request.url.path.startswith("/api/"):
        return PlainTextResponse(str(e.detail), e.status_code)
    return tpl.TemplateResponse(request, "error.html", {"message": e.detail}, status_code=e.status_code)
