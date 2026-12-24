# {{ g.app }} OAuth app: {{ g.verdict.headline }}

{{ LEVELS[g.verdict.level] }}. Checked {{ g.checked_on }}. Web version: {{ url }}
References like [3] point to the evidence list. [3?] means we could not confirm it.
{% macro refs(ids) %}{% for i in ids %} [{{ num[i] }}{{ '?' if status[i]=='uncertain' }}]{% endfor %}{% endmacro %}
- Hands-on time (estimate): {{ g.verdict.hands_on }}
- Approval wait ({{ BASIS[g.verdict.wait_basis] }}): {{ g.verdict.approval_wait }}
- Cost: {{ g.verdict.cost or 'Not found' }}
- Before approval: {{ g.verdict.before_approval }}{{ refs(g.verdict.claim_ids) }}
{% if g.tried %}- {{ g.tried.title }} {{ g.tried.text }}{{ refs(g.tried.claim_ids) }}
{% endif %}
## Who can connect, and when
{% for s in g.stages %}
- **{{ s.name }}**: {{ s.who_can_connect }} Needs: {{ s.needs }} Wait: {{ s.wait }}{% endfor %}

## Have these ready
{% for p in g.prepare %}
- {{ p }}{% endfor %}

## Steps
{% for s in g.steps %}
{{ loop.index }}. **{{ s.title }}** ({{ OWNERS[s.owner] }}, {{ s.minutes }})
   {{ s.how }}{{ refs(s.claim_ids) }}
   Done when: {{ s.done_when }} {{ s.link }}
{% endfor %}
## Scopes
{% for s in g.scopes %}
- `{{ s.scope }}`: {{ s.use }} {{ s.impact }}{% endfor %}

## If you get stuck
{% for b in g.blockers %}
- **{{ b.symptom }}** {{ b.cause }} Do this: {{ b.fix }}{{ refs(b.claim_ids) }}{% endfor %}

## Ask the provider
{% for a in g.ask_provider %}
- {{ a.question }} ({{ a.where }}){% endfor %}

## Endpoints
{% for k, v in g.endpoints.items() if v %}
- {{ k }}: {{ v }}{% endfor %}

## Evidence
{% for c in g.claims %}
{{ num[c.id] }}. [{{ c.status }}] {{ c.text }}{% if c.quote and c.status=='sourced' %} "{{ c.quote }}"{% endif %} {{ c.url }}{% if c.why %} ({{ c.why }}){% endif %}{% endfor %}
