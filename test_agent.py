"""python test_agent.py: the API agent loop against a scripted model, no key or network needed."""
import asyncio, json, os

os.environ["LLM_API_KEY"] = "test"
import httpx
import api_agent

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"], "additionalProperties": False}
sse = lambda *chunks: httpx.Response(200, text="".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n")
part = lambda **f: {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": f}]}}]}
END = {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}
call = lambda name, args: sse(part(name=name, arguments=args[:4]), part(arguments=args[4:]), END)
script = [httpx.Response(404, text="model withdrawn"),               # first model gone: move to the next
          httpx.Response(429, headers={"retry-after": "0"}),         # busy: wait and retry
          sse(part(name="submit", arguments='{"n"')),               # cut off mid-answer: ask again
          call("read_page", '{"url": "http://127.0.0.1/"}'),         # a private address is refused and the run goes on
          call("submit", "not json"), call("submit", '{"n": "x"}'),  # bad results go back to the model
          call("submit", '{"n": 7}')]
seen, real = [], httpx.AsyncClient


def answer(request):
    seen.append(json.loads(request.content))
    return script.pop(0)


httpx.AsyncClient = lambda **k: real(transport=httpx.MockTransport(answer), **k)
events = []
r = asyncio.run(api_agent.run("go", SCHEMA, events.append, "sys", True))
assert r == {"data": {"n": 7}, "usd": 0, "model": api_agent.MODELS[1]}, r
assert [s["model"] for s in seen][:2] == api_agent.MODELS[:2]
tool_replies = [m["content"] for m in seen[-1]["messages"] if m["role"] == "tool"]
assert "private address refused" in tool_replies[0] and "not a valid JSON" in tool_replies[1] and "Rejected" in tool_replies[2], tool_replies
assert events == ["Reading http://127.0.0.1/"]
shape = {"type": "object", "properties": {"why": {"type": "string"}, "ok": {"type": "boolean"}, "xs": {"type": "array", "items": {"type": "integer"}}}}
assert api_agent.tidy({"xs": "[1, 2]", "extra": 1}, shape) == {"why": "", "xs": [1, 2]}, "a missing yes/no must still be rejected"
print("ok")
