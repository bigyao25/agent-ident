//! Read one request per line and emit its identification and sorted evidence.
mod common;
use agent_ident::{Engine, Signals};
use serde_json::{Value, json};
use std::io::{self, BufRead, Write};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let request: Value = serde_json::from_str(&line?)?;
        let s = Signals::from_headers(common::headers(&request)?);
        let engine = Engine::builtin();
        let candidates = engine.candidates(&s);
        let result = engine.resolve(&s, &candidates);
        writeln!(
            out,
            "{}",
            json!({"expected":result,"candidates":candidates})
        )?;
    }
    out.flush()?;
    Ok(())
}
