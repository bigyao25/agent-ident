# Matching specification

Status: normative for ruleset format version 1 (`format_version: 1`).

This document defines how an implementation turns HTTP request headers into
**candidates**. [resolution.md](resolution.md) turns candidates into a single
result, and [output.md](output.md) defines the result shape. The key words
MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

Every implementation in `sdks/` follows this document. The shared test vectors
in `fixtures/` are the executable form of it. If the prose and a vector
disagree, open an issue: the disagreement is a bug in one of them.

## 1. Terms

| Term | Meaning |
|---|---|
| header list | The ordered sequence of `(name, value)` pairs received on one request, with duplicates preserved. Values are byte strings. |
| signal | One validated, trimmed header value from the allow-list in §2. |
| UA | The `user-agent` signal. |
| token | A maximal run of UA bytes other than space, `(` and `)` at nesting depth 0. |
| comment | The text between a balanced `(` … `)` pair at depth 0, excluding the outer parentheses. Comments may nest. |
| product token | A token containing `/` whose part before the first `/` (the *name*) and part after it (the *suffix*) are both non-empty. |
| rule | One line of `data/rules.jsonl`. |
| candidate | A rule match plus an optional raw version string, produced by §5. |

All string comparisons in this document are **byte-exact and case-sensitive**
unless they explicitly say "ASCII case-insensitive".

## 2. Signal extraction

### 2.1 Allow-list

Only these nine header names are read. Header names are compared ASCII
case-insensitively. Every other header is ignored completely.

| Header name | Signal key | Byte limit |
|---|---|---|
| `user-agent` | `user_agent` | 512 |
| `originator` | `originator` | 128 |
| `x-app` | `x_app` | 128 |
| `x-stainless-lang` | `stainless_lang` | 128 |
| `x-stainless-package-version` | `stainless_package_version` | 128 |
| `x-stainless-os` | `stainless_os` | 128 |
| `x-stainless-arch` | `stainless_arch` | 128 |
| `x-stainless-runtime` | `stainless_runtime` | 128 |
| `x-stainless-runtime-version` | `stainless_runtime_version` | 128 |

The order of this table is the canonical signal order used by any API that
iterates over signals.

### 2.2 Validation

For each allow-listed name, apply these steps in order. A header that fails a
step is **absent**; this never affects any other header and is never reported
as a conflict.

1. **Single occurrence.** Count every pair in the header list whose name
   matches (ASCII case-insensitive). If the count is not exactly 1, the
   header is absent. Two pairs with identical values still count as 2.
   A value is never split on commas: `a, b` is one value.
2. **Length.** If the raw value is longer than the byte limit in §2.1, the
   header is absent. A value of exactly the limit is accepted. The length is
   measured before trimming. Values are never truncated.
3. **Bytes.** If any byte is outside `0x20`–`0x7E` (that is, any control byte
   including HTAB, DEL, or any byte `>= 0x80`), the header is absent.
4. **Trim.** Remove leading and trailing spaces (`0x20`). If the result is
   empty, the header is absent.

The trimmed value is the signal. Implementations MUST validate bytes, not a
decoded string: a library that has already rejected or replaced a byte cannot
reproduce step 3 and MUST NOT be used as the source of values.

Note: frameworks that merge repeated headers into one value before the
application sees them make step 1 impossible to reproduce. That is a
limitation of the caller and is out of scope.

## 3. User-Agent grammar

### 3.1 Tokenising

Scan the UA from left to right with a nesting depth counter starting at 0.

* At depth 0, a space separates tokens.
* At depth 0, `(` starts a comment and increments depth. Inside a comment,
  `(` increments and `)` decrements depth; the comment ends when depth
  returns to 0. The comment text is everything between the outer pair.
* At depth 0, a `)` that does not close a comment makes the whole UA
  **unparsable**.
* If the UA ends while depth > 0, the whole UA is **unparsable**.
* Empty tokens (from consecutive spaces) are skipped.

An unparsable UA produces no tokens, no comments and no `ua_lead` match. It
is treated exactly as if the `user-agent` header were absent. Other signals
are still used.

### 3.2 Attaching comments

A comment belongs to the **token immediately before it** in the token
sequence, with only spaces in between. If a comment has no preceding token,
or the preceding position is another comment, it belongs to nothing.
A token has at most one comment; when several comments follow one token, only
the first is attached.

