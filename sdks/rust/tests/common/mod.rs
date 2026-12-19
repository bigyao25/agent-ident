mod extra;
#[path = "../../examples/common/mod.rs"]
mod input;
use agent_ident::*;
use serde_json::{Value, json};

pub fn check(engine: &Engine) -> Result<(), Box<dyn std::error::Error>> {
    for line in include_str!("../../../../fixtures/cases.jsonl").lines() {
        let case: Value = serde_json::from_str(line)?;
        let id = &case["id"];
        let headers = input::headers(&case)?;
        let signals = Signals::from_headers(headers.clone());
        let custom;
        let e = if let Some(ids) = case["test_rules"].as_array() {
            let extra: Vec<_> = extra::EXTRA
                .iter()
                .copied()
                .filter(|r| ids.iter().any(|v| v == r.id))
                .collect();
            custom = engine.with_rules(&extra)?;
            &custom
        } else {
            assert_eq!(json!(identify(headers)), case["expected"], "{id}");
            engine
        };
        let mut candidates = e.candidates(&signals);
        assert_eq!(json!(candidates), case["candidates"], "{id}");
        let result = e.identify(&signals);
        assert_eq!(json!(result), case["expected"], "{id}");
        candidates.reverse();
        assert_eq!(e.resolve(&signals, &candidates), result, "{id}");
        assert!(serde_json::to_vec(&result)?.len() <= 1536);
        if !case["signals"].is_null() {
            let mut actual = json!({});
            let keys = [
                "user_agent",
                "originator",
                "x_app",
                "stainless_lang",
                "stainless_package_version",
                "stainless_os",
                "stainless_arch",
                "stainless_runtime",
                "stainless_runtime_version",
            ];
            for (h, v) in signals.iter() {
                actual[keys[h as usize]] = v.into()
            }
            assert_eq!(actual, case["signals"], "{id}");
        }
    }
    Ok(())
}
