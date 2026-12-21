# koala-handoff
Claude Code plugin that saves decisions, outcomes and handoffs to koala-rust so the next agent starts fast.

## Requirements
`koala-rust` at `~/.cargo/bin/koala-rust`, plus `python3`. Memory lives in `~/.koala` on each machine and is not synced by this plugin.

## Install
    claude plugin marketplace add dbillion/koala-rust
    claude plugin install koala-handoff@koala-rust

Set `KOALA_CONTEXT_WINDOW` if your model's context window is not 200000 tokens.
