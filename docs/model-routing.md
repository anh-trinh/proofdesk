# Model and effort routing

Which Claude model and effort level each kind of task uses in this repository, and why. The
decision and its alternatives are in [ADR-0025](decisions/0025-usage-budget-on-claude-pro.md).

Sources, read on 29 November 2026:

- [Costs](https://code.claude.com/docs/en/costs)
- [Model configuration](https://code.claude.com/docs/en/model-config)
- [Prompt caching](https://code.claude.com/docs/en/prompt-caching)
- [Subagents](https://code.claude.com/docs/en/sub-agents)
- [Skills](https://code.claude.com/docs/en/skills)
- [Memory](https://code.claude.com/docs/en/memory)

On that date `sonnet`, `opus` and `haiku` resolve to Sonnet 5.5, Opus 5.5 and Haiku 5.5 on the
Anthropic API, all three accept the effort levels `low`, `medium`, `high`, `xhigh` and `max`,
and all three default to `medium`. Aliases move to newer models over time, so re-check this
page when a new model ships.

## Tiers

Sonnet is the default. The tier sets the effort; the operator names the tier in each task.

| Tier | Work | Model | Effort |
| --- | --- | --- | --- |
| T0 | Docs and config | `sonnet` | `low` |
| T1 | Features and fixes | `sonnet` | `medium` |
| T2 | Trust boundaries (parsing, auth, tenancy, IAM use, model calls) | `sonnet` | `high` |

## Opus exceptions

Use `opus` with `high` effort for:

- an architecture spike;
- the threat model;
- IAM or OIDC policy design;
- a bug that Sonnet failed twice with the full context in view.

## Why `opusplan` is not the default

`opusplan` uses Opus in plan mode and Sonnet to execute. The prompt-caching page says that
"each plan-mode toggle is a model switch and starts a fresh cache", and that switching models
recomputes the whole request. Every task here starts in plan mode, so the default would pay
that cost on every task.

## Helpers

Searches and test runs go to Haiku subagents, so their output stays out of the main context:
`Explore` (read-only search) and `test-runner` (runs `make check` and returns pass or fail).
Review uses the built-in `/code-review` and `/security-review`.

## Commands

| Command | What it changes |
| --- | --- |
| `/model <alias>` | Switches the model. In the picker, `Enter` saves it as your default and `s` applies it to this session only |
| `/effort` | Sets the effort level. In the slider, `Enter` saves the level as the default for that model and `s` applies it to this session only |
| `claude --effort <level>` | Sets the effort level for one launch |
| `/clear` | Starts a clean context. Run it between tasks |

`CLAUDE_CODE_EFFORT_LEVEL` overrides every other setting. `max` applies to the current session only.

## Escalation

- **Raise effort** one step when Claude skips files, tests or checks, or gives a thin plan.
- **Switch to Opus** when Sonnet fails twice with the full context in view.
- **Fix the prompt** when the cause was missing context. A stronger model does not repair a
  prompt that left out the file or the rule.
- `max` is for one session, after `xhigh` has failed.

## Notes on the sources

- The costs page says that Claude Code "sends your full conversation with every request", and
  recommends `/clear` between unrelated tasks and Sonnet for most coding tasks.
- The `fable` alias is not used here: the model configuration page says Fable usage can bill
  to usage credits.
- Not confirmed by the pages read: the Claude Pro limit shared with Claude chat, the startup
  cost of skill and subagent descriptions, and the `autoCompactWindow` setting. The costs page
  only says that a Pro subscription includes usage. These points are the operator's working
  assumptions until a page confirms them.
