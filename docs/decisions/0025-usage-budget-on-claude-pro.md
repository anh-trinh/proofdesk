---
status: proposed
date: 2026-11-29
decision-makers: Anh Trinh
---

# Spend the Claude Pro usage budget with Sonnet-first tiers

## Context and Problem Statement

On Claude Pro, Claude chat and Claude Code share one five-hour limit and one weekly limit.
Usage was high because Opus was the default model, long sessions re-sent their history,
switching plan mode under `opusplan` rebuilt the prompt cache, tool output was verbose and
the startup context was large (`CLAUDE.md`, rules, skill and subagent descriptions). Which
model and effort should each kind of task use so the weekly limit lasts for the whole build?

## Decision Drivers

* The weekly limit must last across a build of about 130 operator hours
* Work that crosses a trust boundary must keep a deeper review
* The choice must be written down so a reviewer sees it was deliberate
* Context that loads in every session must stay small

## Considered Options

* Keep the current routing (Opus for security, infrastructure and bugs)
* Use `opusplan` everywhere
* Tiered, Sonnet first: Sonnet at three effort levels, Opus only for named exceptions

## Decision Outcome

Chosen option: "Tiered, Sonnet first", because it cuts the dominant cost (Opus as default and
cache rebuilds) while keeping a stronger review where a mistake is hard to undo.

| Tier | Work | Model | Effort |
| --- | --- | --- | --- |
| T0 | Docs and config | `sonnet` | `low` |
| T1 | Features and fixes | `sonnet` | `medium` |
| T2 | Trust boundaries | `sonnet` | `high` |

Opus is used for an architecture spike, the threat model, IAM or OIDC policy design, and a
bug that Sonnet failed twice. Details are in [model-routing.md](../model-routing.md).

### Consequences

* Good, because most work runs on the cheaper model and the always-loaded context is smaller
* Good, because Haiku subagents run searches and test runs without filling the main context
* Bad, because Sonnet may need a second attempt on hard problems, which is then escalated to Opus
* Bad, because the custom reviewer subagents are removed, so review relies on `/code-review`
  and `/security-review`

### Confirmation

`docs/model-routing.md` holds the tier table. `CLAUDE.md` stays at 100 lines or fewer, and each
`SKILL.md` stays at 150 lines or fewer. The first `/context all` reading before and after is
recorded in the pull request; it was not measured before this change (Not verified).

## Pros and Cons of the Options

### Keep the current routing

* Good, because it needs no change
* Bad, because Opus as the default drains the weekly limit fastest

### Use `opusplan` everywhere

* Good, because Opus plans and Sonnet executes
* Bad, because each plan-mode toggle is a model switch that rebuilds the prompt cache

### Tiered, Sonnet first

* Good, because the cost follows the risk of the task
* Bad, because the operator must name the tier in each plan

## More Information

* Issue #72
* [model-routing.md](../model-routing.md)
* Claude Code documentation on costs and model configuration, read on 29 November 2026
