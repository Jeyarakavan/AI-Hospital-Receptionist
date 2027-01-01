# AI agents

A starting point for an assistant that answers phone calls, patients at home and patients on a ward. **It is off by default, and it is not ready for real patients.** The hospital works fully without it.

## How a message travels

```mermaid
flowchart TD
  P[Patient portal] --> O[Orchestrator]
  W[Ward patient] --> O
  C[Phone call] --> V[voice.py] --> O
  O --> S{Safety agent: danger?}
  S -- yes --> E[Say 1990 or call bell, alert staff]
  S -- no --> F{Already in a conversation?}
  F -- yes --> A[Same agent continues]
  F -- no --> I[Intent: rules, then optional model]
  I --> B[Booking] & X[Cancel] & N[Information] & R[Ward] & H[Person]
  B --> D[(Same services as the staff screens)]
  R --> Q[Requests list for staff]
  H --> Q
```

## Rules that must stay true

1. **Safety runs first**, on every message, with fixed rules and no language model.
2. **The model only sorts messages** into a fixed list. It never books, answers medical questions or decides urgency. NIC and phone numbers are removed before it sees text.
3. **Agents use the normal services**, such as `appointments.services.book_online`. They cannot skip a rule.
4. **A caller is never identified for certain.** NIC and caller numbers can be copied. So a call makes a request, and a person confirms it. The assistant never says whether a NIC is registered.
5. **Nothing is promised before it is saved.** "I have alerted the staff" is said only after the request exists.
6. **The ward agent passes every need to a nurse** and gives no advice.

## Old agents and new agents

| Version 1 | What it did, and the problem | Version 2 |
|---|---|---|
| `orchestrator` | Chose an agent. Cancelling only asked for a name and phone, and never cancelled | `orchestrator.py` |
| `intent_agent` | Needed a model for every message | `intent.py`: rules first, the model is optional |
| `triage_agent` | Needed a model. Told people to call 119, which is the police. Said staff were alerted, but nobody was | `safety.py`: fixed rules, 1990, a real alert |
| `form_flow_agent` | Asked one question at a time. The doctor list was forgotten after each message, so choosing by number failed. "ear" also matched inside other words | `booking.py`: the list is saved, whole words only |
| `appointment_agent` | A second booking flow that nothing used | Merged into `booking.py` |
| `database_agent` | Its own copy of the booking rules. It could also register doctors | Removed. Agents use the normal services |
| `info_agent` | A model wrote the answers, with an invented address and opening hours | `info.py`: only facts from the hospital's settings |
| `memory_agent` | Kept in one server process, and lost at every restart | `Conversation` and `Turn` tables, with numbers masked |
| `notification_agent` | Errors were hidden when MongoDB was down | `handoff.py` and a page for staff |
| `voice_agent` | Saved recordings to disk, and loaded a large speech model | `voice.py`: the phone provider does the speech |
| `llm_service` | Printed part of the secret key in the log | `llm.py` |
| None | Nothing for ward patients | `ward.py` |

## Try it

In `backend/.env`:

```
AI_ENABLED=true
```

Patients get **Ask the assistant**, and staff get **Assistant requests**. This uses rules only, so nothing leaves the server.

To add a model, set `AI_LLM_URL` and `AI_LLM_MODEL`. Any address that follows the OpenAI chat format works, including a model on the hospital's own server. That is the best choice for health data.

For phone calls, point a Twilio number to `https://your-hospital/api/ai/call/`, and set `TWILIO_AUTH_TOKEN` and `FRONTEND_URL`. This was tested with signed example requests, **not with a real phone call**.

Delete old conversations every night with `python manage.py delete_old_conversations --days 30`.

## Add an agent

1. Make a class in `ai_agents/agents/` with a `name` and a `handle(text)` method. Use `self.ask(...)` to ask a question and `self.finish(...)` to end.
2. Register it in `AGENTS` in `orchestrator.py`, and add its words to `intent.py`.
3. Change data only through a service. If you are not certain who is speaking, use `hand_over(...)`.
4. Add a test in `tests/test_ai_agents.py`.

## Before real patients

- [ ] A clinician has reviewed the emergency words. They are English only, and a short list cannot catch everything.
- [ ] Sinhala and Tamil work, in speech and in text.
- [ ] Somebody watches the requests list day and night.
- [ ] Callers know that they are speaking to a machine, and that calls are handled by an outside company.
- [ ] Data protection has been checked for every outside service.
