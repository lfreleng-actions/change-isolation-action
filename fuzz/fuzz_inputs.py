# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 The Linux Foundation

"""Fuzz changed-file parsing and isolation classification."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import change_isolation as ci  # noqa: E402
import gitignore_matcher  # noqa: E402

SEEDS = (
    b"INFO.yaml\nREADME.md\n\0/INFO.yaml",
    b" .github/ci.yml \n\n src/app.py \0.github/**\n!.github/ci.yml",
    b"INFO.yaml\nbad\tpath\n\0*",
    b"README.md\nREADME.md\n\0[",
    b"README.md\0!",
)
MAX_INPUT_SIZE = 2048
MAX_WILDCARDS_PER_PATTERN = 2
MAX_PATTERN_LENGTH = 128
MAX_PATTERN_SEGMENTS = 8
MAX_PATH_LENGTH = 128
MAX_PATH_SEGMENTS = 8
_CONTROL_CHARACTERS = tuple(map(chr, [*range(32), 127, *range(128, 160)]))


def _limit_pattern(pattern: str) -> str:
    segments = pattern[:MAX_PATTERN_LENGTH].split("/")[:MAX_PATTERN_SEGMENTS]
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
    return "/".join(segments)


def _limit_path(path: str) -> str:
    return "/".join(path[:MAX_PATH_LENGTH].split("/")[:MAX_PATH_SEGMENTS])


def _has_control(value: str) -> bool:
    return any(character in value for character in _CONTROL_CHARACTERS)


def _assert_patterns(raw: str, actual: list[str]) -> None:
    expected = [line.strip() for line in raw.splitlines() if line.strip()]
    assert type(actual) is list
    assert actual == expected


def _assert_parse_observation(
    raw: str, refused: bool, actual: list[str] | None
) -> None:
    expected = [line.strip() for line in raw.split("\n") if line.strip()]
    must_refuse = any(_has_control(entry) for entry in expected)
    assert type(refused) is bool
    assert refused is must_refuse
    if refused:
        assert actual is None
        return
    assert actual is not None
    assert type(actual) is list
    assert actual == expected
    assert all(entry and entry == entry.strip() for entry in actual)
    assert all(not _has_control(entry) for entry in actual)


def _check_parse_changed_files(raw: str) -> None:
    try:
        parsed = ci.parse_changed_files(raw)
    except ci.IsolationError:
        _assert_parse_observation(raw, True, None)
    else:
        _assert_parse_observation(raw, False, parsed)


def _assert_build_spec_outcome(
    rejected: bool,
    spec: gitignore_matcher.GitIgnoreMatcher | None,
    error: ci.IsolationError | None,
) -> None:
    assert type(rejected) is bool
    if rejected:
        assert spec is None
        assert type(error) is ci.IsolationError
        assert type(error.__cause__) is gitignore_matcher.PatternError
    else:
        assert error is None
        assert type(spec) is gitignore_matcher.GitIgnoreMatcher


def _assert_classification(
    changed: list[str], matches: list[bool], result: ci.Result
) -> None:
    assert type(result) is ci.Result
    assert type(result.triggered) is bool
    assert type(result.isolated) is bool
    assert type(result.changed) is list
    assert type(result.matched) is list
    assert type(result.violating) is list
    expected_matched = [
        path for path, matched in zip(changed, matches, strict=True) if matched
    ]
    expected_violating = [
        path for path, matched in zip(changed, matches, strict=True) if not matched
    ]
    triggered = bool(expected_matched)
    isolated = not triggered or not expected_violating
    assert result.changed == changed
    assert result.matched == expected_matched
    assert result.violating == (expected_violating if triggered else [])
    assert result.triggered is triggered
    assert result.isolated is isolated


def check_input(data: bytes) -> None:
    data = data[:MAX_INPUT_SIZE]
    raw_input = data.decode("utf-8", errors="surrogateescape")
    _check_parse_changed_files(raw_input)

    changed_bytes, _, pattern_bytes = data.partition(b"\0")
    changed_raw = changed_bytes.decode("utf-8", errors="surrogateescape")
    pattern_raw = pattern_bytes.decode("utf-8", errors="surrogateescape")

    patterns = ci.parse_patterns(pattern_raw)
    _assert_patterns(pattern_raw, patterns)

    try:
        parsed = ci.parse_changed_files(changed_raw)
    except ci.IsolationError:
        _assert_parse_observation(changed_raw, True, None)
        return
    _assert_parse_observation(changed_raw, False, parsed)

    bounded_patterns = [_limit_pattern(pattern) for pattern in patterns[:3]]
    error: ci.IsolationError | None = None
    try:
        spec = ci.build_spec(bounded_patterns)
    except ci.IsolationError as exc:
        error = exc
        spec = None

    try:
        gitignore_matcher.GitIgnoreMatcher.from_lines(bounded_patterns)
    except gitignore_matcher.PatternError:
        rejected = True
    else:
        rejected = False
    _assert_build_spec_outcome(rejected, spec, error)
    if rejected:
        return
    assert spec is not None

    changed = [_limit_path(path) for path in parsed[:8]]
    snapshot = list(changed)
    matches = [spec.match_file(path) for path in snapshot]
    assert all(type(value) is bool for value in matches)
    result = ci.classify(list(changed), spec)
    _assert_classification(snapshot, matches, result)


def main() -> None:
    import atheris  # pyright: ignore[reportMissingImports]

    atheris.instrument_all()
    has_file_input = any(
        Path(argument).is_file()
        for argument in sys.argv[1:]
        if not argument.startswith("-")
    )
    with tempfile.TemporaryDirectory(prefix="fuzz-inputs-") as directory:
        args = list(sys.argv)
        if not has_file_input:
            for index, seed in enumerate(SEEDS):
                (Path(directory) / f"seed-{index}").write_bytes(seed)
            args.append(directory)
        atheris.Setup(args, check_input)
        atheris.Fuzz()


if __name__ == "__main__":
    main()
