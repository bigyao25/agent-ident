//! `cargo xtask scan-public`: fail if a tracked file contains a denied term.
//!
//! The denied terms are stored only as SHA-256 digests of their lowercase
//! UTF-8 bytes, so this public repository never contains them in plain text.
//! Every tracked text file is lowercased and every byte window whose length
//! equals a denied term's length is hashed and compared.

use std::collections::BTreeSet;
use std::path::Path;
use std::process::Command;

use crate::sha256;

/// (byte length, lowercase hex SHA-256) of each denied term.
const DENIED: &[(usize, &str)] = &[
    (
        7,
        "3a6632318cb6be4095716f18302c821262aa5e1b485860de8ba32bbb1ae41082",
    ),
    (
        8,
        "48933b3a3ad659a1ce0210fcb74937cf945389f1fdab207f208e916d6f841c73",
    ),
    (
        8,
        "5e227e685c50351c5e173d29cf83855501575c33ff4aa522f26d2d8363cfa1df",
    ),
    (
        5,
        "e61c7e9d0d1f706e01408402a39db5ec81a844109e6691c631160e886f277175",
    ),
    (
        11,
        "c00a3b27e21a97da614f04df94d1cf498c2636498a93bee590e9e5aba0df30c0",
    ),
    (
        11,
        "f18e672a2a68887e4fc1ee0e792dbb4e99db51597c98bc091cfd765876445581",
    ),
    (
        7,
        "285d5cf81f4a7ed1714559e07391060e1db39c2df3878774d1f5269fc95f6684",
    ),
    (
        12,
        "693b523fdc6928b935c05def815680bea35529bbe71c840a6b499125871d4471",
    ),
    (
        12,
        "d2204e65dc1e42a2d168c8bf75d1e0deca0547fb6f65c6aade81e52e0a225816",
    ),
    (
        5,
        "9b05ac02ae97a75604649059d404ff47996bd2178e2495e0de5005a22029cb9b",
    ),
    (
        5,
        "585c11e8f7d37f848fd47aaff924c4c9599865c6b6272acffb91bad56eab1103",
    ),
    (
        9,
        "ff2ccb4de7167aa4f1ccf40cb3ab5c55292bfd19705819c04442dfca22714259",
    ),
    (
        12,
        "2efc7382c0e9ecad771390517c24bf0f13d15b0d3e230ae9ca5198e5ed6f94d0",
    ),
    (
        10,
        "ea638c889aefbf266189a35733cd038b9edc6c377cbc7f7e37f898b1a5a27ab0",
    ),
    (
        11,
        "f8de3285c5db86837351fd89c2a1041c15de23d5bcdc52e5f0dbfd65ec7a6378",
    ),
    (
        9,
        "f3f8f7579534dd8c0b45be39691f57514a22e671f673fd8683c6167eabe9325a",
    ),
];

// Exact lowercase spellings of ordinary phrases that collide only after
// folding. Never exempt an unbroken term or a different separator pattern.
const COMMON_PHRASES: &[&str] = &[
    "ffcb86110bc0b75f83b59cfbdbf153e0e84086b585bb465ca68f32831833c5d1",
    "c62d457a82f55c51e9b616966e76cf6c46e9a885350ac1c7ec9fb37493fb2d54",
    "a683ccb91db227378e685d71ede9f62bf8078ab9178d89e0e71c87b1b962b761",
];

use base64::{
    Engine,
    engine::general_purpose::{STANDARD_NO_PAD, URL_SAFE_NO_PAD},
};
use std::io::Read;

pub fn stdin() -> Result<(), String> {
    let mut bytes = Vec::new();
    std::io::stdin()
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    scan(&bytes, DENIED).map_err(|reason| format!("commit metadata: {reason}"))
}

pub fn run(root: &Path) -> Result<(), String> {
    let output = Command::new("git")
        .args([
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
        ])
        .current_dir(root)
        .output()
        .map_err(|e| format!("cannot run git: {e}"))?;
    if !output.status.success() {
        return Err("git ls-files failed".into());
    }
    let mut scanned = 0;
    for name in output.stdout.split(|b| *b == 0).filter(|n| !n.is_empty()) {
        scan(name, DENIED).map_err(|reason| format!("path #{}: {reason}", scanned + 1))?;
        let rel = std::str::from_utf8(name).map_err(|e| e.to_string())?;
        let path = root.join(rel);
        if path.is_symlink() {
            return Err(format!("unsupported symlink: {rel}"));
        }
        let bytes = std::fs::read(path).map_err(|e| format!("{rel}: {e}"))?;
        // Only the two exact exclusion patterns in the root ignore file are exempt.
        let bytes = if rel == ".gitignore" {
            bytes
                .split(|b| *b == b'\n')
                .map(|line| {
                    if sha256::hex(line.strip_prefix(b"**/").unwrap_or(line))
                        == "285d5cf81f4a7ed1714559e07391060e1db39c2df3878774d1f5269fc95f6684"
                    {
                        &[][..]
                    } else {
                        line
                    }
                })
                .collect::<Vec<_>>()
                .join(&b'\n')
        } else {
            bytes
        };
        scan(&bytes, DENIED).map_err(|reason| format!("{rel}: {reason}"))?;
        scanned += 1;
    }
    println!("scan-public: {scanned} files clean");
    Ok(())
}

