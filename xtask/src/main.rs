//! Repository maintenance tasks.
mod data;
mod diff;
mod generate;
mod scan_public;
mod sha256;

use data::Data;
use std::{env, path::Path};
type Result<T = ()> = std::result::Result<T, Box<dyn std::error::Error>>;
fn main() -> Result {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .ok_or("no root")?;
    env::set_current_dir(root)?;
    let args: Vec<_> = env::args().skip(1).collect();
    let Some((cmd, opts)) = args.split_first() else {
        return Err("missing command".into());
    };
    match cmd.as_str() {
        "scan-public" if opts == ["--stdin"] => scan_public::stdin().map_err(Into::into),
        "scan-public" if opts.is_empty() => scan_public::run(root).map_err(Into::into),
        "validate" if opts.is_empty() || opts == ["--write-manifest"] => {
            let data = Data::load(!opts.is_empty())?;
            // Manifest regeneration precedes code generation in the contribution workflow.
            if opts.is_empty() {
                generate::run(&data, "codegen", true)?;
                fixture_tests()?;
            }
            Ok(())
        }
        "codegen" | "sync-python" if opts.is_empty() || opts == ["--check"] => {
            generate::run(&Data::load(false)?, cmd, !opts.is_empty())
        }
        "release-check" => generate::release(&Data::load(false)?, opts),
        "gen-inputs" | "diff" => diff::run(&Data::load(false)?, cmd, opts),
        "help" | "-h" | "--help" => {
            println!(
                "validate runs the Rust fixture and order-independence tests unless writing the manifest.\ncargo xtask validate [--write-manifest] | codegen [--check] | sync-python [--check] | scan-public [--stdin] | diff/gen-inputs [--inputs N] [--seed S] | release-check [--version V] [--copy-licenses] [--resume]"
            );
            Ok(())
        }
        _ => Err(format!("invalid arguments: {args:?}").into()),
    }
}

fn fixture_tests() -> Result {
    let status = std::process::Command::new("cargo")
        .args([
            "test",
            "--quiet",
            "--locked",
            "-p",
            "agent-ident",
            "--test",
            "order_independence",
        ])
        .status()?;
    if !status.success() {
        return Err("fixture resolution failed".into());
    }
    Ok(())
}
