# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 The Linux Foundation

"""Replay fuzz corpus seeds and verify each harness oracle rejects errors."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fuzz import fuzz_escaping, fuzz_inputs, fuzz_matcher


@pytest.mark.parametrize("seed", fuzz_matcher.SEEDS)
def test_matcher_seed(seed: bytes) -> None:
    fuzz_matcher.check_input(seed)


@pytest.mark.parametrize("seed", fuzz_inputs.SEEDS)
def test_inputs_seed(seed: bytes) -> None:
    fuzz_inputs.check_input(seed)


@pytest.mark.parametrize("seed", fuzz_escaping.SEEDS)
def test_escaping_seed(seed: bytes) -> None:
    fuzz_escaping.check_input(seed)


def test_harnesses_bound_repeated_wildcards() -> None:
    pattern = "*a" * 24 + "b"
    assert fuzz_matcher._bounded_patterns(pattern.encode())[0] == "*"  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    fuzz_matcher.check_input(pattern.encode() + b"\0" + b"a" * 128)
    assert fuzz_inputs._limit_pattern(pattern) == "*"  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    fuzz_inputs.check_input(b"a" * 128 + b"\0" + pattern.encode())

    components = "/".join(["*a*a"] * 15 + ["b"])
    bounded = fuzz_matcher._bounded_patterns(components.encode())[0]  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    assert sum(segment.count("*") for segment in bounded.split("/")) <= (
        fuzz_matcher.MAX_WILDCARDS_PER_PATTERN
    )
    adversarial_path = "/".join(["a" * 15] * 15 + ["a"])
    fuzz_matcher.check_input(components.encode() + b"\0" + adversarial_path.encode())
    bounded = fuzz_inputs._limit_pattern(components)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    assert sum(segment.count("*") for segment in bounded.split("/")) <= (
        fuzz_inputs.MAX_WILDCARDS_PER_PATTERN
    )
    fuzz_inputs.check_input(b"a" * 128 + b"\0" + components.encode())


def test_matcher_bounds_combined_pattern_and_path_cost() -> None:
    pattern = b"*a*a*a/*a*a*ab"
    path = b"a" * 126 + b"/" + b"a" * 126

    bounded_pattern = fuzz_matcher._bounded_patterns(pattern)[0]  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    bounded_path = fuzz_matcher._bounded_paths(path)[0]  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    assert bounded_pattern.count("*") <= fuzz_matcher.MAX_WILDCARDS_PER_PATTERN
    assert len(bounded_path) <= fuzz_matcher.MAX_PATH_LENGTH
    assert len(bounded_path.split("/")) <= fuzz_matcher.MAX_PATH_SEGMENTS
    fuzz_matcher.check_input(pattern + b"\0" + path)

    bounded_pattern = fuzz_inputs._limit_pattern(pattern.decode())  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    bounded_path = fuzz_inputs._limit_path(path.decode())  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    assert bounded_pattern.count("*") <= fuzz_inputs.MAX_WILDCARDS_PER_PATTERN
    assert len(bounded_path) <= fuzz_inputs.MAX_PATH_LENGTH
    assert len(bounded_path.split("/")) <= fuzz_inputs.MAX_PATH_SEGMENTS
    fuzz_inputs.check_input(path + b"\0" + pattern)


def test_matcher_oracles_reject_wrong_results() -> None:
    with pytest.raises(AssertionError):
        fuzz_matcher._assert_compile_classification("", False, False)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_matcher._assert_compile_classification("", False, True)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_matcher._assert_compile_classification("# comment", False, True)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_matcher._assert_rejections_match(True, False)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_matcher._assert_match_results([True], [False])  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.


def test_input_oracles_reject_wrong_results() -> None:
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_patterns("a\n", ["b"])  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_parse_observation("safe\n", False, ["wrong"])  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_parse_observation("bad\tpath", False, ["bad\tpath"])  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_parse_observation("safe\0pattern", False, ["safe"])  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_build_spec_outcome(  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
            True,
            fuzz_inputs.gitignore_matcher.GitIgnoreMatcher.from_lines(["safe"]),
            None,
        )

    changed = ["in-scope", "out-of-scope"]
    expected = fuzz_inputs.ci.Result(
        triggered=True,
        isolated=False,
        changed=changed,
        matched=["in-scope"],
        violating=["out-of-scope"],
    )
    wrong = replace(expected, isolated=True)
    with pytest.raises(AssertionError):
        fuzz_inputs._assert_classification(changed, [True, False], wrong)  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.


def test_escaping_oracles_reject_wrong_results() -> None:
    with pytest.raises(AssertionError):
        fuzz_escaping._assert_data_escape("line\nbreak", "line\nbreak")  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_escaping._assert_property_escape("a:b", "a:b")  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_escaping._assert_table_cell("left|right")  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
    with pytest.raises(AssertionError):
        fuzz_escaping._assert_code_span("`", "`` `x` ``")  # pyright: ignore[reportPrivateUsage]  # Intentional white-box test.
