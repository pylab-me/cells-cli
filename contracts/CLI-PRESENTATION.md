# CLI presentation contract (draft)

Source reference: Rust cli-kit v0.3.0. Python distribution cells-cli v0.2.0.

- Parser-independent line-mode presentation; no command side effects inside the library.
- Menu and direct argv dispatch to the same application handler.
- Navigation: q/back/cancel returns Back; qq/quit/exit and EOF return QuitAll; an application failure is not navigation.
- Shared session input and output; no hidden process-level I/O within injected sessions.
- Menu order follows declaration; matching tokens include number/key/label/aliases. Python rejects ambiguous tokens and uses casefold; Rust behavior differs and requires separate agreement.
- Layout uses display cells, never code point count; grapheme-safe truncation and wrapping. Styled text must be measured without ANSI sequences. Python strips ANSI for cutting/wrapping; Rust compatibility to be reviewed.
- Color auto: NO_COLOR takes precedence over CLICOLOR_FORCE, then TTY and TERM. Explicit color choice overrides environment. Python uses the actual output stream, unlike the current Rust implementation.
- Banner is application identity, independent of menu. Python adds explicit entry mode, policy, display-once lifecycle and four styles. Rust does not yet implement the same API.

This is a draft contract, not a verified cross-language conformance claim. Python tests cover the Python behavior. Port the same fixtures to Rust only after reviewing the intentional deviations.