Text inside comments is never tokenised: a `curl/8.7.1` written inside
parentheses is not a product token.

### 3.3 Product tokens

A token is a product token if it contains `/` and both the text before the
first `/` (*name*) and after it (*suffix*) are non-empty. The suffix may
itself contain `/`.

### 3.4 Next token

For a product token *P*, the *next token* is the token that immediately
follows *P* in the depth-0 token sequence, if that token contains no `/`.
Comments are skipped when looking for it: in `A/B (c) 1.2` the next token of
`A/B` is `1.2`. If the following token contains `/`, *P* has no next token.

## 4. Rule format

See `schema/rules.schema.json` for the exact schema. A rule has a `target`, a
non-empty `match` array whose elements are ANDed together, an optional
`version` extractor and a `confidence`.

### 4.1 Operators

Each element of `match` is an object with an `op` field.

#### `ua_product`

Parameters: `names` (non-empty array of strings), optional `suffix_eq`
(string), optional `suffix_segments` (integer, 1 ≤ `suffix_segments` ≤ 16). `suffix_eq` and
`suffix_segments` MUST NOT both be present.

A product token *binds* to the rule when all of these hold:

* its name equals one of `names`;
* if `suffix_eq` is present, the suffix equals `suffix_eq`;
* if `suffix_segments` is present, splitting the suffix on `/` yields exactly
  that many parts and every part is non-empty.

#### `comment_eq` / `comment_ne`

Parameter: `value` (non-empty string). Requires `ua_product` in the same rule.

Let *c* be the comment attached to the bound token, trimmed of leading and
trailing spaces. `comment_eq` holds when a comment exists and *c* equals
`value`. `comment_ne` holds when no comment exists, or *c* differs from
`value`.

#### `comment_fields`

Parameter: `prefix` (non-empty array of non-empty strings). Requires
`ua_product`.

Split the attached comment on `,` and trim spaces from each field. The
operator holds when there are at least `len(prefix)` fields and field *i*
equals `prefix[i]` for every *i*. No comment means the operator fails.

#### `comment_item`

Parameters: `name` (non-empty string), `from` (integer, 1 ≤ `from` ≤ 64). Requires
`ua_product`.

Split the attached comment into trimmed fields as for `comment_fields`. Every
field at 1-based position ≥ `from` that starts with `name` + `/` and has at
least one more byte after the `/` is an *item*. The operator holds if there
is at least one item. Each item produces its own candidate (§5).

#### `ua_lead`

Parameter: `phrase` (string of `0x21`–`0x7E` bytes and spaces, not starting
or ending with a space, at least one byte).

Let *u* be the UA signal (already trimmed). The operator holds when the UA is
parsable (§3.1), *u* starts with `phrase`, and the byte right after the phrase
is either end of string, a space, `(` or `/`.

`ua_lead` is evaluated once per request, independent of tokens.

#### `header_eq`

Parameters: `header` (one of `originator`, `x-app`), `values` (non-empty
array of strings). Holds when that signal is present and equals one of
`values`.

### 4.2 Structural constraints

A valid rule satisfies all of these. A loader MUST reject the whole ruleset
if any rule violates them.

1. `match` contains at least one of `ua_product`, `ua_lead`, `header_eq`.
2. `ua_product` and `ua_lead` each appear at most once, and not together.
3. `comment_eq`, `comment_ne`, `comment_fields` and `comment_item` appear only
   with `ua_product`. `comment_item` appears at most once.
4. A rule whose anchors are only `header_eq` operators (a *header-only rule*)
   may target `surface` freely. It may target `app` only if every one of its
   `header_eq` (header, value) pairs is listed in `vocab.json`
   `header_app_allowlist`. It MUST NOT target `sdk` or `http`.
5. The `version.from` value is compatible with the operators (§4.3).
6. `names` MUST NOT contain any string listed in `vocab.json`
   `generic_names`.
7. A rule targeting `surface` MUST NOT carry a `version` extractor. A loader
   MUST reject the whole ruleset if a surface rule sets `version`.
8. Within each `vocab.json` `environment` category (`os`, `arch`,
   `runtime`), aliases MUST be unique under ASCII case-insensitive comparison
   across all entries of that category. A loader MUST reject the ruleset if
   two aliases in the same category compare equal after ASCII lowercasing.
