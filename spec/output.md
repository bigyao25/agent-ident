# Output specification

Status: normative for ruleset format version 1.

## 1. Result object

Every implementation exposes the result as a plain data structure that
serialises to the JSON object below. Field names and nesting are part of the
public contract.

```json
{
  "status": "matched",
  "app": {"brand": "codex", "product": "codex", "category": "coding_agent",
          "version": "0.179.0", "confidence": "medium", "rule": "codex.codex.desktop_ua"},
  "surface": {"id": "desktop", "confidence": "medium", "rule": "codex.codex.desktop"},
  "sdk": {"id": "openai_python", "language": "python", "version": "3.72.0",
          "confidence": "high", "rule": "openai.python.ua"},
  "http": {"id": "reqwest", "version": "0.12.0", "confidence": "medium", "rule": "http.reqwest.ua"},
  "environment": {"os": "macos", "arch": "arm64", "runtime": "cpython", "runtime_version": "3.15.3"},
  "conflicts": ["surface"]
}
```

| Key | Type | Presence |
|---|---|---|
| `status` | `"matched"` \| `"unknown"` | always |
| `app` | object | when resolved |
| `app.brand` | id | always in `app` |
| `app.product`, `app.category` | id | only when the app is product-level (not brand-level) |
| `app.version` | string | only with `app.product` and a version |
| `surface` | object `{id, confidence, rule}` | only with a product-level `app` |
| `sdk` | object `{id, language?, version?, confidence, rule}` | when resolved |
| `http` | object `{id, version?, confidence, rule}` | when resolved |
| `environment` | object `{os?, arch?, runtime?, runtime_version?}` | when at least one key is present |
| `conflicts` | array of dimension names | when non-empty |

## 2. Omission rules

* A key without a value is **omitted**. The output never contains JSON
  `null`, an empty string, an empty object or an empty array.
* `runtime_version` appears only together with `runtime`.
* Key order is not part of the contract. Compare results as JSON values.
* Unknown header values are never copied into the output. Every string in a
  result is either an id from the ruleset, a rule id, a fixed enum value, or a
  normalised version.

## 3. Identifier rules

* ids (brand, product, category, surface, sdk, http, language, environment
  values): `^[a-z][a-z0-9_]{0,63}$`.
* Rule ids: three dot-separated segments `<vendor>.<family>.<signal>`, each
  `^[a-z][a-z0-9_]*$`, total length ≤ 64. The id
  `resolve.app.common_brand` is reserved for resolution (§4 of
  resolution.md).
* Ids are never reused for a different meaning. Changing a display name never
  changes an id.

## 4. Size bounds

Consumers that store results can rely on these upper bounds:

| Item | Bound |
|---|---|
| id / rule id | 64 bytes |
| version | 32 bytes |
| `conflicts` | 4 entries |
| whole result serialised as compact JSON (no whitespace) | 1536 bytes |

The last bound follows from the others and the fixed key set (the largest
possible result with every id at 64 bytes and every version at 32 bytes is
1435 bytes). The test suite asserts it over the fixtures and the
differential corpus.

## 5. Candidates

Implementations also expose the candidate list (matching.md §5) so that
consumers can apply their own resolution policy. Each candidate serialises to
`{"rule": "<rule_id>", "version": "<v>"}` with `version` omitted when absent.

## 6. Confidence

| Value | Meaning |
|---|---|
| `high` | Within the verified versions, this evidence maps to exactly this value, and the fixtures include near-miss negatives from the same family showing it does not over-match. |
| `medium` | Identifiable, but the evidence may be shared by several entry points, reused by related tools, or lacks a same-family control. |

Every built-in rule, whatever its confidence, also needs a synthetic
near-miss negative as defined in versioning.md §1.7. For `high` rules a
reviewer additionally confirms that at least one such negative comes from the
same product family; that judgement is not automated.

There is no `low`. Weak hints are not published as rules. Confidence describes
only the evidence for that dimension and is not inherited from `app`.

## 7. Intended use

Headers are supplied by the client and can be forged or rewritten by proxies.
Results are for **observability and statistics only**. They MUST NOT be used
for authentication, authorization, billing, rate limiting or any security
decision.
