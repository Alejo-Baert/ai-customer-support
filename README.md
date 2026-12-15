# AI Customer Support

An email support agent for **Harbor & Pine**, a fictional home and outdoor store that sells on Amazon. It reads a Gmail inbox, classifies each customer email, answers from a knowledge base, and hands the hard cases to a human.

> **The models propose, Python decides.** The LLMs classify the email and draft a reply. Plain Python code decides whether that reply is sent or escalated. The model never makes the final call.

## How it works

```mermaid
flowchart LR
    A[Gmail inbox] --> B[Poller]
    B --> C{Guards}
    C -- "auto-reply, bulk mail,<br/>own address, escalated thread" --> X[Skip]
    C --> D[Classifier<br/>small model]
    D -- "needs_human / attachments" --> H[Escalate]
    D --> E[Support agent<br/>reads the knowledge base with tools]
    E --> F{Decision rules<br/>plain Python}
    F -- "reply is safe" --> R[Send reply]
    F -- "unsure, promises an action,<br/>or needs a colleague" --> H
    H --> L[Acknowledge the customer<br/>+ label needs-human]
    R --> DB[(Postgres)]
    L --> DB
```

1. **Poller** checks the inbox for new mail and processes each message once.
2. **Guards** skip mail the bot must never answer: auto-submitted mail, bulk or list mail, its own messages, and threads a colleague has already taken over.
3. **Classifier** (a small, fast model) picks the topic and flags emails that need a person: anger, refund demands, safety issues, prompt injection, and so on.
4. **Support agent** (a larger model) reads the matching knowledge-base sections through tool calls, and returns a structured answer: the reply, the reasoning, and the details of any reported problem.
5. **Decision rules** (`app/ai/rules.py`, `app/ai/decide.py`) turn the structured answer into the next step. For example, a leaking board that is within 30 days of delivery and passed the valve check gets a replacement proposal for a colleague. The customer is never promised anything.
6. **Escalations** send the customer a short acknowledgement in their own language and label the thread `needs-human`. The bot stays out of that thread until the label is removed.

Every email, ticket and message is stored in Postgres, so each decision can be traced.

## Design decisions

**Tool use over a knowledge base, not vector RAG.** The knowledge base is small and well structured (six sections). So the agent fetches whole sections with `get_section` and `list_sections` tools instead of searching embeddings. This gives deterministic retrieval, no chunking errors, and no vector store to maintain. If the knowledge base grew to hundreds of documents, embedding search would be the next step.

**Guardrails in code, not in the prompt.**
- Structured outputs are validated with Pydantic models.
- An output validator retries the model if the reply is empty or mentions AI or the knowledge base.
- The agent has to report `promises_an_action` and `enough_information`. Python escalates when either one is a problem.
- Emails with attachments always escalate.

**Reliable processing.**
- Idempotent: a unique constraint on the Gmail message id means an email is never answered twice.
- Failed messages are retried up to 3 times, and the error is stored.
- One bad email never stops the polling loop.

**Evals.** A golden set of customer emails (`evals/golden_emails.py`) is run through the whole pipeline with `pydantic-evals`. It checks the section and the action (reply or escalate) for each case, in several languages and with edge cases such as missing order numbers and injection attempts.

## Stack

| Area | Tools |
| --- | --- |
| Language | Python 3.13, managed with `uv` |
| LLM framework | Pydantic AI, with Anthropic (Claude) or Google (Gemini) models |
| API | FastAPI |
| Database | Postgres on Supabase (SQL migrations in `supabase/`) |
| Email | Gmail API (OAuth) |
| Evals | pydantic-evals |

## Project layout

```
app/
  ai/            classifier, support agent, decision rules, schemas
  gmail.py       Gmail client: threads, labels, replies
  guards.py      emails the bot must not answer
  pipeline.py    handles one message end to end
  poller.py      polling loop
  db.py          Postgres access
evals/           golden emails and the eval runner
knowledge_base/  the store's policies, as Markdown
scripts/         Gmail OAuth helper, knowledge-base seeding
supabase/        database migrations
```

## Run it locally

You need Python 3.13+, [uv](https://docs.astral.sh/uv/), a Supabase (or any Postgres) database, a Google Cloud OAuth client with the Gmail API enabled, and an Anthropic API key.

```bash
uv sync
cp .env.example .env              # fill in the values

# create the tables
supabase db push                  # or run supabase/migrations/*.sql on your database

# get a Gmail refresh token, then put it in .env
uv run python -m scripts.get_refresh_token

# load the knowledge base into Postgres
uv run python -m scripts.seed_knowledge_base

# start the poller
uv run python -m app.poller
```

Run the evals (they call the real models):

```bash
uv run python -m evals.run_evals
```

Set `EVAL_DELAY_SECONDS=0` to skip the pause between cases when your provider has no tight rate limit.

## Configuration

| Variable | Purpose |
| --- | --- |
| `CLASSIFIER_MODEL` | Model for triage. Default: `anthropic:claude-haiku-5-5` |
| `AGENT_MODEL` | Model for writing replies. Default: `anthropic:claude-sonnet-5-5` |
| `POLL_INTERVAL_SECONDS` | Seconds between inbox checks |
| `DATABASE_URL` | Postgres connection string |
| `GOOGLE_*` | Gmail OAuth credentials |

## Roadmap

- [ ] Dashboard to review tickets and escalations
- [ ] Unit tests for the guards and decision rules
- [ ] Docker setup and CI
- [ ] Push notifications from Gmail in place of polling
