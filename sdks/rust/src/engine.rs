use crate::{
    Candidate, Confidence, Dimension, Header, Identification, Signals, generated, ua, version,
};
use std::borrow::Cow;

type Text = &'static str;
/// Static metadata for a rule target.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Product {
    /// Qualified product identifier.
    pub id: Text,
    /// App category.
    pub category: Option<Text>,
    /// SDK language.
    pub language: Option<Text>,
    /// Expected Stainless language.
    pub stainless_lang: Option<Text>,
}
/// One conjunctive predicate. Positions are one-based.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Condition {
    /// Names, optional exact suffix and optional segment count.
    Product(&'static [Text], Option<Text>, Option<usize>),
    /// Attached comment equals the specified text.
    Equal(Text),
    /// Comment is absent or different.
    Different(Text),
    /// Initial comma-separated fields.
    Fields(&'static [Text]),
    /// Item name and first eligible field.
    Item(Text, usize),
    /// User-Agent lead phrase.
    Lead(Text),
    /// Accepted signal values.
    Header(Header, &'static [Text]),
}
/// Version source.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Extractor {
    /// Entire product suffix.
    Suffix,
    /// One-based suffix segment.
    Segment(usize),
    /// Following bare token.
    Next,
    /// Matched comment item.
    Item,
    /// Suffix of a lead phrase.
    Lead,
}
/// Trusted static rule conforming to matching format 1.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Rule {
    /// Unique evidence identifier.
    pub id: Text,
    /// Target dimension.
    pub dimension: Dimension,
    /// Bound product.
    pub product: Product,
    /// Surface identifier for surface rules.
    pub surface: Option<Text>,
    /// Evidence quality.
    pub confidence: Confidence,
    /// Conjunctive predicates.
    pub conditions: &'static [Condition],
    /// Optional version source.
    pub extractor: Option<Extractor>,
}
/// Immutable matching and resolution engine.
pub struct Engine {
    pub(crate) rules: Cow<'static, [Rule]>,
}
impl std::fmt::Debug for Engine {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Engine")
            .field("rule_count", &self.rules.len())
            .finish()
    }
}
impl Engine {
    /// Inspect the static rules for custom resolution or reordering.
    #[cfg(feature = "custom-rules")]
    pub fn rules(&self) -> &[Rule] {
        &self.rules
    }
    /// Validate a complete rule table and report the first invalid rule.
    #[cfg(feature = "custom-rules")]
    pub fn from_rules(rules: Vec<Rule>) -> Result<Self, crate::RuleError> {
        crate::custom::validate(&rules)?;
        Ok(Self {
            rules: Cow::Owned(rules),
        })
    }
    /// Shared built-in engine.
    pub fn builtin() -> &'static Self {
        static ENGINE: Engine = Engine {
            rules: Cow::Borrowed(generated::rules::RULES),
        };
        &ENGINE
    }
    /// Extend this engine, rejecting duplicate IDs and invalid rules.
    #[cfg(feature = "custom-rules")]
    pub fn with_rules(&self, extra: &[Rule]) -> Result<Self, crate::RuleError> {
        let mut rules = self.rules.to_vec();
        rules.extend_from_slice(extra);
        Self::from_rules(rules)
    }
    /// Evaluate all rules, retaining duplicate evidence.
    pub fn candidates(&self, s: &Signals) -> Vec<Candidate> {
        let raw = s.get(Header::UserAgent).unwrap_or_default();
        let parsed = ua::parse(raw);
        let tokens = parsed.as_deref().unwrap_or_default();
        let mut out = Vec::new();
        for rule in self.rules.iter() {
            if rule
                .conditions
                .iter()
                .any(|c| matches!(c, Condition::Product(..)))
            {
                for (i, t) in tokens.iter().enumerate() {
                    let Some((name, suffix)) = t.text.split_once('/') else {
                        continue;
                    };
                    if name.is_empty() || suffix.is_empty() {
                        continue;
                    }
                    let next = tokens
                        .get(i + 1)
                        .map(|v| v.text)
                        .filter(|v| !v.contains('/'));
                    rule.evaluate(
                        s,
                        Binding {
                            name,
                            suffix,
                            comment: t.comment,
                            next,
                            ..Default::default()
                        },
                        &mut out,
                    );
                }
            } else {
                rule.evaluate(
                    s,
                    Binding {
                        lead: parsed.as_ref().map(|_| raw),
                        ..Default::default()
                    },
                    &mut out,
                );
            }
        }
        out.sort_unstable();
        out
    }
    /// Match and resolve a set of validated signals.
    pub fn identify(&self, s: &Signals) -> Identification {
        self.resolve(s, &self.candidates(s))
    }
}
#[derive(Default)]
struct Binding<'a> {
    name: &'a str,
    suffix: &'a str,
    comment: Option<&'a str>,
    next: Option<&'a str>,
    lead: Option<&'a str>,
}
impl Rule {
    fn evaluate(&self, s: &Signals, b: Binding<'_>, out: &mut Vec<Candidate>) {
        use Condition::*;
        let mut lead = None;
        let mut items = Vec::new();
        for c in self.conditions {
            let ok = match *c {
                Product(names, eq, count) => {
                    names.contains(&b.name)
                        && eq.is_none_or(|e| e == b.suffix)
                        && count.is_none_or(|n| {
                            b.suffix.split('/').count() == n
                                && b.suffix.split('/').all(|p| !p.is_empty())
                        })
                }
                Equal(v) => b.comment == Some(v),
                Different(v) => b.comment != Some(v),
                Fields(prefix) => b.comment.is_some_and(|v| {
                    v.split(',')
                        .map(str::trim)
                        .take(prefix.len())
                        .eq(prefix.iter().copied())
                }),
                Item(name, from) => {
                    items.extend(
                        b.comment
                            .into_iter()
                            .flat_map(|v| v.split(','))
                            .skip(from.saturating_sub(1))
                            .filter_map(|v| v.trim().strip_prefix(name)?.strip_prefix('/'))
                            .filter(|v| !v.is_empty()),
                    );
                    !items.is_empty()
                }
                Header(h, values) => s.get(h).is_some_and(|v| values.contains(&v)),
                Lead(phrase) => {
                    let Some(rest) = b.lead.and_then(|v| v.strip_prefix(phrase)) else {
                        return;
                    };
                    lead = rest
                        .strip_prefix('/')
                        .and_then(|v| v.split([' ', '(']).next());
                    rest.is_empty() || rest.starts_with([' ', '(', '/'])
                }
            };
            if !ok {
                return;
            }
        }
        let emit = |item| {
            let raw = match self.extractor? {
                Extractor::Suffix => Some(b.suffix),
                Extractor::Segment(i) => b.suffix.split('/').nth(i.checked_sub(1)?),
                Extractor::Next => b.next,
                Extractor::Item => item,
                Extractor::Lead => lead,
            };
            raw.and_then(version::normalize).map(str::to_owned)
        };
        for i in 0..items.len().max(1) {
            out.push(Candidate {
                rule: self.id,
                version: emit(items.get(i).copied()),
            })
        }
    }
}
