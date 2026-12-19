use crate::{engine::Rule, generated::vocab, version::normalize, *};
use std::cmp::Reverse;

struct Merged<'a> {
    rule: &'a Rule,
    version: Option<String>,
    conflict: bool,
    common: bool,
    confidence: Confidence,
}
impl Engine {
    fn merge<'a>(
        &'a self,
        candidates: &[Candidate],
        dim: Dimension,
        product: Option<&str>,
        conflicts: &mut Vec<Dimension>,
    ) -> Option<Merged<'a>> {
        let mut matches = candidates.iter().filter_map(|c| {
            let r = self
                .rules
                .iter()
                .find(|r| r.id == c.rule && r.dimension == dim)?;
            if dim == Dimension::Surface && Some(r.product.id) != product {
                return None;
            }
            Some((r, c.version.as_deref().and_then(normalize)))
        });
        let (first, mut version) = matches.next()?;
        let mut best = first;
        let mut lowest = first.confidence;
        let mut distinct = false;
        let mut different_brand = false;
        let mut conflict = false;
        for (r, v) in matches {
            distinct |= r.product.id != first.product.id || r.surface != first.surface;
            different_brand |= r.product.id.split('.').next() != first.product.id.split('.').next();
            lowest = lowest.min(r.confidence);
            if (r.confidence, Reverse(r.id)) > (best.confidence, Reverse(best.id)) {
                best = r
            }
            if let Some(v) = v {
                conflict |= version.is_some_and(|prev| prev != v);
                version = Some(v)
            }
        }
        if distinct || conflict {
            conflicts.push(dim)
        }
        if distinct && (dim != Dimension::App || different_brand) {
            return None;
        }
        Some(Merged {
            rule: best,
            confidence: if distinct { lowest } else { best.confidence },
            common: distinct,
            conflict,
            version: if conflict || distinct {
                None
            } else {
                version.map(str::to_owned)
            },
        })
    }
    /// Apply the reference policy. Unknown evidence IDs are ignored.
    pub fn resolve(&self, s: &Signals, c: &[Candidate]) -> Identification {
        use Dimension::*;
        let mut conflicts = Vec::new();
        let a = self.merge(c, App, None, &mut conflicts);
        let product = a.as_ref().filter(|m| !m.common).map(|m| m.rule.product.id);
        let app = a.and_then(|m| {
            let (brand, id) = m.rule.product.id.split_once('.')?;
            Some(crate::App {
                brand,
                product: product.map(|_| id),
                category: product.and(m.rule.product.category),
                version: m.version,
                confidence: m.confidence,
                rule: if m.common {
                    "resolve.app.common_brand"
                } else {
                    m.rule.id
                },
            })
        });
        let surface = self
            .merge(c, Surface, product, &mut conflicts)
            .and_then(|m| {
                Some(crate::Surface {
                    id: m.rule.surface?,
                    confidence: m.confidence,
                    rule: m.rule.id,
                })
            });
        let sdk = self.merge(c, Sdk, None, &mut conflicts).map(|mut m| {
            let p = m.rule.product;
            if let Some(lang) = p.stainless_lang {
                let mismatch = s.get(Header::StainlessLang).is_some_and(|v| v != lang);
                let differs = s
                    .get(Header::StainlessPackageVersion)
                    .and_then(normalize)
                    .zip(m.version.as_deref())
                    .is_some_and(|(a, b)| a != b);
                if mismatch {
                    m.confidence = Confidence::Medium
                }
                if differs {
                    m.version = None
                }
                if (differs || mismatch) && !m.conflict {
                    conflicts.push(Sdk)
                }
            }
            crate::Sdk {
                id: p.id,
                language: p.language,
                version: m.version,
                confidence: m.confidence,
                rule: m.rule.id,
            }
        });
        let http = self
            .merge(c, Http, None, &mut conflicts)
            .map(|m| crate::Http {
                id: m.rule.product.id,
                version: m.version,
                confidence: m.confidence,
                rule: m.rule.id,
            });
        let status = if app.is_some() || sdk.is_some() || http.is_some() {
            Status::Matched
        } else {
            Status::Unknown
        };
        Identification {
            app,
            surface,
            sdk,
            http,
            status,
            conflicts,
            environment: environment(s),
        }
    }
}
fn environment(s: &Signals) -> Option<Environment> {
    let lookup = |h, table: &[(&'static str, &'static str)]| {
        let v = s.get(h)?;
        table
            .iter()
            .find(|(alias, _)| alias.eq_ignore_ascii_case(v))
            .map(|(_, id)| *id)
    };
    let os = lookup(Header::StainlessOs, vocab::OS);
    let arch = lookup(Header::StainlessArch, vocab::ARCH);
    let runtime = lookup(Header::StainlessRuntime, vocab::RUNTIME);
    let runtime_version = runtime
        .and(s.get(Header::StainlessRuntimeVersion))
        .and_then(|v| normalize(v.strip_prefix('v').unwrap_or(v)))
        .map(str::to_owned);
    (os.is_some() || arch.is_some() || runtime.is_some()).then_some(Environment {
        os,
        arch,
        runtime,
        runtime_version,
    })
}
