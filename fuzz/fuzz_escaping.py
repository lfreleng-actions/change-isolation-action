# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 The Linux Foundation

"""Fuzz the pure workflow-command and Markdown escaping helpers."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import change_isolation as ci  # noqa: E402

SEEDS = (
    b"plain text",
    b"%0A\r\n::error,file=a:b,c=d::payload",
    b"| `tick` ``ticks`` |",
    b"\x00\x01\x1f\x7f\x80\x9f",
)
MAX_INPUT_SIZE = 2048


def _unescape_data(value: str) -> str:
    for escaped, original in (
        ("%0A", "\n"),
        ("%0D", "\r"),
        ("%25", "%"),
    ):
        value = value.replace(escaped, original)
    return value


def _unescape_property(value: str) -> str:
    for escaped, original in (
        ("%2C", ","),
        ("%3A", ":"),
        ("%0A", "\n"),
        ("%0D", "\r"),
        ("%25", "%"),
    ):
        value = value.replace(escaped, original)
    return value


def _assert_data_escape(value: str, escaped: str) -> None:
    assert "\r" not in escaped
    assert "\n" not in escaped
    assert _unescape_data(escaped) == value


def _assert_property_escape(value: str, escaped: str) -> None:
    assert all(character not in escaped for character in "\r\n:,")
    assert _unescape_property(escaped) == value


def _assert_table_cell(escaped: str) -> None:
    for index, character in enumerate(escaped):
        if character == "|":
            assert index > 0 and escaped[index - 1] == "\\"


def _longest_backtick_run(value: str) -> int:
    longest = 0
    current = 0
    for character in value:
        if character == "`":
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def _assert_code_span(value: str, span: str) -> None:
    fence_length = _longest_backtick_run(value) + 1
    fence = "`" * fence_length
    padding = " " if value.startswith("`") or value.endswith("`") else ""
    assert len(fence) > _longest_backtick_run(value)
    assert span.startswith(fence)
    assert span.endswith(fence)
    assert span[fence_length:-fence_length] == padding + value + padding


def check_input(data: bytes) -> None:
    value = data[:MAX_INPUT_SIZE].decode("utf-8", errors="surrogateescape")
    _assert_data_escape(value, ci._escape_data(value))
    _assert_property_escape(value, ci._escape_property(value))
    _assert_table_cell(ci._escape_table_cell(value))
    _assert_code_span(value, ci._code_span(value))


def main() -> None:
    import atheris  # pyright: ignore[reportMissingImports]

    atheris.instrument_all()
    has_file_input = any(
        Path(argument).is_file()
        for argument in sys.argv[1:]
        if not argument.startswith("-")
    )
    with tempfile.TemporaryDirectory(prefix="fuzz-escaping-") as directory:
        args = list(sys.argv)
        if not has_file_input:
            for index, seed in enumerate(SEEDS):
                (Path(directory) / f"seed-{index}").write_bytes(seed)
            args.append(directory)
        atheris.Setup(args, check_input)
        atheris.Fuzz()


if __name__ == "__main__":
    main()