fn scan(bytes: &[u8], denied: &[(usize, &str)]) -> Result<(), String> {
    if bytes.contains(&0) || std::str::from_utf8(bytes).is_err() {
        return Err("binary or non-UTF-8 content".into());
    }
    let lengths: BTreeSet<_> = denied.iter().map(|(n, _)| *n).collect();
    let check = |input: &[u8]| {
        let lower = input.to_ascii_lowercase();
        // Unbroken terms match anywhere. A match formed by joining words must
        // span complete words, otherwise ordinary prose can match by accident.
        let mut folded = Vec::new();
        let mut offsets = Vec::new();
        for (i, &byte) in lower.iter().enumerate() {
            if byte.is_ascii_alphanumeric() {
                folded.push(byte);
                offsets.push(i);
            }
        }
        let whole_words = |start: usize, end: usize| {
            (start == 0 || !lower[start - 1].is_ascii_alphanumeric())
                && !lower.get(end).is_some_and(u8::is_ascii_alphanumeric)
        };
        for &n in &lengths {
            let joined = offsets.windows(n).enumerate().filter_map(|(i, span)| {
                let start = span[0];
                let end = span[n - 1] + 1;
                if end - start == n || !whole_words(start, end) {
                    return None;
                }
                Some((start, end, &folded[i..i + n]))
            });
            let raw = lower.windows(n).enumerate().map(|(i, w)| (i, i + n, w));
            for (start, end, window) in raw.chain(joined) {
                let digest = sha256::hex(window);
                if denied.iter().any(|(len, d)| *len == n && *d == digest) {
                    if end - start > n {
                        if COMMON_PHRASES.contains(&sha256::hex(&lower[start..end]).as_str()) {
                            continue;
                        }
                    } else if window.iter().any(|b| b.is_ascii_whitespace() || *b == b'-')
                        && !whole_words(start, end)
                    {
                        continue;
                    } else if window.contains(&b'/')
                        && !window.ends_with(b"/")
                        && lower.get(end).is_some_and(u8::is_ascii_alphanumeric)
                    {
                        // A directory component must not match a longer name.
                        continue;
                    }
                    let line = 1 + input[..start].iter().filter(|&&b| b == b'\n').count();
                    return Err(format!("line {line}: denied term of {n} bytes"));
                }
            }
        }
        Ok(())
    };
    check(bytes)?;
    // Decode standalone padded or unpadded standard and URL-safe Base64 tokens.
    for token in bytes
        .split(|b| !b.is_ascii_alphanumeric() && !b"+/-_".contains(b))
        .filter(|v| v.len() >= 7)
    {
        if let Ok(decoded) = STANDARD_NO_PAD
            .decode(token)
            .or_else(|_| URL_SAFE_NO_PAD.decode(token))
        {
            if std::str::from_utf8(&decoded).is_ok() {
                check(&decoded).map_err(|reason| format!("Base64 payload: {reason}"))?
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn scan_variants() {
        let digest = sha256::hex(b"sample");
        let spaced = sha256::hex(b"sam ple");
        let denied = [(6, digest.as_str()), (7, spaced.as_str())];
        for v in [
            "Sample",
            "Sa-m_p Le",
            "sam_ple",
            "sam-ple",
            "sam ple",
            "sam.ple",
            "dir/sam-ple.txt",
            "prefixSampleSuffix",
            "sa\nmple",
            "dir/samPle.txt",
            "U2FtcGxl",
            "a\0b",
        ] {
            assert!(scan(v.as_bytes(), &denied).is_err(), "{v}");
        }
        for text in ["example", "resam ple", "sam pledge", "resam pledge"] {
            assert!(scan(text.as_bytes(), &denied).is_ok());
        }
    }

    #[test]
    fn ordinary_prose_does_not_join_partial_words() {
        for phrase in [
            concat!("rehash ", "bidding"),
            concat!("Hash ", "Bidirectional map"),
            "gw payload",
            "code artifact",
            "gw pay",
            "GW.Pay",
            concat!("rehash-", "bidding"),
            concat!("hash-", "bidding"),
            concat!("docs/", ".localized"),
        ] {
            assert!(scan(phrase.as_bytes(), DENIED).is_ok());
        }
    }

    #[test]
    fn folded_fields_and_paths() {
        // Build inputs at runtime so this source is itself scannable.
        for (left, right) in ["Client", "Orca", "Hash"]
            .into_iter()
            .zip(["Info", "Session", "Bid"])
        {
            for sep in ["", "_", "-", " ", ".", "\n"] {
                let term = format!("{left}{sep}{right}");
                for input in [
                    format!("dir/{term}.txt"),
                    format!("author <{term}@example.org>"),
                    STANDARD_NO_PAD.encode(&term),
                    term.to_ascii_lowercase(),
                ] {
                    assert!(scan(input.as_bytes(), DENIED).is_err());
                }
            }
            let term = format!("{left}{right}");
            assert!(scan(format!("prefix{term}Suffix").as_bytes(), DENIED).is_err());
            let letters = term.as_bytes().chunks(1).collect::<Vec<_>>().join(&b'.');
            assert!(scan(&letters, DENIED).is_err());
        }
        for sep in ["/.", " ."] {
            let path = format!("docs{sep}local");
            assert!(scan(path.as_bytes(), DENIED).is_err());
        }
    }
}
