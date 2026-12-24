# OAuth Ready

Look up an app and see what it takes to get your OAuth app ready: the wait, the work, who does each step, and what blocks approval.
If there is no guide yet, an agent investigates the provider and writes one while you watch.

**Live demo:** https://oauth-ready-production.up.railway.app

## Run it

Needs [uv](https://docs.astral.sh/uv/) and one of these to write new guides (the library works without either):

- `LLM_API_KEY`: a key for any OpenAI-compatible API. The default is [NVIDIA NIM](https://build.nvidia.com), free for prototyping. Put it in `.env`.
- [Claude Code](https://code.claude.com), logged in. Used when `LLM_API_KEY` is not set.

    uv sync
    uv run --env-file .env uvicorn app:app --port 8017   # http://localhost:8017 (drop --env-file for Claude Code)
    uv run python test_checks.py              # evidence check and URL guard
    uv run python test_agent.py               # the agent loop, against a scripted model
    uv run python guide.py Notion HubSpot     # add guides to the library

`Dockerfile` is for hosting: set `LLM_API_KEY` and mount a volume at `/data`.
Optional settings: `LLM_BASE_URL`, `LLM_MODELS` (tried in order), `MODEL`, `JUDGE_MODEL`, `MAX_USD_PER_GUIDE`, `PER_VISITOR`, `PER_DAY`.

## The problem, as I understand it

A provider OAuth app is the developer's identity with that provider. Users approve *that app*, so the provider decides who it may serve.
"How long does approval take?" is therefore the wrong first question. The useful one is **who can connect at each stage**: only me, a limited
group, or anyone. Slack, Gmail and Strava all let you start today and stop you at different points later.

## Key decisions

- **Lead with the verdict and the stages.** The steps come after, because the verdict can end the project. Strava's API policy bans AI applications.
- **Every step has an owner.** Agent, you, or agent drafts and you submit. "Copy prompt for your agent" hands over the guide as Markdown.
- **Three evidence labels.** *Tested* (our code called the endpoint, or for Linear we did the real setup), *backed by a quote*, and *uncertain*. Time estimates are always labelled.
- **The model does not grade itself.**
  1. The agent drafts, with a word-for-word quote for each claim.
  2. Code fetches each page again and looks for the quote. If the wording is slightly off, the closest real passage replaces it.
  3. A separate model call, without the draft or any tools, checks that the quote supports the claim.
  4. Failures go back to the agent once. What still fails is shown as uncertain. The guide lists what was sent back.
- **Read-only agent.** It can search, read public pages and test an OAuth endpoint with a made-up client ID. It cannot log in, register or submit.
- **Mentions Composio's managed app when there is one,** since the fastest path may be not registering an app yet. `catalog.json` is a copy of
  [the managed-auth directory](https://docs.composio.dev/toolkits/managed-auth) from 23 December 2026.

- **Two engines, one set of checks.** I wrote the library with Claude, except Discord, which the free model wrote and I corrected (three small slips). The live demo runs on a free open model (Nemotron on NVIDIA NIM) with Exa's keyless
  web search, so the demo costs nothing to run. The checks are the same for both, so a weaker model shows up as more "uncertain" labels, not as hidden errors.

## What I learned and corrected

- **Free models misquote slightly.** In the first Notion run, 5 of 10 quotes had small wording changes and were rejected. Swapping in the real passage and
  judging that instead fixed most of them. Discord then had 8 of 8 claims backed.
- **A real quote is not proof.** The first checker only confirmed that quotes existed. It passed "apps are private by default" on a sentence that
  never said so. That led to the second model.
- **Then the check was too strict.** Judging quotes without the text around them rejected valid claims. It now sees the surrounding passage.
- **Two runs can disagree.** One Gmail run found Google's rule for AI agents from 1 February 2027 and the next missed it. Every investigation must now
  look for AI-use rules and dated changes.
- **Doing it for real found what the docs-only run missed.** On 24 December 2026 I set up a private Linear app with a browser agent and ran sign-in, an API call,
  a refresh and a revoke. A new workspace blocks the app form until onboarding is done, PKCE worked without the client secret, and a missing scope returns
  HTTP 400 rather than 403. The Linear guide now includes all three.
- **Some apps have no OAuth.** Hacker News gets a guide that says so. Nonsense input is refused.

## Limitations

- Only Linear was set up for real: one private, read-only app in one workspace. Public distribution and a second workspace were not tried. For the other
  apps "tested" covers public endpoints and metadata only, and console button names come from docs. Nothing was submitted for review.
- Hands-on results are added to the guide file by hand. Regenerating that guide overwrites them.
- Pages that need JavaScript or a login cannot be read, so facts that live only there come out as uncertain or missing.
- The checks catch unsupported claims, not omissions. A guide can be accurate and still miss a rule.
- Claims are checked. Sentences in the steps without a reference number are not.
- Guides are a snapshot. There is no automatic refresh.
- One server process, with jobs and limits held in memory. A restart loses runs in progress.
- The live demo depends on free services that can be slow, busy or withdrawn. My test runs took 4.5 to 10 minutes. With Claude it was about 1 to 3 minutes
  and $0.40 to $0.75 at list prices.
- NVIDIA's free access is for prototyping. A real launch would need a paid model.

## Files

`guide.py` investigation and checks · `api_agent.py` the agent on an OpenAI-compatible API · `web.py` page reader and endpoint test · `tools.py` the agent's tools · `app.py` site · `guides/` library
