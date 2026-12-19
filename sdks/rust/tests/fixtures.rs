//! Conformance to the published test vectors.
mod common;
#[test]
fn fixtures() -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(agent_ident::RULESET_VERSION, env!("CARGO_PKG_VERSION"));
    common::check(agent_ident::Engine::builtin())
}