9. `comment_item.from` is at most 64. (A UA comment of at most 512 bytes
   cannot hold more fields than that in any useful rule; the bound keeps
   generated tables small.)

There is no regular-expression, prefix, substring or case-insensitive
operator. Unknown operators, unknown fields and a higher `format_version` than
the implementation supports MUST cause the loader to reject the ruleset; an
implementation MUST NOT skip a condition it does not understand.

### 4.3 Version extractors

| `version.from` | Requires | Raw version |
|---|---|---|
| `suffix` | `ua_product` without `suffix_eq` | the bound token's whole suffix |
| `suffix_segment` (with 1 ≤ `index` ≤ 16) | `ua_product` with `suffix_segments` ≥ `index` | part `index` (1-based) of the suffix split on `/` |
| `next_token` | `ua_product` with `suffix_eq` | the bound token's next token (§3.4), if any |
| `comment_item` | `comment_item` | the bytes after `name/` in the item |
| `lead_suffix` | `ua_lead` | if the byte after the phrase is `/`: the bytes after it up to (not including) the next space, `(` or end of string; otherwise none |

A rule without `version` never produces a version. The raw version is then
normalised by §6.

## 5. Candidate generation

For each rule, independently of rule order:

* **Rule with `ua_product`.** For every product token in the UA (in order of
  appearance, including repeats) that binds, check every other operator
  against that token and the request signals. If all hold, emit candidates:
  one per item when the rule has `comment_item`, otherwise exactly one.
* **Rule with `ua_lead`.** If every operator holds, emit one candidate.
* **Header-only rule.** If every operator holds, emit one candidate.

Each candidate carries the rule and the raw version from the rule's
extractor, normalised by §6 (possibly none).

Evidence is never combined across tokens: `comment_*` operators only look at
the comment attached to the token that bound `ua_product`.

The candidate list is a **multiset**. Implementations that expose candidates
MUST present them sorted by `(rule_id, version)` with "no version" sorting
before any version, so that the output does not depend on rule or token
order. Duplicates are kept in the list; [resolution.md](resolution.md) merges
them.

## 6. Version normalisation

A raw version is accepted when it matches this grammar in full (ASCII only):

```text
version    = core [ "-" pre ] [ "+" build ]
core       = num *3( "." num )          ; 1 to 4 numeric parts
num        = 1*9DIGIT                   ; leading zeros allowed
pre        = ident *( "." ident )
build      = ident *( "." ident )
ident      = 1*( ALPHA / DIGIT / "-" )
```

If it matches, the normalised version is the raw version with the `+build`
part removed. If the normalised version is longer than 32 bytes, or the raw
version does not match, the candidate has **no version**. A version problem
never removes the candidate itself.

Examples: `8.7.1+build.5` → `8.7.1`; `0.178.0-alpha.5` → `0.178.0-alpha.5`;
`v0.98.2` → none; `IDE` → none; `1.2.3-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`
(36 bytes) → none.

## 7. Environment

Environment values come only from the four `stainless_*` platform signals.
They never come from the UA.

| Output key | Signal | Mapping |
|---|---|---|
| `os` | `stainless_os` | `vocab.json` `environment.os` |
| `arch` | `stainless_arch` | `vocab.json` `environment.arch` |
| `runtime` | `stainless_runtime` | `vocab.json` `environment.runtime` |
| `runtime_version` | `stainless_runtime_version` | see below |

For `os`, `arch` and `runtime`: find the vocabulary entry whose alias list
contains a string equal to the signal under ASCII case-insensitive
comparison; output that entry's id. If none matches, omit the key.

`runtime_version` is output only when `runtime` was output. Remove one
leading `v` if present, then apply §6; if that yields no version, omit it.

Validated vocabularies have unique case-insensitive aliases per category
(§4.2 rule 8), so the lookup does not depend on entry order.

Environment never affects `status` and never produces a conflict.

## 8. Bounds

These bounds hold for any input and are tested:

* Signals are at most 512 bytes (UA) or 128 bytes (others).
* Every id and rule id is at most 64 bytes.
* Every version is at most 32 bytes.
* Matching never fails or panics. The worst outcome is a result with
  `status: "unknown"`.
