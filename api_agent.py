"""The same agent on any OpenAI-compatible API (default: NVIDIA NIM, free for prototyping). Used when LLM_API_KEY is set.
Web search is Exa's public MCP server, which needs no key."""
import asyncio, json, os, sys

import httpx
from jsonschema import Draft202012Validator

import web

BASE = os.environ.get("LLM_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
# tried in order: free endpoints get busy or are withdrawn without notice
MODELS = [m.strip() for m in os.environ.get("LLM_MODELS", "nvidia/nemotron-3.5-super-vl-120b-a12b,thinkingmachines/inkling-2-small,qwen/qwen4-35b-a3b").split(",") if m.strip()]
MAX_TURNS = 30


def _tool(name, description, params, required):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": params, "required": required}}}


_S = {"type": "string"}
RESEARCH = [
    _tool("web_search", "Search the web. Returns titles, URLs and highlights. Read a page before quoting it.", {"query": _S}, ["query"]),
    _tool("read_page", 'Read a public web page as raw text. Pass find="phrase" to get only the passages around that phrase. '
          "Quote from this output word for word: a checker re-fetches the page and rejects quotes that are not there.", {"url": _S, "find": _S}, ["url"]),
    _tool("probe_oauth", "Test an OAuth authorize endpoint with an invalid client ID and read the server's published OAuth metadata. "
          "Also pass the provider's official remote MCP server URL if it has one.", {"authorize_url": _S, "mcp_url": _S}, []),
]


def search(query: str) -> str:
    r = httpx.post("https://mcp.exa.ai/mcp", timeout=30, headers={"accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "web_search_exa", "arguments": {
            "query": query, "numResults": 6, "objective": "Rank the provider's own developer docs, terms and policies first."}}})
    r.raise_for_status()
    data = next((line[5:] for line in r.text.splitlines() if line.startswith("data:")), r.text)
    return "\n".join(c.get("text", "") for c in json.loads(data)["result"]["content"])[:9000]


def use_tool(name: str, a: dict) -> str:
    try:
        if name == "web_search":
            return search(a["query"])
        if name == "read_page":
            return web.read_page(a["url"], a.get("find") or "")
        if name == "probe_oauth":
            return json.dumps(web.probe_oauth(a.get("authorize_url") or "", a.get("mcp_url") or ""))
        return f"No tool called {name}."
    except Exception as e:
        return f"{name} failed: {str(e)[:300]}"


def describe(name: str, a: dict) -> str:
    if name == "web_search":
        return "Searching: " + str(a.get("query", ""))
    if name == "read_page":
        return "Reading " + str(a.get("url", "")) + (f" (looking for “{a['find']}”)" if a.get("find") else "")
    return "Testing the OAuth endpoint " + str(a.get("authorize_url") or a.get("mcp_url") or "")


