# Resolution specification

Status: normative for ruleset format version 1.

Matching ([matching.md](matching.md)) yields an unordered multiset of
candidates. Resolution reduces it to at most one value per **dimension** and
records which dimensions were contradictory. This is the *reference
resolution policy*. It is versioned with the ruleset: any change to it is a
behaviour change (see [versioning.md](versioning.md)).

Resolution MUST NOT depend on the order of rules in `rules.jsonl`, the order
of candidates, or anything other than the candidate multiset and the signals.

## 1. Dimensions

| Dimension | Candidates from rules with `target.dimension` | Value identity |
|---|---|---|
| `app` | `app` | product id (`<brand>.<product>`) |
| `surface` | `surface` | surface id **and** the bound app product id |
| `sdk` | `sdk` | sdk id |
| `http` | `http` | http id |

Dimensions are resolved in the fixed order `app`, `surface`, `sdk`, `http`,
because `surface` depends on the `app` result.

## 2. Ordering helpers

* Confidence order: `high` > `medium`.
* The **best** candidate of a set is the one with the highest confidence;
  ties are broken by the byte-wise smallest `rule_id`.
* The **lowest** confidence of a set is the minimum over its candidates.

## 3. Same-value merge

Given a non-empty set *S* of candidates that all target the same value:

1. The output takes `confidence` and `rule` from the best candidate of *S*.
2. Normalise each carried version per matching.md §6, treating a version
   that fails normalisation as absent (the candidate itself is kept). Collect
   the distinct normalised versions (candidates without a version are
   ignored here). Versions that normalise to the same string, for example
   `1.2.3+a` and `1.2.3+b`, are equal and do not conflict. This applies to
   candidates produced by matching and to candidates a caller constructs and
   passes to `resolve`.
   * zero distinct versions: no version;
   * exactly one: that version;
   * two or more: no version, and the dimension is marked **conflicted**.

## 4. `app`

Let *A* be all `app` candidates.

* *A* empty: no `app`.
* All candidates in *A* target the same product: apply §3. The output is the
  product's `brand`, `product`, `category` (from `products.jsonl`), plus
  `version`, `confidence`, `rule`.
* Candidates target different products **of the same brand**: output a
  *brand-level* app `{brand, confidence, rule}` where `confidence` is the
  lowest confidence in *A* and `rule` is the fixed id
  `resolve.app.common_brand`. No `product`, `category` or `version`. Mark
  `app` conflicted.
* Candidates target **different brands**: no `app`. Mark `app` conflicted.

## 5. `surface`

* If the resolved `app` is absent or brand-level, discard every surface
  candidate. This is a **passive clear**: `surface` is not marked conflicted.
* Otherwise keep only the surface candidates whose target app product equals
  the resolved app product. Candidates bound to other products are discarded
  silently.
* Kept set empty: no `surface`.
* All kept candidates have the same surface id: apply §3 (surface rules never
  carry versions (matching.md §4.2 rule 7), so step 2 is a no-op). Output `{id, confidence, rule}`.
* Two or more distinct surface ids: no `surface`. Mark `surface` conflicted.

## 6. `sdk` and `http`

Each is resolved independently of `app` and of each other.

* No candidates: absent.
* All candidates have the same id: apply §3. Output `{id, version?,
  confidence, rule}`; `sdk` additionally carries `language` when the product
  defines one.
* Distinct ids: absent. Mark the dimension conflicted.

### 6.1 Stainless cross-check (sdk only)

Applied after §6 when the resolved sdk's product in `products.jsonl` has a
`stainless_lang` field. SDKs without it are never cross-checked.

1. If the `stainless_package_version` signal normalises to a version (matching
   §6) **and** the sdk has a version **and** the two differ: remove the sdk
   version and mark `sdk` conflicted. Confidence is unchanged.
2. If the `stainless_lang` signal is present and differs from the product's
   `stainless_lang`: set the sdk confidence to `medium` and mark `sdk`
   conflicted.

Stainless signals on their own never create an sdk and never identify a
vendor.

## 7. Status and conflicts

* `status` is `matched` when at least one of `app`, `sdk`, `http` is present
  (a brand-level app counts). Otherwise `unknown`. `surface` and
  `environment` alone never make a result `matched`.
* `conflicts` lists the conflicted dimension names in the fixed order `app`,
  `surface`, `sdk`, `http`, without duplicates. It never contains paths such
  as `app.version`, and never records the contradictory values.

## 8. Worked examples

| Candidates | Result |
|---|---|
| `codex.codex.ua` v0.179.0, `codex.codex.codex_tui` | app codex/codex 0.179.0, surface `cli` |
| `codex.codex.ua` v0.178.0 and v0.179.0, `codex.codex.codex_tui` | app codex/codex without version, surface `cli`; conflicts `[app]` |
| `roo.roo_code.ua`, `cline.cline.ua` | no app; status `unknown`; conflicts `[app]` |
| `codex.codex.ua`, `codex.codex.codex_tui` (`cli`), a `desktop` surface candidate for codex/codex | app codex/codex; no surface; conflicts `[surface]` |
| `codex.codex.desktop` (medium) and another `desktop` candidate for codex/codex with `high` confidence | surface `desktop`, high, rule of the high candidate |
| `qwen.qwen_code.ua`, `codex.codex.ua`, `codex.codex.codex_exec`, `openai.js.ua` | no app, no surface (passive), sdk `openai_js`; conflicts `[app]` |

Rows that need a second `desktop` rule for the same app use the test-only
rules in `fixtures/test_rules.jsonl`; see the vectors
`codex-surface-conflict` and `codex-surface-same-value-merge`.
