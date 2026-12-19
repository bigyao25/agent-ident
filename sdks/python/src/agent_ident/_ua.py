"""User-Agent tokenisation, comment attachment and product tokens."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UAToken:
    text: str
    comment: str | None


@dataclass(frozen=True)
class ParsedUA:
    raw: str
    tokens: tuple[UAToken, ...]


def parse_user_agent(ua: str) -> ParsedUA | None:
    """Parse a validated User-Agent string.

    Returns ``None`` when the string is unparsable (an unbalanced comment or
    a stray closing parenthesis at depth zero).
    """
    tokens: list[list[str | None]] = []
    last_kind: str | None = None
    index = 0
    length = len(ua)
    while index < length:
        char = ua[index]
        if char == " ":
            index += 1
            continue
        if char == "(":
            depth = 1
            cursor = index + 1
            start = cursor
            while cursor < length and depth > 0:
                current = ua[cursor]
                if current == "(":
                    depth += 1
                elif current == ")":
                    depth -= 1
                    if depth == 0:
                        break
                cursor += 1
            if depth != 0:
                return None
            comment = ua[start:cursor]
            if last_kind == "token" and tokens and tokens[-1][1] is None:
                tokens[-1][1] = comment
            last_kind = "comment"
            index = cursor + 1
            continue
        if char == ")":
            return None
        cursor = index
        while cursor < length and ua[cursor] not in " ()":
            cursor += 1
        tokens.append([ua[index:cursor], None])
        last_kind = "token"
        index = cursor
    return ParsedUA(
        raw=ua,
        tokens=tuple(UAToken(text=text or "", comment=comment) for text, comment in tokens),
    )


def split_product(token: str) -> tuple[str, str] | None:
    """Split a product token into ``(name, suffix)``, or return ``None``."""
    slash = token.find("/")
    if slash <= 0 or slash == len(token) - 1:
        return None
    return token[:slash], token[slash + 1 :]


def next_token(parsed: ParsedUA, token_index: int) -> str | None:
    """Return the next token for a product token per matching.md section 3.4."""
    following = token_index + 1
    if following >= len(parsed.tokens):
        return None
    text = parsed.tokens[following].text
    if "/" in text:
        return None
    return text
