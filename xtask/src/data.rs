use crate::{Result, sha256};
use serde::de::{self, Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use serde_json::{Value as V, json};
use std::{
    collections::{BTreeSet, HashSet},
    fmt, fs,
};

// Preserve duplicate-key errors at every depth before converting to Value.
struct Strict(V);
impl<'de> Deserialize<'de> for Strict {
    fn deserialize<D: Deserializer<'de>>(d: D) -> std::result::Result<Self, D::Error> {
        struct Json;
        impl<'de> Visitor<'de> for Json {
            type Value = Strict;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                f.write_str("a non-null JSON value")
            }
            fn visit_map<A: MapAccess<'de>>(
                self,
                mut m: A,
            ) -> std::result::Result<Strict, A::Error> {
                let mut obj = serde_json::Map::new();
                while let Some((k, Strict(v))) = m.next_entry::<String, Strict>()? {
                    if obj.insert(k.clone(), v).is_some() {
                        return Err(de::Error::custom(format!("duplicate key {k}")));
                    }
                }
                Ok(Strict(V::Object(obj)))
            }
            fn visit_seq<A: SeqAccess<'de>>(
                self,
                mut seq: A,
            ) -> std::result::Result<Strict, A::Error> {
                let mut items = vec![];
                while let Some(Strict(v)) = seq.next_element()? {
                    items.push(v)
                }
                Ok(Strict(V::Array(items)))
            }
            fn visit_str<E>(self, s: &str) -> std::result::Result<Strict, E> {
                Ok(Strict(s.into()))
            }
            fn visit_bool<E>(self, v: bool) -> std::result::Result<Strict, E> {
                Ok(Strict(v.into()))
            }
            fn visit_u64<E>(self, v: u64) -> std::result::Result<Strict, E> {
                Ok(Strict(v.into()))
            }
            fn visit_i64<E>(self, v: i64) -> std::result::Result<Strict, E> {
                Ok(Strict(v.into()))
            }
        }
        d.deserialize_any(Json)
    }
}
pub fn list(v: &V) -> &[V] {
    v.as_array().map(Vec::as_slice).unwrap_or_default()
}
pub fn text(v: &V) -> &str {
    v.as_str().unwrap_or_default()
}
fn read(path: &str) -> Result<String> {
    let s = fs::read_to_string(path)?;
    if s.contains('\r') || s.starts_with('\u{feff}') {
        return Err(format!("{path}: expected LF and no BOM").into());
    }
    Ok(s)
}
fn schema(name: &str) -> Result<V> {
    Ok(serde_json::from_str::<Strict>(&read(&format!("schema/{name}.schema.json"))?)?.0)
}
fn rows(path: &str, name: &str, key: &str) -> Result<Vec<V>> {
    let mut spec = schema(name)?;
    if name == "cases" {
        spec["properties"]["expected"] = schema("result")?;
    }
    let validator = jsonschema::draft202012::new(&spec)?;
    let input = read(path)?;
    if !key.is_empty() && !input.is_empty() && !input.ends_with('\n') {
        return Err(format!("{path}: missing final LF").into());
    }
    let lines = if key.is_empty() {
        vec![input.as_str()]
    } else {
        input.lines().collect()
    };
    if lines.is_empty() && !path.starts_with("fixtures/test_") {
        return Err(format!("empty {path}").into());
    }
    let mut seen = HashSet::new();
    let mut prev = String::new();
    let mut out = Vec::new();
    for (i, line) in lines.into_iter().enumerate() {
        let at = format!("{path}:{}", i + 1);
        let Strict(v) = serde_json::from_str(line).map_err(|e| format!("{at}: {e}"))?;
        validator
            .validate(&v)
            .map_err(|e| format!("{at} {}: {e}", e.instance_path()))?;
        if !key.is_empty() {
            let id = text(&v[key]);
            if !seen.insert(id.to_owned()) || name != "cases" && id < prev.as_str() {
                return Err(format!("{at}: duplicate or unsorted {id}").into());
            }
            prev = id.into();
        }
        out.push(v)
    }
    Ok(out)
}
pub struct Data {
    pub manifest: V,
    pub vocab: V,
    pub products: Vec<V>,
    pub rules: Vec<V>,
    pub cases: Vec<V>,
    pub sources: Vec<V>,
    pub test_products: Vec<V>,
    pub test_rules: Vec<V>,
}
pub const FILES: [&str; 5] = [
    "manifest.json",
    "vocab.json",
    "rules.jsonl",
    "products.jsonl",
    "sources.jsonl",
];
// Keep the published field order independent of serde_json map ordering.
fn manifest_json(m: &V) -> Result<String> {
    #[derive(serde::Serialize)]
    struct Manifest<'a> {
        format_version: &'a V,
        ruleset_version: &'a V,
        #[serde(skip_serializing_if = "Option::is_none")]
        released_at: Option<&'a V>,
        operators: &'a V,
        version_syntax: &'a V,
        files: Files<'a>,
    }
    #[derive(serde::Serialize)]
    struct Files<'a> {
        #[serde(rename = "vocab.json")]
        vocab: &'a V,
        #[serde(rename = "products.jsonl")]
        products: &'a V,
        #[serde(rename = "rules.jsonl")]
        rules: &'a V,
        #[serde(rename = "sources.jsonl")]
        sources: &'a V,
    }
    let f = &m["files"];
    Ok(serde_json::to_string_pretty(&Manifest {
        format_version: &m["format_version"],
        ruleset_version: &m["ruleset_version"],
        released_at: m.get("released_at"),
        operators: &m["operators"],
        version_syntax: &m["version_syntax"],
        files: Files {
            vocab: &f["vocab.json"],
            products: &f["products.jsonl"],
            rules: &f["rules.jsonl"],
            sources: &f["sources.jsonl"],
        },
    })?)
}
impl Data {
    pub fn load(write: bool) -> Result<Self> {
        let mut d = Self {
            manifest: rows("data/manifest.json", "manifest", "")?.remove(0),
            vocab: rows("data/vocab.json", "vocab", "")?.remove(0),
            products: rows("data/products.jsonl", "products", "id")?,
            rules: rows("data/rules.jsonl", "rules", "rule_id")?,
            sources: rows("data/sources.jsonl", "sources", "source_id")?,
            cases: rows("fixtures/cases.jsonl", "cases", "id")?,
            test_rules: rows("fixtures/test_rules.jsonl", "rules", "rule_id")?,
            test_products: rows("fixtures/test_products.jsonl", "products", "id")?,
        };
        d.references()?;
        let original = d.manifest.clone();
        let ops: BTreeSet<_> = d
            .rules
            .iter()
            .flat_map(|r| list(&r["match"]))
            .map(|op| text(&op["op"]))
            .collect();
        if write {
            d.manifest["operators"] = json!(ops)
        } else if ops != list(&d.manifest["operators"]).iter().map(text).collect() {
            return Err("manifest operators differ".into());
        }
        for file in &FILES[1..] {
            let digest = format!("sha256:{}", sha256::hex(&fs::read(format!("data/{file}"))?));
            if write {
                d.manifest["files"][file] = digest.into()
            } else if d.manifest["files"][file] != digest {
                return Err(format!("digest mismatch: {file}").into());
            }
        }
        if write && original != d.manifest {
            fs::write(
                "data/manifest.json",
                format!("{}\n", manifest_json(&d.manifest)?),
            )?
        }
        Ok(d)
    }
    fn references(&self) -> Result<()> {
        for key in ["os", "arch", "runtime"] {
            let mut aliases = HashSet::new();
            for a in self.vocab["environment"][key]
                .as_object()
                .into_iter()
                .flat_map(|m| m.values())
                .flat_map(list)
            {
                if !aliases.insert(text(a).to_ascii_lowercase()) {
                    return Err(format!("ambiguous {key} alias {a}").into());
                }
            }
        }
        for s in &self.sources {
            if s["source_id"] == "test-only-fixture"
                || (s["status"] == "verified") == s["verified_at"].is_null()
                || matches!(text(&s["kind"]), "source_code" | "vendor_docs") && s["url"].is_null()
            {
                return Err(format!("incomplete source {}", s["source_id"]).into());
            }
        }
        // Older snapshots require a date even for pending rules. Once the
        // schema makes it optional, enforce evidence-dependent presence.
        let conditional_dates = !list(&schema("rules")?["required"])
            .iter()
            .any(|k| k == "verified_at");
        let mut products: Vec<&V> = Vec::new();
        let mut rules: Vec<&V> = Vec::new();
        for (test, ps, rs) in [
            (false, &self.products, &self.rules),
            (true, &self.test_products, &self.test_rules),
        ] {
            products.extend(ps.iter());
            rules.extend(rs.iter());
            for p in ps {
                let id = &p["id"];
                if products.iter().filter(|q| q["id"] == *id).count() != 1
                    || p["kind"] == "app"
                        && (id != &format!("{}.{}", text(&p["brand"]), text(&p["product"]))
                            || !list(&self.vocab["categories"]).contains(&p["category"]))
                    || !p["language"].is_null()
                        && !list(&self.vocab["languages"]).contains(&p["language"])
                    || !p["deprecated"]["replaced_by"].is_null()
                        && !products
                            .iter()
                            .any(|q| q["id"] == p["deprecated"]["replaced_by"])
                {
                    return Err(format!("invalid product {id}").into());
                }
            }
            for r in rs {
                let id = &r["rule_id"];
                let t = &r["target"];
                let surface = t["dimension"] == "surface";
                if id == "resolve.app.common_brand"
                    || rules.iter().filter(|q| q["rule_id"] == *id).count() != 1
                    || !r["deprecated"]["replaced_by"].is_null()
                        && !rules
                            .iter()
                            .any(|q| q["rule_id"] == r["deprecated"]["replaced_by"])
                    || !products.iter().any(|p| {
                        p["id"] == t["product_id"]
                            && if surface {
                                p["kind"] == "app"
                                    && list(&self.vocab["surfaces"]).contains(&t["value"])
                            } else {
                                p["kind"] == t["dimension"]
                            }
                    })
                    || !valid_ops(r, &self.vocab)
                {
                    return Err(format!("invalid rule {id}").into());
                }
                if test && conditional_dates && r["source_ids"] != json!(["test-only-fixture"]) {
                    return Err(format!("{id}: invalid test source").into());
                }
                let mut primary = false;
                let mut verified = false;
                for sid in list(&r["source_ids"]) {
                    if test && sid == "test-only-fixture" {
                        primary = true;
                        continue;
                    }
                    let source = self
                        .sources
                        .iter()
                        .find(|s| s["source_id"] == *sid)
                        .ok_or_else(|| format!("{id}: missing source {sid}"))?;
                    primary |= source["kind"] != "lead";
                    verified |= source["kind"] != "lead" && source["status"] == "verified";
                }
                if conditional_dates && verified == r["verified_at"].is_null() {
                    return Err(
                        format!("{id}: verified_at must match source verification status").into(),
                    );
                }
                let mut positive = false;
                for eid in list(&r["example_ids"]) {
                    let case = self
                        .cases
                        .iter()
                        .find(|c| c["id"] == *eid)
                        .ok_or_else(|| format!("{id}: missing example {eid}"))?;
                    positive |= (test || !verified || case["synthetic"] != true)
                        && list(&case["candidates"]).iter().any(|c| c["rule"] == *id);
                }
                if !primary || !positive {
                    return Err(format!("{id}: missing evidence").into());
                }
                if !test && !self.cases.iter().any(|case| near_miss(r, case)) {
                    return Err(format!("{id}: missing synthetic near-miss negative").into());
                }
            }
        }
        for c in &self.cases {
            let extra = list(&c["test_rules"]);
            let cs = list(&c["candidates"]);
            if c["synthetic"] == true && !c["source"].is_null()
                || c["synthetic"] != true
                    && !self
                        .sources
                        .iter()
                        .any(|s| s["source_id"] == c["source"] && s["kind"] != "lead")
                || extra
                    .iter()
                    .any(|id| !self.test_rules.iter().any(|r| r["rule_id"] == *id))
                || cs.iter().any(|m| {
                    !extra.contains(&m["rule"])
                        && !self.rules.iter().any(|r| r["rule_id"] == m["rule"])
                })
                || cs
                    .windows(2)
                    .any(|w| candidate_key(&w[0]) > candidate_key(&w[1]))
                || c["expected"].to_string().len() > 1536
            {
                return Err(format!("invalid case {}", c["id"]).into());
            }
        }
        Ok(())
    }
}
// Use anchor literals so that an unrelated comment field such as "cli"
// cannot stand in for a negative from the same product family. Check
// candidates before resolution, which can hide matches through conflicts.
fn near_miss(rule: &V, case: &V) -> bool {
    if case["synthetic"] != true
        || list(&case["candidates"])
            .iter()
            .any(|c| c["rule"] == rule["rule_id"])
    {
        return false;
    }
    list(&rule["match"]).iter().any(|op| {
        let (header, literals) = match text(&op["op"]) {
            "ua_product" => ("user-agent", list(&op["names"])),
            "ua_lead" => ("user-agent", std::slice::from_ref(&op["phrase"])),
            "header_eq" => (text(&op["header"]), list(&op["values"])),
            _ => return false,
        };
        list(&case["headers"]).iter().any(|pair| {
            text(&pair[0]).eq_ignore_ascii_case(header)
                && literals
                    .iter()
                    .any(|literal| contains_literal(&pair[1], text(literal)))
        })
    })
}

