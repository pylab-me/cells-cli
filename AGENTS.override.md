# cells-cli engineering policy

- Prefer conventional Python and industry names with precise observable semantics.
  Use small domain boundaries, high cohesion and low coupling. Add a module only when
  it owns a distinct responsibility; no speculative framework layers or empty directories.
  One concept has one canonical name. Names distinguish pure rendering, I/O, parsing,
  environment lookup and command execution. Do not retain aliases without a real
  compatibility obligation.
- App is the composition root: registration, routing and handler invocation. Command
  declarations own conversion and validation; parser owns argv/help. App declares the
  deployment source order once; resolver applies it and owns form completion. Explicit CLI
  stays first and declared defaults last; intermediate sources are ordered by the application. Presentation owns line-mode I/O
  and layout. No lower-level module may depend on App. Importing cells.cli must not
  load the application or argparse adapter; use cells.cli.app explicitly.
  App owns CLI asyncio Runner lifetime; embedded run_async uses the caller's loop.
  Do not wrap handlers at registration, start a loop per command, or hide cancellation.
- Preserve public imports and behavior unless a migration is explicitly approved.
  Keep imports at module scope, no import-time I/O or implicit configuration mutation.
- Comments explain WHY, ownership, invariants and non-obvious tradeoffs, not syntax.
  Use meaningful docstrings for public APIs and selective `# @AI:` / `# @Human:`
  markers for genuinely attributable durable decisions. Do not add boilerplate.
- README owns the concise user guide and essential behavior contracts. Keep detailed
  invariants near their implementation and in behavioral tests. Do not create a docs/
  hierarchy, separate contracts or ADRs without a demonstrated need. Delete redundant
  descriptions, drafts, roadmaps, verification ledgers and temporary notes.
- Keep tests behavioral: verify input, output, failure paths, source priority, navigation
  and public contracts. Ruff owns formatting and lint; no duplicated style/inventory
  gates. Ordinary PR CI is read-only, Linux only, using the supplied ruff.toml.
- Use focused Conventional Commits and feature/fix/refactor/docs/ci branches.
  Use __version__ as the single package version source. Do not bump versions for
  routine changes or claim checks not actually run.
