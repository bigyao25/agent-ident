fn identifiers(s: &str) -> bool {
    s.split('.')
        .all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-'))
}
pub(crate) fn normalize(raw: &str) -> Option<&str> {
    let version = match raw.split_once('+') {
        Some((s, b)) if identifiers(b) => s,
        Some(_) => return None,
        None => raw,
    };
    if version.len() > 32 {
        return None;
    }
    let core = match version.split_once('-') {
        Some((s, p)) if identifiers(p) => s,
        Some(_) => return None,
        None => version,
    };
    core.split('.')
        .enumerate()
        .all(|(i, s)| i < 4 && (1..=9).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_digit()))
        .then_some(version)
}

#[cfg(test)]
mod tests {
    use super::normalize;
    #[test]
    fn grammar() {
        for v in [
            "1.",
            "v1",
            "1.2.3.4.5",
            "1234567890",
            "1-",
            "1+x..y",
            "1-α",
            "1+",
            "1+abc+def",
            "1-rc_1",
        ] {
            assert_eq!(normalize(v), None, "{v}");
        }
        assert_eq!(normalize("001.2.3.4-rc.0+a.b-c"), Some("001.2.3.4-rc.0"));
    }
}
