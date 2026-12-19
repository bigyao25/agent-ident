#[derive(Default)]
pub(crate) struct Token<'a> {
    pub text: &'a str,
    pub comment: Option<&'a str>,
}
pub(crate) fn parse(s: &str) -> Option<Vec<Token<'_>>> {
    let mut out: Vec<Token<'_>> = Vec::new();
    let mut depth = 0;
    let mut start = 0;
    for (i, b) in s.bytes().enumerate() {
        if depth == 0 && matches!(b, b' ' | b'(' | b')') {
            if start < i {
                out.push(Token {
                    text: &s[start..i],
                    comment: None,
                })
            }
            start = i + 1;
        }
        match b {
            b'(' => depth += 1,
            b')' if depth == 0 => return None,
            b')' => {
                depth -= 1;
                if depth == 0 {
                    if let Some(t) = out.last_mut() {
                        t.comment.get_or_insert(s[start..i].trim());
                    }
                    start = i + 1;
                }
            }
            _ => (),
        }
    }
    if depth != 0 {
        return None;
    }
    if start < s.len() {
        out.push(Token {
            text: &s[start..],
            comment: None,
        })
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::parse;
    #[test]
    fn attachment_and_nesting() {
        let tokens = parse("(orphan) A/1(a(b)c) (second)B/2 3").unwrap_or_default();
        assert_eq!(tokens.len(), 3);
        assert_eq!(tokens[0].comment, Some("a(b)c"));
        assert_eq!(tokens[1].text, "B/2");
        assert!(parse("A/1 (x))").is_none());
        assert!(parse("A/1 ((x)").is_none());
    }
}
