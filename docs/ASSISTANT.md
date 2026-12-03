# Tooba Foundation AI — setup and status

The assistant is a separate module (`assistant/`, URL prefix `/assistant`, database schema `ai`).
It never changes the loan portal's tables, and it is off unless `ASSISTANT_ENABLED=1`.
The full audit and phase plan is in the project's "Tooba Foundation AI: Audit and Implementation Plan" document.

## Phase 1 (this release): foundation
- `assistant/config.py`: settings from environment variables (no keys in code).
- `assistant/providers.py`: provider wrapper (Gemini). Chat, streaming and embeddings go through it, so the
  model or vendor can be changed in one place. Errors become `ProviderError` with the key hidden.
- `assistant/schema.py`: checks that the `ai` migration and pgvector are in place.
- `/assistant/status` (Admin only): shows provider settings and database readiness, and
  *Connection test karein* makes one real tiny request (a one-word reply plus one embedding). Each test is written to the audit log.
- `supabase/migrations/20261203000000_ai_assistant_foundation.sql`: `vector` extension, `ai` schema, tables for the knowledge base
  (documents with versions, chunks with 768-dimension embeddings and full-text index), conversations, messages, feedback,
  unanswered questions, tool-call audit (append-only) and rate limits. Row Level Security on every table:
  - documents: `public` for every signed-in actor, `staff` for staff, `admin` for Admin; only Admin can add or change;
  - conversations and messages: only their owner (Admin may read, for answer-quality review);
  - tool-call audit: insert as yourself only, never edited or deleted.
  Undo: `supabase/rollback/20261203000000_ai_assistant_foundation_rollback.sql` (deletes all assistant data, not loan data).

## Turning it on
1. Run the migration in the Supabase SQL editor (after review). The loan portal does not need it.
2. In Vercel add `GEMINI_API_KEY` (Google AI Studio) and `ASSISTANT_ENABLED=1`, then redeploy.
3. Log in as Admin, open *AI Assistant* in the menu, press *Connection test karein*.

## Environment variables
| Name | Default | Purpose |
|---|---|---|
| `ASSISTANT_ENABLED` | `0` | Master switch; when off every `/assistant` URL is 404 and no menu link shows |
| `GEMINI_API_KEY` | none | Google AI Studio key (server only) |
| `ASSISTANT_PROVIDER` | `gemini` | Only `gemini` is implemented |
| `ASSISTANT_CHAT_MODEL` | `gemini-3.8-flash` | Answers |
| `ASSISTANT_FAST_MODEL` | `gemini-3.5-flash-lite` | Cheap helper steps and the connection test |
| `ASSISTANT_EMBED_MODEL` | `gemini-embedding-001` | Embeddings, always 768 dimensions to match the database |
| `ASSISTANT_TIMEOUT_SECONDS` | `60` | Provider request timeout |

## Branding
The original reference image for the assistant's avatar is kept unchanged at `static/assistant/avatar-reference.jpg`.

## Tests
`pytest tests/test_assistant_foundation.py` (SQLite). With PostgreSQL + pgvector
(`TEST_PG="host=… port=… user=postgres" pytest tests`) the migration and its Row Level Security are tested too.
