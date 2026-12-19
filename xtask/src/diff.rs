use crate::{Result, data::Data};
use serde_json::{Value, json};
use std::{
    io::{self, Write},
    process::{Command, Stdio},
    thread,
};

struct Random(u64);
impl Random {
    fn pick(&mut self, n: usize) -> usize {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (self.0 >> 32) as usize % n
    }
}
fn corpus(cases: &[Value], n: usize, seed: u64) -> Result<Vec<u8>> {
    let mut buf = Vec::new();
    let mut random = Random(seed);
    let mut samples = vec![];
    for c in cases {
        // The wire interface accepts headers only, so both sides use built-ins.
        writeln!(buf, "{}", json!({"headers":c["headers"]}))?;
        samples.push(c["headers"].as_array().ok_or("missing headers")?);
    }
    if samples.is_empty() {
        return Err("empty corpus".into());
    }
    for _ in 0..n {
        let mut h = samples[random.pick(samples.len())].clone();
        if h.is_empty() {
            h.push(json!(["user-agent", ""]))
        }
        let i = random.pick(h.len());
        let j = random.pick(samples.len());
        let mut s = h[i][1].as_str().unwrap_or_default().to_owned();
        match random.pick(12) {
            0 => h.push(h[i].clone()),
            1 => h.extend_from_slice(samples[j]),
            2 => {
                h[i][0] = h[i][0]
                    .as_str()
                    .unwrap_or_default()
                    .to_ascii_uppercase()
                    .into()
            }
            3 => h[i][1] = json!({"hex":format!("{:02x}",random.pick(256))}),
            4 => {
                h[i][1] = "X"
                    .repeat([127, 128, 129, 511, 512, 513][random.pick(6)])
                    .into()
            }
            5 => {
                h.remove(i);
            }
            6 => h[i][1] = format!(" {s} ").into(),
            7 => h.reverse(),
            8 => {
                // Keep token boundaries intact to exercise multi-product resolution.
                if let Some(other) = samples[j]
                    .iter()
                    .find(|pair| {
                        pair[0]
                            .as_str()
                            .is_some_and(|k| k.eq_ignore_ascii_case("user-agent"))
                    })
                    .and_then(|pair| pair[1].as_str())
                {
                    h[i] = json!(["user-agent", format!("{s} {other}")]);
                }
            }
            9 => {
                let mut bytes = s.into_bytes();
                bytes.insert(random.pick(bytes.len() + 1), random.pick(256) as u8);
                let mut hex = String::new();
                for b in bytes {
                    use std::fmt::Write;
                    write!(hex, "{b:02x}")?;
                }
                h[i][1] = json!({"hex":hex});
            }
            _ => {
                let pos = random.pick(s.chars().count() + 1);
                let offset = s.char_indices().nth(pos).map_or(s.len(), |(i, _)| i);
                let insert = [
                    "(",
                    ")",
                    "/",
                    " ",
                    "+b.1",
                    "-rc",
                    ",",
                    "1.2",
                    " curl/2",
                    " agent-sdk/3",
                ];
                s.insert_str(offset, insert[random.pick(insert.len())]);
                h[i][1] = s.into();
            }
        }
        writeln!(buf, "{}", json!({"headers":h}))?;
    }
    Ok(buf)
}
fn invoke(cmd: &mut Command, input: &[u8]) -> Result<Vec<u8>> {
    let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).spawn()?;
    let mut stdin = child.stdin.take().ok_or("missing stdin")?;
    let output = thread::scope(|scope| -> Result<_> {
        let writer = scope.spawn(move || stdin.write_all(input));
        let output = child.wait_with_output()?;
        let written = writer.join().map_err(|_| "input writer failed")?;
        if !output.status.success() {
            return Err(format!("{cmd:?} failed: {}", output.status).into());
        }
        written?;
        Ok(output.stdout)
    })?;
    Ok(output)
}
pub fn run(d: &Data, cmd: &str, opts: &[String]) -> Result {
    let mut seed = 20261219;
    let mut n = 1000;
    for pair in opts.chunks(2) {
        let value = pair.get(1).ok_or("missing option value")?;
        match pair[0].as_str() {
            "--inputs" => n = value.parse()?,
            "--seed" => seed = value.parse()?,
            _ => return Err("expected --inputs or --seed".into()),
        }
    }
    let input = corpus(&d.cases, n, seed)?;
    if cmd == "gen-inputs" {
        io::stdout().write_all(&input)?;
        return Ok(());
    }
    let rust = invoke(
        Command::new("cargo").args([
            "run",
            "--quiet",
            "-p",
            "agent-ident",
            "--example",
            "identify",
        ]),
        &input,
    )?;
    let python = invoke(
        Command::new("python3")
            .env("PYTHONPATH", "sdks/python/src")
            .args(["-m", "agent_ident._cli"]),
        &input,
    )?;
    let mut a = std::str::from_utf8(&rust)?.lines();
    let mut b = std::str::from_utf8(&python)?.lines();
    for (i, line) in std::str::from_utf8(&input)?.lines().enumerate() {
        let x: Value = serde_json::from_str(a.next().ok_or("short Rust output")?)?;
        let y: Value = serde_json::from_str(b.next().ok_or("short Python output")?)?;
        if x != y || x["expected"].to_string().len() > 1536 {
            return Err(format!("line {}: {line}\nRust: {x}\nPython: {y}", i + 1).into());
        }
    }
    if a.next().is_some() || b.next().is_some() {
        return Err("extra output".into());
    }
    println!("{} inputs matched (seed {seed})", n + d.cases.len());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reproducible_mutations_and_fixture_prefix() -> Result {
        // Cargo runs unit tests in the package directory. Only the headers
        // are needed here, so no filesystem or global directory change is needed.
        let cases = include_str!("../../fixtures/cases.jsonl")
            .lines()
            .map(serde_json::from_str)
            .collect::<serde_json::Result<Vec<Value>>>()?;
        let inputs = corpus(&cases, 512, 42)?;
        assert_eq!(inputs, corpus(&cases, 512, 42)?);
        assert_ne!(inputs, corpus(&cases, 512, 43)?);
        assert!(inputs.starts_with(&corpus(&cases, 0, 42)?));
        let rows = std::str::from_utf8(&inputs)?.lines().collect::<Vec<_>>();
        assert_eq!(rows.len(), cases.len() + 512);
        for (line, case) in rows.iter().zip(&cases) {
            assert_eq!(
                serde_json::from_str::<Value>(line)?,
                json!({"headers":case["headers"]})
            );
        }
        Ok(())
    }
}
