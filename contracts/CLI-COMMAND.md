# Python command contract (v0.2.0)

The presentation contract remains independent of parsers. App compiles a CommandSpec and ArgumentSpec into argparse, a menu, prompts, and help. The handler is invoked only after resolution. No second handler implementation.

Source precedence: argv > process env > ordered dotenv files (last wins) > explicit TOML/mapping > default. No implicit filesystem discovery or environment mutation in App. Missing and empty differ. An invalid winning value fails; only explicit edits can replace it. CLI options, typed config, defaults and prompts share conversion and validation. Menu mode edits resolved defaults, direct mode prompts only for missing values and only on a TTY. Noninteractive and machine mode never automatically prompt. Navigation is not a business error. Handler exceptions are not parser failures.

The adapter supports named scalar options, short options, positionals, nested command paths, boolean flags, choices and custom converters/validators. It does not implement list/repeated options, variadics, mutually exclusive groups, password prompts, shell completion or a JSON output protocol. The standalone presentation API continues to support application-owned parsers.

Python-specific extension; not a claim of Rust parity.
