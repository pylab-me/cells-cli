# CLI contract

## Command application

`App` derives argument parsing, help, menus and prompts from one declaration.
The optional stdlib argparse adapter never runs a second implementation of a handler.
The presentation API may be used independently with any parser.

- Supported: named scalar options, short options, positional arguments, nested command paths,
  boolean flags, choices, custom conversion and validation. A command path cannot be both
  a group and a leaf. `--color` and `--version` are root options.
- `Annotated[T, Argument(...)]` supports a normal function default; alternatively use
  `T = Argument(default=..., ...)`. Custom conversion receives the original source value;
  validators return None or raise ValueError. Choices are checked after conversion.
- Source precedence: explicit argv > process environment > explicit dotenv files (last wins)
  > TOML or mapping > declared default. Empty, false and zero are present values. Invalid
  winning values fail rather than falling through. App does not implicitly scan files or
  modify the environment.
- Menu mode permits editing resolved values; Enter retains the validated typed value.
  Direct mode prompts only for missing values. `prompt=False` disables that field's prompt.
  Noninteractive and machine modes never automatically prompt; missing required values fail.
- Help and version do not require loading configuration. Help shows declared defaults,
  configuration keys and choices. Do not put secrets in defaults or editable prompts.
- `App.run()` returns 0 for successful navigation, 2 for parser/resolution failures,
  or the handler's integer exit code. Other handler exceptions propagate. Machine mode
  suppresses library banners, color and prompts; structured output belongs to the handler.
- Unsupported: collection/repeated options, variadics, mutual exclusion, password masking,
  shell completion and a built-in JSON protocol.

## Configuration

Dotenv supports KEY=VALUE, optional export, surrounding quotes and full-line comments.
It does not perform expansion, shell evaluation, interpolation, inline comments or
multiline parsing. App uses strict parsing; standalone parsing defaults to permissive.
Standalone load helpers can update process environment explicitly (default True);
`update_process_env=False` disables mutation. Standalone `get_env` uses its historical
empty/whitespace fallback; App distinguishes missing and empty.

`parse_human_int` accepts K/M/G/T/P (decimal) and Ki/Mi/Gi/Ti/Pi (binary) with exact
string arithmetic, rejects bool and non-finite input, truncates fractional results toward
zero, and does not accept signed strings. `format_human_int` is approximate display,
not a lossless serializer. `parse_bool` rejects unknown values; `is_env_true` retains
truthy-membership behavior.

## Presentation

- Line mode only: no raw mode, alternate screen, cursor movement, or screen redraw.
- Session owns input, output and color policy. Injected streams are never replaced with
  hidden standard streams. A supplied Session owns its banner; errors can use a separate
  injected error stream.
- Menu order follows declaration. Number, key, label and aliases match normalized
  tokens; ambiguous and reserved tokens are rejected.
- q/back/cancel leave the current action; qq/quit/exit and EOF end the session.
  `PromptInterruptError` (alias `PromptInterrupt`) is navigation, not business failure.
  `ask_parsed` retries ValueError only. Other application exceptions and KeyboardInterrupt
  propagate.
- Layout measures terminal cells rather than code points, strips supported ANSI sequences
  for width and uses grapheme boundaries. Wrapping and truncation return plain text;
  style after layout. Width uses stdlib Unicode categories and East Asian Width, plus
  common emoji cluster rules; ambiguous characters are narrow, combining marks and
  controls are zero-width. This is a terminal-cell estimate, not a universal terminal
  rendering guarantee (complex scripts and fonts may differ). Sanitize untrusted
  control characters before rendering.
- Color AUTO checks NO_COLOR, CLICOLOR_FORCE, then the actual output TTY and TERM.
  ALWAYS and NEVER override the environment.

## Banner

Banner is application identity, independent of menus; construction has no output side
effects. The entry supplies the mode. AUTO shows interactive and fallback-help banners;
ALWAYS additionally permits direct/help modes; NEVER suppresses all. Machine and version
modes never emit banners. App's explicit help/version parsing exits without an extra
banner. A successful banner is shown once per session. Non-TTY and fallback-help
banners use plain styling. Custom artwork that exceeds the width falls back to compact
layout.

## Package

Distribution `cells-cli`, namespace `cells.cli`, version in `cells/cli/version.py`.
No top-level `cells/__init__.py`. Python 3.13+; the sole runtime dependency is regex, for Unicode grapheme boundaries and emoji properties.
Rust parity, real-terminal smoke and Windows/macOS verification are not implied by Linux CI.
