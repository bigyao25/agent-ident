# Test vectors

These files are the executable form of the specification in `../spec/`. Every
SDK in `../sdks/` runs all of them, and they are released under CC0-1.0.

## Files

| File | Content |
|---|---|
| `cases.jsonl` | One identification test vector per line (`../schema/cases.schema.json`). |
| `test_rules.jsonl` | Rules injected only by tests, to reach resolution paths no published rule reaches. |
| `test_products.jsonl` | Products referenced only by `test_rules.jsonl`. |

## Case fields

| Field | Meaning |
|---|---|
| `id` | Stable and unique. The file is grouped by topic, not sorted. |
| `headers` | Ordered `[name, value]` pairs with duplicates and name case preserved. A string value means its UTF-8 bytes. `{"hex": "…"}` gives raw bytes for values HTTP libraries refuse (control bytes, HTAB, non-ASCII); SDK tests must feed those through the raw-bytes entry point. |
| `expected` | The full resolved result (`../spec/output.md`). Compare as JSON values. |
| `candidates` | The candidate list, sorted by `(rule, version)` with "no version" first. Compare as lists. |
| `signals` | Present on extraction cases: the validated signals keyed by signal name (`../spec/matching.md` §2.1). |
| `synthetic` | `true` for constructed inputs: boundaries, conflicts, near misses, and placeholders in a documented format whose concrete values are illustrative. Synthetic cases test behaviour; they are never evidence that a client sends a value, and they have no `source`. |
| `source` | Required for non-synthetic cases: the `source_id` in `../data/sources.jsonl` (not a `lead`) that documents these exact header values. A non-synthetic case counts as evidence only once its source is `verified`. |
| `test_rules` | Rule ids from `test_rules.jsonl` to load on top of the built-in rules for this case only. |
| `tags`, `note` | Informational. |

## Required checks for every SDK

1. For every case: `identify(headers)` equals `expected`; the candidate list
   equals `candidates`; when present, the extracted signals equal `signals`.
2. Rule order independence: repeat check 1 with the rule table shuffled at
   least 30 times using a fixed seed.
3. The compact JSON serialisation of every result is at most 1536 bytes.

## Evidence and near-miss requirements

The requirements are in `../spec/versioning.md` §1.7. In short:

* **Positive example.** Every built-in rule lists in `example_ids` at least
  one case that produces it as a candidate. A release additionally requires
  at least one of them to be non-synthetic with a `verified` source. While a
  rule's only evidence is a `pending` capture, its examples may be synthetic
  placeholders; they are replaced by the captured values (and lose
  `synthetic`) when the capture is recorded.
* **Near-miss negative.** Every built-in rule needs at least one synthetic
  case that does not produce the rule as a candidate but whose relevant
  header contains one of the rule's anchor literals, case-sensitively: a
  `ua_product` name or the `ua_lead` phrase in `user-agent`, or a `header_eq`
  value in that header (`{"hex": …}` values are compared on their bytes). A
  shared comment field such as `cli`, or a literal in an unrelated header,
  does not count. For `high` rules a reviewer also checks that a negative
  comes from the same product family.
* **Test-only rules** in `test_rules.jsonl` cite the reserved source
  `test-only-fixture`, have no `verified_at`, may use synthetic examples, and
  are exempt from both requirements.

## Adding a case

* Use a descriptive id (`<client>-<situation>`, or `near-<client>-<situation>`
  for near-miss negatives).
* Real header strings need a `source` with a pinned revision. Never paste
  values from production traffic, logs or private systems.