async def _complete(client: httpx.AsyncClient, body: dict) -> dict:
    """Streamed, because a long answer sent in one piece gets cut off by the gateway."""
    text, calls, finish = "", {}, None
    async with client.stream("POST", BASE + "/chat/completions", json=body | {"stream": True}) as r:
        if r.status_code != 200:
            await r.aread()
            r.raise_for_status()
        async for line in r.aiter_lines():
            if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                continue
            choice = (json.loads(line[5:]).get("choices") or [{}])[0]
            delta, finish = choice.get("delta") or {}, choice.get("finish_reason") or finish
            text += delta.get("content") or ""
            for part in delta.get("tool_calls") or []:
                c = calls.setdefault(part.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                c["id"] = c["id"] or part.get("id") or ""
                f = part.get("function") or {}
                c["function"]["name"] = c["function"]["name"] or f.get("name") or ""
                c["function"]["arguments"] += f.get("arguments") or ""
    if not finish:
        raise httpx.ReadError("stream ended early")
    return {"content": text, "tool_calls": [calls[i] | {"id": calls[i]["id"] or f"call_{i}"} for i in sorted(calls)]}


async def _ask(client: httpx.AsyncClient, models: list[str], body: dict) -> dict:
    """One completion. Waits out rate limits and dropped connections, then moves on from a model that keeps failing."""
    while models:
        for attempt in range(4):
            wait = 5 * 2 ** attempt
            try:
                return await _complete(client, body | {"model": models[0]})
            except httpx.HTTPStatusError as e:
                r = e.response
                print("model call failed:", models[0], r.status_code, r.text[:300], file=sys.stderr)
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
                after = r.headers.get("retry-after", "")
                wait = int(after) if after.isdigit() else wait
            except httpx.TimeoutException:
                print("model call timed out:", models[0], file=sys.stderr)
                break
            except (httpx.HTTPError, ValueError) as e:
                print("model call failed:", models[0], repr(e)[:200], file=sys.stderr)
                if attempt == 2:
                    break
                wait = 1
            await asyncio.sleep(min(wait, 60))
        models.pop(0)
    raise RuntimeError("The free AI service is busy or unavailable right now. Try again in a few minutes.")


def tidy(v, schema: dict):
    """Fix slips that do not need another minute of model time: nested JSON sent as a string, a blank text field left out, extra fields."""
    kind = schema.get("type")
    if kind in ("array", "object") and isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return v
    if kind == "array" and isinstance(v, list):
        return [tidy(x, schema["items"]) for x in v]
    if kind == "object" and isinstance(v, dict):
        return {k: tidy(v[k], s) if k in v else "" for k, s in schema["properties"].items() if k in v or s == {"type": "string"}}
    return v


async def run(prompt: str, schema: dict, on_event, system: str, tools: bool, limit: int = 480) -> dict:
    submit = {"type": "function", "function": {"name": "submit", "description": "Return the finished result. Call this once, at the end.", "parameters": schema}}
    offered = (RESEARCH if tools else []) + [submit]
    messages = [{"role": "system", "content": system + "\nWhen you are finished, call submit with the complete result. Do not answer in plain text."},
                {"role": "user", "content": prompt}]
    # stop researching with time left to write the answer up
    write_by = asyncio.get_running_loop().time() + limit * 0.45
    models, valid = list(MODELS), Draft202012Validator(schema)
    headers = {"authorization": "Bearer " + os.environ["LLM_API_KEY"]}
    async with asyncio.timeout(limit), httpx.AsyncClient(headers=headers, timeout=75) as client:
        for turn in range(MAX_TURNS):
            last = turn >= MAX_TURNS - 6 or asyncio.get_running_loop().time() > write_by
            body = {"messages": messages, "tools": [submit] if last else offered, "max_tokens": 16000, "temperature": 0.2}
            m = await _ask(client, models, body)
            calls = m.get("tool_calls") or []
            messages.append({"role": "assistant", "content": m.get("content") or ""} | ({"tool_calls": calls} if calls else {}))
            if not calls:
                messages.append({"role": "user", "content": "Call submit with the complete result now, or use a tool to keep researching."})
            for c in calls:
                name = c["function"]["name"]
                try:
                    a = json.loads(c["function"]["arguments"] or "{}")
                    if not isinstance(a, dict):
                        raise ValueError
                except ValueError:
                    out = "The arguments were not a valid JSON object. Call the tool again."
                else:
                    if name == "submit":
                        a = tidy(a, schema)
                        errors = [f"{'/'.join(map(str, e.path)) or 'result'}: {e.message[:200]}" for e in valid.iter_errors(a)][:8]
                        if not errors:
                            return {"data": a, "usd": 0, "model": models[0]}
                        print("submit rejected:", errors, file=sys.stderr)
                        out = "Rejected. Fix these and call submit again with the complete result:\n" + "\n".join(errors)
                    else:
                        on_event(describe(name, a))
                        out = await asyncio.to_thread(use_tool, name, a)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
    raise RuntimeError("The agent stopped before finishing this guide. Try again.")
