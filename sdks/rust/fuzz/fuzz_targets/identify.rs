#![no_main]

use agent_ident::{Engine, Header, Signals, identify};
use libfuzzer_sys::fuzz_target;

const NAMES: [&str; 9] = [
    "user-agent",
    "originator",
    "x-app",
    "x-stainless-lang",
    "x-stainless-package-version",
    "x-stainless-os",
    "x-stainless-arch",
    "x-stainless-runtime",
    "x-stainless-runtime-version",
];

fn check(headers: &[(&str, &[u8])]) {
    let signals = Signals::from_headers(headers.iter().copied());
    for (key, value) in signals.iter() {
        assert!(value.len() <= if key == Header::UserAgent { 512 } else { 128 });
        assert!(!value.is_empty() && value.trim() == value && value.is_ascii());
    }
    let engine = Engine::builtin();
    let mut candidates = engine.candidates(&signals);
    assert!(candidates.is_sorted());
    let result = engine.resolve(&signals, &candidates);
    candidates.reverse();
    assert_eq!(result, engine.resolve(&signals, &candidates));
    assert_eq!(result, identify(headers.iter().rev().copied()));
    assert!(result.conflicts.windows(2).all(|p| p[0] < p[1]));
    assert!(serde_json::to_vec(&result).unwrap().len() <= 1536);
}

fuzz_target!(|bytes: &[u8]| {
    // Raw UA seeds reach the grammar immediately. NUL-delimited fields also
    // exercise arbitrary signal combinations, duplicate names and invalid bytes.
    check(&[("user-agent", bytes)]);
    let headers: Vec<_> = bytes
        .split(|b| *b == 0)
        .take(32)
        .filter_map(|field| {
            let (&selector, value) = field.split_first()?;
            Some((NAMES[selector as usize % NAMES.len()], value))
        })
        .collect();
    check(&headers);
});
