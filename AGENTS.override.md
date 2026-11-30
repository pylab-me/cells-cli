# AGENTS.override.md

- Convention first, semantics first: one concept, one name. Small DDD,
  no speculative abstractions or directories.
- App owns registration, dispatch, source order and CLI asyncio Runner lifetime.
  Resolver applies precedence (CLI first, default last); Parser owns argv/help;
  Command owns declarations/conversion; Session owns presentation I/O.
  Lower layers never import App; `cells.cli` must not load argparse.
  Embedded `run_async` uses the caller's loop; preserve cancellation.
- Preserve public behavior unless approved. Module-level imports; no import-time
  I/O, implicit environment mutation or per-command loop creation.
- Use concise Google-style docstrings for public APIs; explain WHY and invariants in comments.
  Use `# @AI:` / `# @Human:` only for meaningful, attributable decisions.
- README covers cells-cli usage and essential contracts. Keep other details in
  code and behavioral tests; no redundant docs, drafts or audit logs.
- Test behavior, failures and public contracts. Ruff owns lint/format; Linux-only
  read-only PR checks using ruff.toml. No redundant style or inventory gates.
- Focused Conventional Commits; feat/fix/refactor/docs/ci branches.
  `__version__` is canonical; no unsolicited version bumps or unverified claims.
