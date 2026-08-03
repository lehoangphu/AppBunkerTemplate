"""HERE flexible polyline codec.

HERE returns route geometry in its own *flexible polyline* format, which is **not** the Google
encoded-polyline algorithm — it carries a version byte and a header describing the coordinate
precision and an optional third dimension, and it uses a different base-64 alphabet. Decoding it
with a Google decoder yields plausible-looking but wrong coordinates, so this module exists.

Both directions are implemented. Decoding is what the app needs at runtime; encoding is what lets
:mod:`legalrally.demo` build a canned route that is byte-for-byte the same shape as a live one, so
the whole game loop can be exercised without an API key.

Reference: https://github.com/heremaps/flexible-polyline
"""

from __future__ import annotations

from typing import Iterable, Iterator, Sequence

FORMAT_VERSION = 1

_ENCODING_TABLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"

# Indexed by ord(char) - 45, so '-' is index 0 and 'z' is index 77. -1 marks a character that has no
# meaning in the alphabet.
_DECODING_TABLE = (
    62, -1, -1, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, -1, -1, -1, -1, -1, -1, -1,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, -1, -1, -1, -1, 63, -1, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
    36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51,
)


class PolylineError(ValueError):
    """The encoded string is not a valid flexible polyline."""


def _decode_unsigned(encoded: str) -> Iterator[int]:
    """Yield the varint-encoded unsigned values packed into ``encoded``."""
    result = 0
    shift = 0
    for char in encoded:
        index = ord(char) - 45
        value = _DECODING_TABLE[index] if 0 <= index < len(_DECODING_TABLE) else -1
        if value < 0:
            raise PolylineError(f"invalid character {char!r} in polyline")
        result |= (value & 0x1F) << shift
        if value & 0x20:
            shift += 5
        else:
            yield result
            result = 0
            shift = 0
    if shift:
        raise PolylineError("polyline ended mid-value")


def _to_signed(value: int) -> int:
    """Undo the zig-zag encoding that maps signed deltas onto unsigned varints."""
    if value & 1:
        value = ~value
    return value >> 1


def decode(encoded: str) -> list[tuple[float, float]]:
    """Decode a flexible polyline into ``[(lat, lng), ...]``.

    Any third dimension (elevation, level, …) present in the encoding is consumed and discarded —
    the game only ever works in two dimensions.
    """
    if not encoded:
        return []

    values = _decode_unsigned(encoded)
    try:
        version = next(values)
    except StopIteration:  # pragma: no cover — an empty string is handled above
        raise PolylineError("polyline is empty") from None
    if version != FORMAT_VERSION:
        raise PolylineError(f"unsupported polyline version {version}")

    try:
        header = next(values)
    except StopIteration:
        raise PolylineError("polyline has no header") from None

    precision = header & 15
    third_dim = (header >> 4) & 7
    factor = float(10**precision)

    points: list[tuple[float, float]] = []
    last_lat = 0
    last_lng = 0
    while True:
        try:
            lat_delta = next(values)
        except StopIteration:
            break
        try:
            lng_delta = next(values)
        except StopIteration:
            raise PolylineError("polyline ended mid-coordinate") from None
        last_lat += _to_signed(lat_delta)
        last_lng += _to_signed(lng_delta)
        if third_dim:
            try:
                next(values)
            except StopIteration:
                raise PolylineError("polyline ended mid-coordinate") from None
        points.append((last_lat / factor, last_lng / factor))
    return points


def _encode_unsigned(value: int, out: list[str]) -> None:
    while value > 0x1F:
        out.append(_ENCODING_TABLE[(value & 0x1F) | 0x20])
        value >>= 5
    out.append(_ENCODING_TABLE[value])


def _encode_signed(value: int, out: list[str]) -> None:
    encoded = value << 1
    if value < 0:
        encoded = ~encoded
    _encode_unsigned(encoded, out)


def encode(points: Iterable[Sequence[float]], precision: int = 5) -> str:
    """Encode ``[(lat, lng), ...]`` as a flexible polyline. Used to build demo fixtures."""
    if not 0 <= precision <= 15:
        raise PolylineError("precision must be between 0 and 15")

    out: list[str] = []
    _encode_unsigned(FORMAT_VERSION, out)
    _encode_unsigned(precision, out)  # third dimension absent, so the header is just the precision

    factor = 10**precision
    last_lat = 0
    last_lng = 0
    for point in points:
        lat = int(round(point[0] * factor))
        lng = int(round(point[1] * factor))
        _encode_signed(lat - last_lat, out)
        _encode_signed(lng - last_lng, out)
        last_lat = lat
        last_lng = lng
    return "".join(out)
