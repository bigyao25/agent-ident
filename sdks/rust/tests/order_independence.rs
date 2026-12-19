//! Deterministically shuffle the rule table for every case.
mod common;
use agent_ident::Engine;
#[test]
fn order_independence() -> Result<(), Box<dyn std::error::Error>> {
    let mut rules = Engine::builtin().rules().to_vec();
    let mut seed = 20261219u64;
    for _ in 0..30 {
        for i in (1..rules.len()).rev() {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            rules.swap(i, (seed >> 32) as usize % (i + 1));
        }
        common::check(&Engine::from_rules(rules.clone())?)?;
    }
    Ok(())
}
