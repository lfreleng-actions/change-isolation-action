# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 The Linux Foundation

"""Fuzz the documented gitignore matcher contract against pathspec."""

from __future__ import annotations

import sys
import tempfile
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pathspec import PathSpec

import change_isolation as ci  # noqa: E402
import gitignore_matcher  # noqa: E402

SEEDS = (
    b"**/a\n!src/**\n\n# comment\0src/a\n./src/a\n/a\n",
    b"src/\n**/b\n\\#x\0src/file.py\nx/b\n#x\n",
    b"!\0anything\n",
    b"**/**/**/**/a\0a/a/a/a/a\n",
)
MAX_INPUT_SIZE = 2048
MAX_WILDCARDS_PER_PATTERN = 2
MAX_PATH_LENGTH = 128
MAX_PATH_SEGMENTS = 8


def _bounded_patterns(raw: bytes) -> list[str]:
    text = raw[:MAX_INPUT_SIZE].decode("utf-8", errors="surrogateescape")
    lines: list[str] = []
    for line in text.split("\n")[:3]:
        line = line[:MAX_PATH_LENGTH]
        segments = line.split("/")
        if len(segments) > MAX_PATH_SEGMENTS:
            segments = segments[:MAX_PATH_SEGMENTS]
        double_stars = 0
        for index, segment in enumerate(segments):
            if segment == "**":
                double_stars += 1
                if double_stars > 3:
                    segments[index] = "*"
        for index, segment in enumerate(segments):
            if segment.count("*") > 2:
                segments[index] = "*"
        wildcards = 0
        for index, segment in enumerate(segments):
            count = segment.count("*")
            if wildcards + count > MAX_WILDCARDS_PER_PATTERN:
                segments[index] = "x"
            else:
                wildcards += count
        lines.append("/".join(segments))
    return lines


def _bounded_paths(raw: bytes) -> list[str]:
    text = raw[:MAX_INPUT_SIZE].decode("utf-8", errors="surrogateescape")
    paths = []
    for path in text.split("\n")[:3]:
        segments = path[:MAX_PATH_LENGTH].split("/")[:MAX_PATH_SEGMENTS]
        paths.append("/".join(segments))
    return paths


def _ignored_line(line: str) -> bool:
    text = line if line.endswith("\\ ") else line.rstrip()
    return not text or text.startswith("#")


def _assert_compile_classification(line: str, ignored: bool, rejected: bool) -> None:
    assert type(ignored) is bool
    assert type(rejected) is bool
    expected_ignored = _ignored_line(line)
    assert ignored is expected_ignored
    assert not (expected_ignored and rejected)


def _assert_rejections_match(expected: bool, actual: bool) -> None:
    assert type(expected) is bool
    assert type(actual) is bool
    assert actual is expected


def _assert_match_results(expected: list[bool], actual: list[bool]) -> None:
    assert type(expected) is list
    assert type(actual) is list
    assert all(type(value) is bool for value in expected)
    assert all(type(value) is bool for value in actual)
    assert actual == expected


def check_input(data: bytes) -> None:
    data = data[:MAX_INPUT_SIZE]
    pattern_bytes, _, path_bytes = data.partition(b"\0")
    patterns = _bounded_patterns(pattern_bytes)
    paths = _bounded_paths(path_bytes)

    for pattern in patterns:
        try:
            compiled = gitignore_matcher.compile_pattern(pattern)
        except gitignore_matcher.PatternError:
            _assert_compile_classification(pattern, False, True)
        else:
            _assert_compile_classification(pattern, compiled is None, False)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            reference = PathSpec.from_lines("gitignore", patterns)
        except Exception:
            reference = None

    try:
        matcher = ci.GitIgnoreMatcher.from_lines(patterns)
    except ci.PatternError:
        matcher = None

    _assert_rejections_match(reference is None, matcher is None)
    if reference is None or matcher is None:
        return

    expected = [reference.match_file(path) for path in paths]
    actual = [matcher.match_file(path) for path in paths]
    _assert_match_results(expected, actual)
    for path, result in zip(paths, actual, strict=True):
        assert type(result) is bool
        if not path.startswith(("/", "./")):
            assert matcher.match_file("/" + path) is result
            assert matcher.match_file("./" + path) is result


def main() -> None:
    import atheris  # pyright: ignore[reportMissingImports]

    atheris.instrument_all()
    has_file_input = any(
        Path(argument).is_file()
        for argument in sys.argv[1:]
        if not argument.startswith("-")
    )
    with tempfile.TemporaryDirectory(prefix="fuzz-matcher-") as directory:
        args = list(sys.argv)
        if not has_file_input:
            for index, seed in enumerate(SEEDS):
                (Path(directory) / f"seed-{index}").write_bytes(seed)
            args.append(directory)
        atheris.Setup(args, check_input)
        atheris.Fuzz()


if __name__ == "__main__":
    main()