fn contains_literal(value: &V, literal: &str) -> bool {
    if let Some(s) = value.as_str() {
        return s.contains(literal);
    }
    // The case schema guarantees lowercase, even-length hex. Compare only
    // at byte boundaries, including when surrounding bytes are not UTF-8.
    let hex = text(&value["hex"]);
    (0..hex.len()).step_by(2).any(|start| {
        hex.get(start..start + 2 * literal.len())
            .is_some_and(|part| {
                literal
                    .bytes()
                    .enumerate()
                    .all(|(i, b)| u8::from_str_radix(&part[2 * i..2 * i + 2], 16) == Ok(b))
            })
    })
}

fn candidate_key(v: &V) -> (&str, &str) {
    (text(&v["rule"]), text(&v["version"]))
}
fn valid_ops(r: &V, vocab: &V) -> bool {
    let ops = list(&r["match"]);
    let count = |name: &str| ops.iter().filter(|o| o["op"] == name).count();
    let product = ops.iter().find(|o| o["op"] == "ua_product");
    let lead = count("ua_lead");
    let item = count("comment_item");
    let header_only = product.is_none() && lead == 0;
    let dim = text(&r["target"]["dimension"]);
    if count("ua_product") + lead > 1
        || item > 1
        || header_only && !matches!(dim, "surface" | "app")
        || dim == "surface" && !r["version"].is_null()
    {
        return false;
    }
    for op in ops {
        if text(&op["op"]).starts_with("comment_") && product.is_none() {
            return false;
        }
        if header_only
            && dim == "app"
            && list(&op["values"]).iter().any(|v| {
                !list(&vocab["header_app_allowlist"])
                    .iter()
                    .any(|a| a["header"] == op["header"] && a["value"] == *v)
            })
        {
            return false;
        }
        if list(&op["names"])
            .iter()
            .any(|n| list(&vocab["generic_names"]).contains(n))
            || !op["suffix_eq"].is_null() && !op["suffix_segments"].is_null()
        {
            return false;
        }
    }
    match text(&r["version"]["from"]) {
        "" => true,
        "suffix" => product.is_some_and(|p| p["suffix_eq"].is_null()),
        "next_token" => product.is_some_and(|p| !p["suffix_eq"].is_null()),
        "suffix_segment" => {
            product.is_some_and(|p| p["suffix_segments"].as_u64() >= r["version"]["index"].as_u64())
        }
        "lead_suffix" => lead == 1,
        "comment_item" => item == 1,
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn manifest_order_is_stable() -> Result {
        let original = include_str!("../../data/manifest.json");
        let mut value: V = serde_json::from_str(original)?;
        assert_eq!(format!("{}\n", manifest_json(&value)?), original);
        value["released_at"] = json!("2026-01-01");
        let encoded = manifest_json(&value)?;
        assert!(encoded.find("ruleset_version") < encoded.find("released_at"));
        assert!(encoded.find("released_at") < encoded.find("operators"));
        Ok(())
    }

    #[test]
    fn strict_json() {
        for input in [
            r#"{"a":[{"b":1,"\u0062":2}]}"#,
            r#"{"a":[null]}"#,
            "{} {}",
            "1.5",
        ] {
            assert!(serde_json::from_str::<Strict>(input).is_err());
        }
    }
    #[test]
    fn near_miss_requires_an_unmatched_anchor_in_the_relevant_header() {
        let rule = json!({"rule_id":"demo.cli.ua","match":[
            {"op":"ua_product","names":["Demo"]},
            {"op":"comment_fields","prefix":["cli"]}
        ]});
        let mut case = json!({"headers":[["User-Agent","DemoHelper/1"]],"candidates":[]});
        assert!(!near_miss(&rule, &case));
        case["synthetic"] = json!(true);
        assert!(near_miss(&rule, &case));
        case["candidates"] = json!([{"rule":"demo.cli.ua"}]);
        assert!(!near_miss(&rule, &case));
        case["candidates"] = json!([{"rule":"other.cli.ua"}]);
        case["headers"] = json!([["Originator", "Demo"], ["user-agent", "demo/1 (cli)"]]);
        assert!(!near_miss(&rule, &case));
        let header = json!({"match":[{"op":"header_eq","header":"originator","values":["Demo"]}]});
        assert!(near_miss(&header, &case));
        let lead = json!({"match":[{"op":"ua_lead","phrase":"Demo"}]});
        case["headers"] = json!([["USER-AGENT",{"hex":"ff44656d6f"}]]);
        assert!(near_miss(&lead, &case));
        case["headers"][0][1] = json!({"hex":"f44656d6f0"});
        assert!(!near_miss(&lead, &case));
    }

    #[test]
    fn structural_constraints() {
        let vocab = json!({"generic_names":["Browser"],"header_app_allowlist":[{"header":"originator","value":"Desktop"}]});
        let product = json!({"op":"ua_product","names":["Client"]});
        let item = json!({"op":"comment_item","name":"sub","from":2});
        let lead = json!({"op":"ua_lead","phrase":"Client Desktop"});
        let header = json!({"op":"header_eq","header":"originator","values":["Desktop"]});
        let mut r = json!({"target":{"dimension":"app"},"match":[header]});
        assert!(valid_ops(&r, &vocab));
        for ops in [
            json!([{"op":"ua_product","names":["Browser"]}]),
            json!([{"op":"header_eq","header":"originator","values":["Other"]}]),
            json!([item]),
            json!([lead, item]),
            json!([product, lead]),
            json!([product, product]),
            json!([product, item, item]),
        ] {
            r["match"] = ops;
            assert!(!valid_ops(&r, &vocab));
        }
        r["match"] = json!([product]);
        r["version"] = json!({"from":"suffix_segment","index":2});
        assert!(!valid_ops(&r, &vocab));
        r["match"][0]["suffix_segments"] = json!(2);
        assert!(valid_ops(&r, &vocab));
        r["match"][0]["suffix_eq"] = json!("Go");
        assert!(!valid_ops(&r, &vocab));
    }
}
