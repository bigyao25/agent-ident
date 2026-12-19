//! Validation at the unstable static rule-table boundary.
use crate::{Condition, Dimension, Extractor, Header, Rule, generated::vocab};
use std::collections::{HashMap, HashSet};

/// Invalid rule in a custom table.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RuleError {
    /// ID of the first rule that failed validation.
    pub rule: &'static str,
    /// Reason the rule was rejected.
    pub reason: &'static str,
}
impl std::fmt::Display for RuleError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}: {}", self.rule, self.reason)
    }
}
impl std::error::Error for RuleError {}

fn id(s: &str) -> bool {
    s.len() <= 64
        && s.as_bytes().first().is_some_and(u8::is_ascii_lowercase)
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
}
fn printable(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| (32..=126).contains(&b))
}
fn strings(values: &[&str]) -> bool {
    !values.is_empty()
        && values
            .iter()
            .enumerate()
            .all(|(i, v)| printable(v) && !values[..i].contains(v))
}

pub(crate) fn validate(rules: &[Rule]) -> Result<(), RuleError> {
    let mut seen = HashSet::new();
    let mut products = HashMap::new();
    for r in rules {
        let error = |reason| RuleError { rule: r.id, reason };
        if !seen.insert(r.id) {
            return Err(error("duplicate rule ID"));
        }
        validate_rule(r).map_err(error)?;
        if crate::Engine::builtin()
            .rules()
            .iter()
            .any(|builtin| builtin.id == r.id && builtin != r)
        {
            return Err(error("cannot replace a built-in rule"));
        }
        let kind = if r.dimension == Dimension::Surface {
            Dimension::App
        } else {
            r.dimension
        };
        let value = (kind, r.product);
        if products
            .insert(r.product.id, value)
            .is_some_and(|old| old != value)
        {
            return Err(error("inconsistent product metadata"));
        }
    }
    Ok(())
}

fn validate_rule(r: &Rule) -> Result<(), &'static str> {
    use Dimension::*;
    if r.id.len() > 64
        || r.id.split('.').count() != 3
        || !r.id.split('.').all(id)
        || r.id == "resolve.app.common_brand"
    {
        return Err("invalid or reserved rule ID");
    }
    let p = r.product;
    let app = matches!(r.dimension, App | Surface);
    if app {
        if !p.id.split_once('.').is_some_and(|(a, b)| id(a) && id(b))
            || !p.category.is_some_and(|c| vocab::CATEGORIES.contains(&c))
        {
            return Err("app requires brand.product and a known category");
        }
    } else if !id(p.id) || p.category.is_some() {
        return Err("invalid SDK or HTTP product");
    }
    if r.dimension != Sdk && (p.language.is_some() || p.stainless_lang.is_some())
        || p.language.is_some_and(|l| !vocab::LANGUAGES.contains(&l))
        || p.stainless_lang.is_some_and(|v| !printable(v))
    {
        return Err("invalid SDK metadata");
    }
    if r.dimension == Surface {
        if !r.surface.is_some_and(|s| vocab::SURFACES.contains(&s)) || r.extractor.is_some() {
            return Err("surface requires a known ID and no extractor");
        }
    } else if r.surface.is_some() {
        return Err("unexpected surface ID");
    }

    let mut product = None;
    let mut lead = false;
    let mut comment = false;
    let mut item = false;
    let mut header = false;
    let mut allowed = true;
    for c in r.conditions {
        match *c {
            Condition::Product(names, eq, count) => {
                if product.is_some() || lead {
                    return Err("multiple UA anchors");
                }
                if !strings(names) || names.iter().any(|v| vocab::GENERIC_NAMES.contains(v)) {
                    return Err("invalid or generic product name");
                }
                if eq.is_some() && count.is_some()
                    || eq.is_some_and(|s| !printable(s))
                    || count.is_some_and(|n| !(1..=16).contains(&n))
                {
                    return Err("invalid suffix constraint");
                }
                product = Some((eq, count));
            }
            Condition::Lead(v) => {
                if product.is_some() || lead {
                    return Err("multiple UA anchors");
                }
                if !printable(v) || v.trim() != v {
                    return Err("invalid lead phrase");
                }
                lead = true;
            }
            Condition::Header(h, values) => {
                let name = match h {
                    Header::Originator => "originator",
                    Header::XApp => "x-app",
                    _ => return Err("unsupported rule header"),
                };
                if !strings(values) {
                    return Err("invalid header values");
                }
                header = true;
                allowed &= values
                    .iter()
                    .all(|v| vocab::HEADER_APPS.contains(&(name, *v)));
            }
            Condition::Equal(v) | Condition::Different(v) => {
                if !printable(v) {
                    return Err("invalid comment");
                }
                comment = true;
            }
            Condition::Fields(fields) => {
                if fields.is_empty() || !fields.iter().all(|s| printable(s)) {
                    return Err("invalid comment fields");
                }
                comment = true;
            }
            Condition::Item(name, from) => {
                if item || !printable(name) || !(1..=64).contains(&from) {
                    return Err("invalid or repeated comment item");
                }
                item = true;
                comment = true;
            }
        }
    }
    if comment && product.is_none() {
        return Err("comments require a product anchor");
    }
    if product.is_none()
        && !lead
        && (!header || !(r.dimension == Surface || r.dimension == App && allowed))
    {
        return Err("missing anchor or forbidden header-only target");
    }
    match r.extractor {
        None => Ok(()),
        Some(Extractor::Suffix) if matches!(product, Some((None, _))) => Ok(()),
        Some(Extractor::Next) if matches!(product, Some((Some(_), _))) => Ok(()),
        Some(Extractor::Segment(i)) if matches!(product,Some((_,Some(n))) if (1..=n).contains(&i)) => {
            Ok(())
        }
        Some(Extractor::Item) if item => Ok(()),
        Some(Extractor::Lead) if lead => Ok(()),
        _ => Err("incompatible version extractor"),
    }
}
