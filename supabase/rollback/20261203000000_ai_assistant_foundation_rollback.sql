-- =====================================================================================
-- UNDO for 20261203000000_ai_assistant_foundation.sql
--
-- WARNING: this deletes everything the assistant stored (knowledge base, chat history,
-- feedback, tool audit). Take a backup first. Loan data (schema `public`) is not touched.
-- The `vector` extension is left installed (harmless, and other things may use it);
-- remove it by hand with `drop extension vector;` if wanted.
-- =====================================================================================
begin;
drop schema if exists ai cascade;
commit;
