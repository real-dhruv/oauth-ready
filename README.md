# OAuth Ready

Look up an app and see what it takes to get your OAuth app ready: the wait, the work, who does each step, and what blocks approval.
If there is no guide yet, an agent investigates the provider and writes one while you watch.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and [Claude Code](https://code.claude.com) (logged in, or `ANTHROPIC_API_KEY` set).

    uv sync
    uv run uvicorn app:app --port 8017        # http://localhost:8017
    uv run python test_checks.py              # evidence check and URL guard
    uv run python guide.py Notion HubSpot     # add guides to the library

`Dockerfile` is for hosting: set `ANTHROPIC_API_KEY` and mount a volume at `/data`.
Optional settings: `MODEL`, `JUDGE_MODEL`, `MAX_USD_PER_GUIDE`, `PER_VISITOR`, `PER_DAY`.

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
  2. Code fetches each page again and looks for the quote.
  3. A second model, without the draft or any tools, checks that the quote supports the claim.
  4. Failures go back to the agent once. What still fails is shown as uncertain. The guide lists what was sent back.
- **Read-only agent.** It can search, read public pages and test an OAuth endpoint with a made-up client ID. It cannot log in, register or submit.
- **Mentions Composio's managed app when there is one,** since the fastest path may be not registering an app yet. `catalog.json` is a copy of
  [the managed-auth directory](https://docs.composio.dev/toolkits/managed-auth) from 23 December 2026.

## What I learned and corrected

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
- In my runs a guide took about 1 to 3 minutes and $0.40 to $0.75 at list prices.

## Files

`guide.py` investigation and checks · `web.py` page reader and endpoint test · `tools.py` the agent's tools · `app.py` site · `guides/` library
