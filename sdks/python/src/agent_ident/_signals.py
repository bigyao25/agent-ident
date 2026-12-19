"""Header extraction and validated signals."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

HeadersInput = Iterable[tuple[str | bytes, str | bytes]] | Mapping[str | bytes, str | bytes]

# Canonical order: header name, signal key, byte limit.
SIGNAL_SPECS: tuple[tuple[str, str, int], ...] = (
    ("user-agent", "user_agent", 512),
    ("originator", "originator", 128),
    ("x-app", "x_app", 128),
    ("x-stainless-lang", "stainless_lang", 128),
    ("x-stainless-package-version", "stainless_package_version", 128),
    ("x-stainless-os", "stainless_os", 128),
    ("x-stainless-arch", "stainless_arch", 128),
    ("x-stainless-runtime", "stainless_runtime", 128),
    ("x-stainless-runtime-version", "stainless_runtime_version", 128),
)

_HEADER_TO_INDEX: dict[bytes, int] = {
    header.encode("ascii"): index for index, (header, _key, _limit) in enumerate(SIGNAL_SPECS)
}
_KEY_TO_INDEX: dict[str, int] = {
    key: index for index, (_header, key, _limit) in enumerate(SIGNAL_SPECS)
}
_HEADER_NAMES: tuple[str, ...] = tuple(header for header, _key, _limit in SIGNAL_SPECS)


@dataclass(frozen=True)
class Signals:
    """Validated, trimmed signal values in canonical order."""

    _values: tuple[str | None, ...]

    @classmethod
    def from_headers(cls, headers: HeadersInput) -> Signals:
        counts = [0] * len(SIGNAL_SPECS)
        raws: list[bytes | None] = [None] * len(SIGNAL_SPECS)
        invalid_raw = [False] * len(SIGNAL_SPECS)

        pairs: Iterable[object]
        pairs = headers.items() if isinstance(headers, Mapping) else headers

        for pair in pairs:
            try:
                name, value = pair
            except (TypeError, ValueError) as exc:
                raise TypeError("each header must be a (name, value) pair") from exc
            if not isinstance(name, (str, bytes)):
                raise TypeError("header name must be str or bytes")
            if not isinstance(value, (str, bytes)):
                raise TypeError("header value must be str or bytes")
            encoded_name = _encode_name(name)
            if encoded_name is None:
                continue
            index = _HEADER_TO_INDEX.get(encoded_name)
            if index is None:
                continue
            counts[index] += 1
            raw = _encode_value(value)
            if raw is None:
                invalid_raw[index] = True
            else:
                raws[index] = raw

        values: list[str | None] = []
        for index, (_header, _key, limit) in enumerate(SIGNAL_SPECS):
            if counts[index] != 1 or invalid_raw[index]:
                values.append(None)
                continue
            raw = raws[index]
            if raw is None or len(raw) > limit:
                values.append(None)
                continue
            if any(byte < 0x20 or byte > 0x7E for byte in raw):
                values.append(None)
                continue
            trimmed = raw.strip(b" ")
            if not trimmed:
                values.append(None)
                continue
            values.append(trimmed.decode("ascii"))
        return cls(tuple(values))

    def get(self, header: str) -> str | None:
        """Return a signal by header name (ASCII case-insensitive)."""
        if not isinstance(header, str):
            return None
        try:
            encoded = header.encode("ascii").lower()
        except UnicodeEncodeError:
            return None
        index = _HEADER_TO_INDEX.get(encoded)
        if index is None:
            return None
        return self._values[index]

    def items(self) -> list[tuple[str, str]]:
        """Return present signals as ``(lowercase_header_name, value)`` pairs in canonical order."""
        result: list[tuple[str, str]] = []
        for index, value in enumerate(self._values):
            if value is not None:
                result.append((_HEADER_NAMES[index], value))
        return result

    def _get(self, signal_key: str) -> str | None:
        index = _KEY_TO_INDEX.get(signal_key)
        if index is None:
            return None
        return self._values[index]

    def _as_signal_dict(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for index, (_header, key, _limit) in enumerate(SIGNAL_SPECS):
            value = self._values[index]
            if value is not None:
                result[key] = value
        return result


def _encode_name(name: str | bytes) -> bytes | None:
    if isinstance(name, bytes):
        return name.lower()
    try:
        encoded = name.encode("latin-1")
    except UnicodeEncodeError:
        return None
    # ASCII case-insensitive comparison; bytes.lower() only folds ASCII.
    return encoded.lower()


def _encode_value(value: str | bytes) -> bytes | None:
    if isinstance(value, bytes):
        return value
    try:
        return value.encode("latin-1")
    except UnicodeEncodeError:
        return None
