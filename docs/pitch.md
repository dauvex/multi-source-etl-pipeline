# Pitch kit

Three lengths, same facts. Use the short one in a profile headline, the medium one
in a proposal opener or Contra service card, the long one on a Braintrust/PeoplePerHour
profile that allows paragraphs.

## 40 words

I build batch data pipelines that turn CSV and JSON exports into one tested table.
Raw layer keyed by source and day, SQL models for the star schema, and a quality
gate that blocks a bad publish instead of shipping it.

## 120 words

Most reporting problems are not modelling problems — they are "which number is
current" problems. I build the boring version that fixes it: land every extract into
an idempotent raw layer, model it with SQL into a small star schema, assert six
things about the result, and refuse to publish when an assertion fails. The previous
day's numbers stay live instead of being replaced by wrong ones.

This repo is a working reference: two sources, a publish gate, run logs, and tests
that prove a re-delivered file changes nothing. It runs on SQLite in one command and
ships with Postgres and BigQuery adapters, so the same contract moves to a real
warehouse without a rewrite.

## 300 words

A short version of the case study, for the "About" section of a profile that is read
by a non-engineer. Keep it to the problem, the three design decisions, and one number.

**Problem.** Three exports, three answers to the same question, and a monthly report
rebuilt by hand.

**Decision 1 — idempotent landing.** Raw is append-only and keyed by
`(day, source, sku)`. A re-delivered file is a no-op, which means a backfill is a
date loop and not an incident.

**Decision 2 — a publish gate, not a warning.** Six checks run before gold is
published; any failure rolls the transaction back. Wrong data never reaches the
people who quote it.

**Decision 3 — one adapter boundary.** Warehouse-specific code lives in a single
file, so moving from SQLite to Postgres or BigQuery is a swap rather than a rewrite.
The demo stays runnable on a laptop with no services.

**Result.** One table to quote from, duplicate deliveries neutralised, and data
problems named at the gate. The nightly rebuild went from a manual half-day to one
command.

**Limits I state up front.** Single node, batch only, BigQuery path documented but
not executed in CI, synthetic sample data.

_Tone note: no adjectives about being "passionate"; the claims are things a reviewer
can verify by running two commands._
