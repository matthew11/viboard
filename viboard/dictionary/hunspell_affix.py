"""Language-independent Hunspell affix expansion.

The expander understands the standard dictionary/affix subset used for
inflection: PFX/SFX rules, character conditions, flag aliases (AF),
continuation flag chains and prefix/suffix cross products.  Compound rules
and alternative flag encodings are intentionally left to the base dictionary
parser for now: unsupported files raise ``UnsupportedAffixError`` so callers
can fall back safely instead of caching an incorrect word list.
"""

from __future__ import annotations

import codecs
import heapq
import re
import unicodedata
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Any

from .morphology import (
    ACCEPT_ALL_TARGET,
    ExpansionBudget,
    ExpansionTarget,
)

Flag = int
Flags = tuple[Flag, ...]
WordNormalizer = Callable[[str], str | None]
ProgressCallback = Callable[[dict[str, Any]], None]


class UnsupportedAffixError(ValueError):
    """Raised when an affix file uses an unsupported feature."""


class AffixLimitExceeded(RuntimeError):
    """Raised when expansion exceeds a configured safety limit."""


DEFAULT_MAX_DEPTH = 6
DEFAULT_MAX_FORMS_PER_STEM = 2048
DEFAULT_MAX_TOTAL_WORDS = 2_000_000
DEFAULT_MAX_WORD_LENGTH = 64
DEFAULT_FORM_OPTIONS = {
    "prefixes": True,
    "suffixes": True,
    "suffix_chains": True,
    "cross_product": True,
}

_AF_LINE = re.compile(rb"^(.*?)\s+#\s*(\d+)\s*$")


def _codec_name(setting: str) -> str:
    normalized = setting.strip().lower().replace("_", "-")
    if normalized in {"utf-8", "utf8"}:
        return "utf-8"
    if normalized.startswith("iso8859-"):
        normalized = "iso-8859-" + normalized[len("iso8859-") :]
    try:
        codecs.lookup(normalized)
    except LookupError as exc:
        raise UnsupportedAffixError(
            f"unsupported affix encoding: {setting}"
        ) from exc
    return normalized


def _decode(raw: bytes, encoding: str) -> str:
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError as exc:
        raise UnsupportedAffixError(
            "affix data could not be decoded"
        ) from exc


def _dedupe_flags(raw_flags: Sequence[int] | bytes) -> Flags:
    return tuple(dict.fromkeys(raw_flags))


def _sanitize_character_classes(pattern: str) -> str:
    result = []
    index = 0
    inside_class = False
    while index < len(pattern):
        char = pattern[index]
        if char == "[" and not inside_class:
            inside_class = True
            result.append(char)
        elif char == "]" and inside_class:
            inside_class = False
            result.append(char)
        elif char == "-" and inside_class:
            previous = pattern[index - 1] if index > 0 else ""
            following = pattern[index + 1] if index + 1 < len(pattern) else ""
            if (
                previous
                and following
                and following != "]"
                and ord(previous) > ord(following)
            ):
                result.append("\\-")
            else:
                result.append(char)
        else:
            result.append(char)
        index += 1
    return "".join(result)


class _Condition:
    __slots__ = ("text", "regex")

    def __init__(self, condition: str, suffix: bool) -> None:
        self.text: str = condition
        if suffix:
            pattern = f"(?:{condition})$"
        else:
            pattern = f"^(?:{condition})"
        self.regex: re.Pattern[str]
        try:
            self.regex = re.compile(pattern)
        except re.error:
            sanitized = _sanitize_character_classes(condition)
            if sanitized == condition:
                raise
            if suffix:
                pattern = f"(?:{sanitized})$"
            else:
                pattern = f"^(?:{sanitized})"
            self.regex = re.compile(pattern)

    def search(self, word: str) -> re.Match[str] | None:
        return self.regex.search(word)

    def match(self, word: str) -> re.Match[str] | None:
        return self.regex.match(word)


def _compile_condition(condition: str, suffix: bool) -> _Condition:
    return _Condition(condition, suffix)


class _Rule:
    __slots__ = ("strip", "add", "condition", "continuation")

    def __init__(
        self,
        strip: str,
        add: str,
        condition: _Condition,
        continuation: Flags,
    ) -> None:
        self.strip: str = strip
        self.add: str = add
        self.condition: _Condition = condition
        self.continuation: Flags = continuation


def _normalize_candidate(
    candidate: str,
    normalize_word: WordNormalizer | None,
) -> str | None:
    if normalize_word is None:
        return candidate
    return normalize_word(candidate)


def _condition_matches(
    rule: _Rule,
    word: str,
    cache: dict[_Condition, bool],
    *,
    prefix: bool,
) -> bool:
    matched = cache.get(rule.condition)
    if matched is None:
        if prefix:
            matched = rule.condition.match(word) is not None
        else:
            matched = rule.condition.search(word) is not None
        cache[rule.condition] = matched
    return matched


def _suffix_boundaries_allow(
    normalized: str,
    start_chars: Collection[str] | None,
    end_chars: Collection[str] | None,
    prefix_cross: bool,
    result_prefix: str | None,
) -> bool:
    if end_chars is not None and normalized[-1] not in end_chars:
        return False
    if (
        start_chars is not None
        and not prefix_cross
        and normalized[0] not in start_chars
    ):
        return False
    if result_prefix is not None and not normalized.startswith(result_prefix):
        return False
    return True


def _prefix_result_allowed(
    normalized: str,
    start_chars: Collection[str] | None,
    end_chars: Collection[str] | None,
    result_prefix: str | None,
) -> bool:
    return (
        (start_chars is None or normalized[0] in start_chars)
        and (end_chars is None or normalized[-1] in end_chars)
        and (result_prefix is None or normalized.startswith(result_prefix))
    )


class HunspellAffix:
    """Parsed PFX/SFX rules and AF aliases from one ``.aff`` file."""

    def __init__(self, affix_path: str) -> None:
        self.affix_path: str = affix_path
        self.encoding: str = "utf-8"
        self.aliases: dict[int, Flags] = {}
        self.suffix_rules: dict[Flag, list[_Rule]] = {}
        self.prefix_rules: dict[Flag, list[_Rule]] = {}
        self.suffix_cross: dict[Flag, bool] = {}
        self.prefix_cross: dict[Flag, bool] = {}
        self._suffix_rule_index: dict[Flag, tuple[Any, ...]] = {}
        self._max_strip_cache: dict[tuple[Flag, int], int] = {}
        self._max_future_strip_cache: dict[tuple[Flags, int], int] = {}
        self._wire_conditions: list[_Condition] = []
        self._parse()

    @classmethod
    def create_from_wire_meta(
        cls, meta: Mapping[str, Any]
    ) -> HunspellAffix:
        obj = cls.__new__(cls)
        obj.affix_path = str(meta.get("affix_path", ""))
        obj.encoding = str(meta.get("encoding", "utf-8"))
        obj.aliases = {
            int(alias_id): tuple(flags)
            for alias_id, flags in (
                meta.get("aliases") or {}
            ).items()
        }
        obj.suffix_rules = {}
        obj.prefix_rules = {}
        obj.suffix_cross = {
            int(flag): bool(cross)
            for flag, cross in (
                meta.get("suffix_cross") or {}
            ).items()
        }
        obj.prefix_cross = {
            int(flag): bool(cross)
            for flag, cross in (
                meta.get("prefix_cross") or {}
            ).items()
        }
        obj._suffix_rule_index = {}
        obj._max_strip_cache = {}
        obj._max_future_strip_cache = {}
        obj._wire_conditions = [
            _Condition(
                str(text), suffix=bool(is_suffix)
            )
            for is_suffix, text in meta.get("conditions") or ()
        ]
        return obj

    def append_wire_rules(self, records: Iterable[Any]) -> None:
        conditions = self._wire_conditions
        for (
            is_suffix,
            flag,
            strip,
            add,
            condition_index,
            continuation,
        ) in records:
            rule = _Rule(
                strip,
                add,
                conditions[condition_index],
                tuple(continuation),
            )
            target = (
                self.suffix_rules
                if is_suffix
                else self.prefix_rules
            )
            target.setdefault(int(flag), []).append(rule)

    def finish_wire_rules(self) -> None:
        self._build_suffix_rule_index()
        self._wire_conditions = []

    def _parse(self) -> None:
        with open(self.affix_path, "rb") as handle:
            lines = handle.read().splitlines()

        self._detect_directives(lines)
        self._parse_aliases(lines)
        self._parse_rules(lines)

    def _detect_directives(self, lines: Sequence[bytes]) -> None:
        detected = False
        for line in lines[:20000]:
            if line.startswith(b"SET "):
                setting = line[4:].strip().decode("ascii", "ignore")
                self.encoding = _codec_name(setting)
                detected = True
            elif line.startswith(b"FLAG "):
                flag_mode = (
                    line[5:].strip().decode("ascii", "ignore").lower()
                )
                if flag_mode not in {"", "char"}:
                    raise UnsupportedAffixError(
                        f"unsupported Hunspell flag mode: {flag_mode}"
                    )
            elif line.startswith(b"COMPLEXPREFIXES"):
                raise UnsupportedAffixError(
                    "COMPLEXPREFIXES is not supported"
                )
            elif line.startswith(b"CIRCUMFIX "):
                raise UnsupportedAffixError(
                    "CIRCUMFIX is not supported"
                )
            if detected and line.startswith(b"SFX "):
                break
        if not detected:
            self.encoding = "utf-8"

    def _parse_aliases(self, lines: Sequence[bytes]) -> None:
        for line in lines:
            if not line.startswith(b"AF "):
                continue
            match = _AF_LINE.match(line[3:].strip())
            if match is None:
                continue
            flags_raw, alias_id = match.groups()
            self.aliases[int(alias_id)] = _dedupe_flags(flags_raw)

    def _parse_rules(self, lines: Sequence[bytes]) -> None:
        condition_cache: dict[tuple[bool, str], _Condition] = {}
        for line in lines:
            if not (line.startswith(b"SFX ") or line.startswith(b"PFX ")):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            kind = parts[0]
            if len(parts) == 4:
                if len(parts[1]) != 1 or parts[2] not in {b"Y", b"N"}:
                    raise UnsupportedAffixError(
                        "unsupported affix header"
                    )
                cross = parts[2] == b"Y"
                flag = parts[1][0]
                if kind == b"SFX":
                    self.suffix_cross[flag] = cross
                else:
                    self.prefix_cross[flag] = cross
                continue
            if len(parts[1]) != 1:
                raise UnsupportedAffixError(
                    "multi-character affix flags are not supported"
                )
            flag = parts[1][0]
            strip_raw = parts[2]
            add_raw = parts[3]
            condition_raw = parts[4]

            continuation: tuple[int, ...] = ()
            if b"/" in add_raw:
                add_raw, continuation_raw = add_raw.rsplit(b"/", 1)
                if continuation_raw.isdigit():
                    alias_id = int(continuation_raw)
                    if alias_id not in self.aliases:
                        raise UnsupportedAffixError(
                            f"unknown continuation alias {alias_id}"
                        )
                    continuation = self.aliases[alias_id]
                else:
                    continuation = _dedupe_flags(continuation_raw)

            strip = (
                ""
                if strip_raw == b"0"
                else unicodedata.normalize(
                    "NFC",
                    _decode(strip_raw, self.encoding).lower(),
                )
            )
            add = (
                ""
                if add_raw == b"0"
                else unicodedata.normalize(
                    "NFC",
                    _decode(add_raw, self.encoding).lower(),
                )
            )
            condition = _decode(condition_raw, self.encoding)
            condition_key = (kind == b"SFX", condition)
            try:
                compiled_condition = condition_cache.get(condition_key)
                if compiled_condition is None:
                    compiled_condition = _compile_condition(
                        condition,
                        suffix=kind == b"SFX",
                    )
                    condition_cache[condition_key] = compiled_condition
            except re.error as exc:
                raise UnsupportedAffixError(
                    f"unsupported affix condition: {condition}"
                ) from exc

            rule = _Rule(strip, add, compiled_condition, continuation)
            if kind == b"SFX":
                self.suffix_rules.setdefault(flag, []).append(rule)
            else:
                self.prefix_rules.setdefault(flag, []).append(rule)
        self._build_suffix_rule_index()

    def _build_suffix_rule_index(self) -> None:
        """Index suffix rules by fixed ending for fast end-character pruning.

        A rule whose ``add`` part is non-empty (and does not end in a combining
        mark) always produces a word whose last character is that final
        character.  Rules with continuation flags still have to be considered
        when chains are enabled because a later suffix can change the ending.
        """
        self._suffix_rule_index = {}
        for flag, rules in self.suffix_rules.items():
            chain_rules = []
            leaf_by_end: dict[str, list[_Rule]] = {}
            leaf_unknown = []
            all_by_end: dict[str, list[_Rule]] = {}
            all_unknown = []
            for rule in rules:
                add = rule.add
                has_continuation = bool(rule.continuation)
                if has_continuation:
                    chain_rules.append(rule)
                if add and unicodedata.combining(add[-1]) == 0:
                    end_char = add[-1]
                    all_by_end.setdefault(end_char, []).append(rule)
                    if not has_continuation:
                        leaf_by_end.setdefault(end_char, []).append(rule)
                else:
                    all_unknown.append(rule)
                    if not has_continuation:
                        leaf_unknown.append(rule)
            self._suffix_rule_index[flag] = (
                tuple(chain_rules),
                {char: tuple(items) for char, items in leaf_by_end.items()},
                tuple(leaf_unknown),
                {char: tuple(items) for char, items in all_by_end.items()},
                tuple(all_unknown),
            )

    def _suffix_rules_for(
        self,
        flag: Flag,
        end_chars: Collection[str] | None,
        chaining_allowed: bool,
    ) -> Sequence[_Rule]:
        rules = self.suffix_rules.get(flag)
        if not rules:
            return ()
        if end_chars is None:
            return rules
        if not end_chars:
            return ()
        index = self._suffix_rule_index.get(flag)
        if index is None:
            return rules
        (
            chain_rules,
            leaf_by_end,
            leaf_unknown,
            all_by_end,
            all_unknown,
        ) = index
        selected = []
        if chaining_allowed:
            selected.extend(chain_rules)
            for char in sorted(end_chars):
                selected.extend(leaf_by_end.get(char, ()))
            selected.extend(leaf_unknown)
        else:
            for char in sorted(end_chars):
                selected.extend(all_by_end.get(char, ()))
            selected.extend(all_unknown)
        return selected

    def dictionary_encoding(self) -> str:
        if self.encoding == "utf-8":
            return "utf-8-sig"
        return self.encoding

    def _resolve_dictionary_flags(self, raw_flags: bytes | None) -> Flags:
        if raw_flags is None:
            return ()
        if self.aliases and raw_flags.isdigit():
            alias_id = int(raw_flags)
            if alias_id not in self.aliases:
                raise UnsupportedAffixError(
                    f"unknown word flag alias {alias_id}"
                )
            return self.aliases[alias_id]
        return _dedupe_flags(raw_flags)

    def _iter_dictionary_entries(
        self,
        dic_path: str,
        normalize_word: WordNormalizer,
        cancelled: Callable[[], bool] | None,
    ) -> Iterator[tuple[str, Flags]]:
        with open(dic_path, "rb") as handle:
            for line_number, raw_line in enumerate(handle):
                if line_number % 4096 == 0 and cancelled is not None:
                    if cancelled():
                        return
                line = raw_line.strip()
                if not line:
                    continue
                if line_number == 0:
                    count_candidate = line.lstrip(
                        b"\xef\xbb\xbf"
                    ).strip()
                    if count_candidate.isdigit():
                        continue
                token = line.split(maxsplit=1)[0]
                word_raw, flags_raw = self._split_word_and_flags(token)
                if not word_raw:
                    continue
                try:
                    word = word_raw.decode(self.encoding)
                except UnicodeDecodeError:
                    continue
                normalized = normalize_word(word)
                if normalized is None:
                    continue
                yield normalized, self._resolve_dictionary_flags(flags_raw)

    @staticmethod
    def _split_word_and_flags(token: bytes) -> tuple[bytes, bytes | None]:
        word_bytes = bytearray()
        escaped = False
        for index, byte in enumerate(token):
            if escaped:
                word_bytes.append(byte)
                escaped = False
                continue
            if byte == 0x5C:  # backslash
                escaped = True
                continue
            if byte == 0x2F:  # slash
                return bytes(word_bytes), token[index + 1 :]
            word_bytes.append(byte)
        return bytes(word_bytes), None

    def _max_strip_flag(self, flag: int, steps: int) -> int:
        if steps <= 0:
            return 0
        key = (flag, steps)
        cached = self._max_strip_cache.get(key)
        if cached is not None:
            return cached
        best = 0
        for rule in self.suffix_rules.get(flag, ()):
            child = self._max_future_strip(
                rule.continuation, steps - 1
            )
            cut = len(rule.strip) + max(
                0, child - len(rule.add)
            )
            if cut > best:
                best = cut
        self._max_strip_cache[key] = best
        return best

    def _max_future_strip(
        self, flags: tuple[int, ...], steps: int
    ) -> int:
        if steps <= 0 or not flags:
            return 0
        key = (flags, steps)
        cached = self._max_future_strip_cache.get(key)
        if cached is not None:
            return cached
        best = 0
        for flag in flags:
            value = self._max_strip_flag(flag, steps)
            if value > best:
                best = value
        self._max_future_strip_cache[key] = best
        return best

    def _suffix_transition(
        self,
        current_word: str,
        rule: _Rule,
        normalize_word: WordNormalizer | None,
        target: ExpansionTarget,
        max_word_length: int,
        condition_cache: dict[_Condition, bool],
        chaining_allowed: bool,
        future_strip: int = 0,
    ) -> tuple[str, bool, bool] | None:
        if rule.strip and not current_word.endswith(rule.strip):
            return None
        stripped = (
            current_word[: -len(rule.strip)]
            if rule.strip
            else current_word
        )
        candidate = stripped + rule.add
        if not candidate or len(candidate) > max_word_length:
            return None
        can_chain = chaining_allowed and bool(rule.continuation)
        if not target.universal:
            preview = (
                candidate
                if normalize_word is None
                else unicodedata.normalize(
                    "NFC", candidate
                ).strip().lower()
            )
            if can_chain:
                if (
                    target.needs_compatible
                    and not target.compatible(
                        preview, future_strip
                    )
                ):
                    return None
            elif not target.accepts(preview):
                return None
        if not _condition_matches(
            rule, current_word, condition_cache, prefix=False
        ):
            return None
        normalized = _normalize_candidate(candidate, normalize_word)
        if normalized is None:
            return None
        result_allowed = target.accepts(normalized)
        if not can_chain and not result_allowed:
            return None
        return normalized, can_chain, result_allowed

    def _suffix_forms(
        self,
        word: str,
        flags: Sequence[Flag],
        normalize_word: WordNormalizer | None,
        target: ExpansionTarget,
        budget: ExpansionBudget,
        cancelled: Callable[[], bool] | None,
        allow_chains: bool,
        raise_on_limit: bool = True,
    ) -> dict[str, bool]:
        results: dict[str, bool] = {word: True}
        use_priority = target.uses_priority
        heap: list[
            tuple[
                tuple[int, ...],
                int,
                str,
                tuple[int, ...],
                bool,
                int,
            ]
        ] = []
        counter = 0

        def push_state(
            current: str,
            state_flags: tuple[int, ...],
            cross: bool,
            depth: int,
        ) -> None:
            nonlocal counter
            heapq.heappush(
                heap,
                (
                    target.priority(current),
                    counter,
                    current,
                    state_flags,
                    cross,
                    depth,
                ),
            )
            counter += 1

        if use_priority:
            push_state(word, tuple(flags), True, 0)
        else:
            stack = [(word, tuple(flags), True, 0)]
        seen = set()
        steps = 0
        max_depth = budget.max_depth
        max_forms = budget.max_forms
        max_steps = budget.max_steps
        max_word_length = budget.max_word_length
        while heap if use_priority else stack:
            if cancelled is not None and cancelled():
                return results
            if use_priority:
                (
                    _priority,
                    _counter,
                    current_word,
                    current_flags,
                    cross_ok,
                    depth,
                ) = heapq.heappop(heap)
            else:
                current_word, current_flags, cross_ok, depth = stack.pop()
            state = (current_word, current_flags)
            if state in seen:
                continue
            seen.add(state)
            condition_cache: dict[_Condition, bool] = {}
            chaining_allowed = allow_chains and depth < max_depth
            for flag in current_flags:
                rules = self._suffix_rules_for(
                    flag, target.end_chars, chaining_allowed
                )
                if not rules:
                    continue
                rule_cross = self.suffix_cross.get(flag, True)
                next_cross = cross_ok and rule_cross
                for rule in rules:
                    if (
                        max_steps is not None
                        and steps >= max_steps
                    ):
                        return results
                    if (
                        target.count_rule_evaluations
                        and max_steps is not None
                    ):
                        steps += 1
                    future_strip = 0
                    if (
                        target.needs_compatible
                        and rule.continuation
                        and chaining_allowed
                    ):
                        future_strip = self._max_future_strip(
                            rule.continuation,
                            max_depth - depth - 1,
                        )
                    transition = self._suffix_transition(
                        current_word,
                        rule,
                        normalize_word,
                        target,
                        max_word_length,
                        condition_cache,
                        chaining_allowed,
                        future_strip=future_strip,
                    )
                    if transition is None:
                        continue
                    if not target.count_rule_evaluations:
                        steps += 1
                    normalized, can_chain, result_allowed = transition
                    if result_allowed:
                        previous = results.get(normalized)
                        if previous is None or (
                            previous is False and next_cross
                        ):
                            results[normalized] = next_cross
                    if can_chain:
                        if use_priority:
                            push_state(
                                normalized,
                                rule.continuation,
                                next_cross,
                                depth + 1,
                            )
                        else:
                            stack.append(
                                (
                                    normalized,
                                    rule.continuation,
                                    next_cross,
                                    depth + 1,
                                )
                            )
                    if len(results) > max_forms:
                        if raise_on_limit:
                            raise AffixLimitExceeded(
                                "per-stem expansion limit exceeded"
                            )
                        return results
        return results

    def _prefix_forms(
        self,
        words: Iterable[str],
        flags: Sequence[Flag],
        normalize_word: WordNormalizer | None,
        target: ExpansionTarget,
        budget: ExpansionBudget,
        cancelled: Callable[[], bool] | None,
        only_cross: bool,
        allow_chains: bool,
        raise_on_limit: bool = True,
    ) -> set[str]:
        results: set[str] = set()
        stack = [
            (word, tuple(flags), 0) for word in words
        ]
        if not stack:
            return results
        seen = set()
        steps = 0
        max_depth = budget.max_depth
        max_forms = budget.max_forms
        max_steps = budget.max_steps
        max_word_length = budget.max_word_length
        prefix_rules = self.prefix_rules
        while stack:
            if cancelled is not None and cancelled():
                return results
            current_word, current_flags, depth = stack.pop()
            state = (current_word, current_flags)
            if state in seen:
                continue
            seen.add(state)
            condition_cache: dict[_Condition, bool] = {}
            chaining_allowed = allow_chains and depth < max_depth
            for flag in current_flags:
                rules = prefix_rules.get(flag)
                if not rules:
                    continue
                rule_cross = self.prefix_cross.get(flag, True)
                if only_cross and not rule_cross:
                    continue
                for rule in rules:
                    if (
                        max_steps is not None
                        and steps >= max_steps
                    ):
                        return results
                    has_prefix_chain = (
                        chaining_allowed
                        and any(
                            continuation in prefix_rules
                            for continuation in rule.continuation
                        )
                    )
                    if (
                        not target.universal
                        and not has_prefix_chain
                        and not target.prefix_add_compatible(
                            rule.add, rule.strip
                        )
                    ):
                        continue
                    if (
                        rule.strip
                        and not current_word.startswith(rule.strip)
                    ):
                        continue
                    stripped = (
                        current_word[len(rule.strip) :]
                        if rule.strip
                        else current_word
                    )
                    candidate = rule.add + stripped
                    if (
                        not candidate
                        or len(candidate) > max_word_length
                    ):
                        continue
                    can_chain = (
                        bool(rule.continuation)
                        and chaining_allowed
                        and (not only_cross or rule_cross)
                    )
                    if not target.universal and not can_chain:
                        preview = (
                            candidate
                            if normalize_word is None
                            else unicodedata.normalize(
                                "NFC", candidate
                            ).strip().lower()
                        )
                        if not target.accepts(preview):
                            continue
                    if not _condition_matches(
                        rule,
                        current_word,
                        condition_cache,
                        prefix=True,
                    ):
                        continue
                    normalized = _normalize_candidate(
                        candidate, normalize_word
                    )
                    if normalized is None:
                        continue
                    result_allowed = target.accepts(normalized)
                    if not can_chain and not result_allowed:
                        continue
                    steps += 1
                    if result_allowed:
                        results.add(normalized)
                        if len(results) > max_forms:
                            if raise_on_limit:
                                raise AffixLimitExceeded(
                                    "per-stem expansion limit exceeded"
                                )
                            return results
                    if can_chain:
                        stack.append(
                            (
                                normalized,
                                rule.continuation,
                                depth + 1,
                            )
                        )
        return results

    def derive_forms(
        self,
        word: str,
        flags: Sequence[Flag],
        normalize_word: WordNormalizer | None,
        target: ExpansionTarget | None = None,
        budget: ExpansionBudget | None = None,
        options: Mapping[str, bool] | None = None,
        include_prefixes: bool = True,
        cancelled: Callable[[], bool] | None = None,
        raise_on_limit: bool = True,
    ) -> set[str]:
        active_target = target or ACCEPT_ALL_TARGET
        active_budget = budget or ExpansionBudget()
        active_options = options or DEFAULT_FORM_OPTIONS
        allow_prefixes = bool(active_options.get("prefixes", True))
        allow_suffixes = bool(active_options.get("suffixes", True))
        allow_chains = bool(
            active_options.get("suffix_chains", True)
        )
        allow_cross = bool(
            active_options.get("cross_product", True)
        )
        suffix_target = (
            active_target.suffix_stage_target()
            if include_prefixes and allow_prefixes
            else active_target
        )
        if allow_suffixes:
            suffix_forms = self._suffix_forms(
                word,
                flags,
                normalize_word,
                suffix_target,
                active_budget,
                cancelled,
                allow_chains,
                raise_on_limit=raise_on_limit,
            )
        else:
            suffix_forms = {word: True}
        results = {
            form
            for form in suffix_forms
            if active_target.accepts(form)
        }
        if not include_prefixes or not allow_prefixes:
            return results
        results.update(
            self._prefix_forms(
                (word,),
                flags,
                normalize_word,
                active_target,
                active_budget,
                cancelled,
                only_cross=False,
                allow_chains=allow_chains,
                raise_on_limit=raise_on_limit,
            )
        )
        if not allow_suffixes or not allow_cross:
            return results
        cross_targets: dict[ExpansionTarget, None] = {}
        prefix_rules = self.prefix_rules
        for flag in flags:
            rules = prefix_rules.get(flag)
            if not rules or not self.prefix_cross.get(flag, True):
                continue
            for rule in rules:
                if not rule.add:
                    continue
                has_prefix_chain = any(
                    continuation in prefix_rules
                    for continuation in rule.continuation
                )
                if (
                    not active_target.universal
                    and not has_prefix_chain
                    and not active_target.prefix_add_compatible(
                        rule.add, rule.strip
                    )
                ):
                    continue
                cross_target = active_target.prefix_cross_target(
                    rule.add, rule.strip
                )
                if cross_target is not None:
                    cross_targets[cross_target] = None
        cross_sources: set[str] = set()
        for cross_target in cross_targets:
            if cross_target == suffix_target:
                derived = suffix_forms
            else:
                derived = self._suffix_forms(
                    word,
                    flags,
                    normalize_word,
                    cross_target,
                    active_budget,
                    cancelled,
                    allow_chains,
                    raise_on_limit=raise_on_limit,
                )
            for form, cross_ok in derived.items():
                if form != word and cross_ok:
                    cross_sources.add(form)
        if cross_sources:
            results.update(
                self._prefix_forms(
                    cross_sources,
                    flags,
                    normalize_word,
                    active_target,
                    active_budget,
                    cancelled,
                    only_cross=True,
                    allow_chains=allow_chains,
                    raise_on_limit=raise_on_limit,
                )
            )
        return results

    def _stem_expansion_weight(
        self, flags: Sequence[Flag], options: Mapping[str, bool]
    ) -> int:
        weight = 1
        if options.get("prefixes", True):
            for flag in flags:
                weight += len(self.prefix_rules.get(flag, ()))
        if options.get("suffixes", True):
            for flag in flags:
                weight += len(self.suffix_rules.get(flag, ()))
        return weight

    def stream_dictionary(
        self,
        dic_path: str,
        normalize_word: WordNormalizer,
        word_sink: Callable[[str], None],
        max_total_words: int = DEFAULT_MAX_TOTAL_WORDS,
        max_forms_per_stem: int = DEFAULT_MAX_FORMS_PER_STEM,
        max_depth: int = DEFAULT_MAX_DEPTH,
        max_word_length: int = DEFAULT_MAX_WORD_LENGTH,
        cancelled: Callable[[], bool] | None = None,
        form_options: Mapping[str, bool] | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> int | None:
        options = form_options or DEFAULT_FORM_OPTIONS
        total_stems = 0
        total_weight = 0
        weight_cache: dict[tuple[int, ...], int] = {}
        if progress_callback is not None:
            for _word, flags in self._iter_dictionary_entries(
                dic_path,
                normalize_word,
                cancelled,
            ):
                if cancelled is not None and cancelled():
                    return None
                weight = weight_cache.get(flags)
                if weight is None:
                    weight = self._stem_expansion_weight(flags, options)
                    weight_cache[flags] = weight
                total_stems += 1
                total_weight += weight
            progress_callback(
                {
                    "phase": "generate",
                    "processed": 0,
                    "total": total_stems,
                    "processed_weight": 0.0,
                    "total_weight": float(total_weight),
                    "words": 0,
                }
            )

        processed = 0
        processed_weight = 0
        generated = 0
        for word, flags in self._iter_dictionary_entries(
            dic_path,
            normalize_word,
            cancelled,
        ):
            if cancelled is not None and cancelled():
                return None
            forms = self.derive_forms(
                word,
                flags,
                normalize_word,
                budget=ExpansionBudget(
                    max_depth=max_depth,
                    max_forms=max_forms_per_stem,
                    max_word_length=max_word_length,
                ),
                options=options,
                cancelled=cancelled,
            )
            for form in forms:
                generated += 1
                if generated > max_total_words:
                    raise AffixLimitExceeded(
                        "total expansion limit exceeded"
                    )
                word_sink(form)
            processed += 1
            if progress_callback is not None:
                weight = weight_cache.get(flags)
                if weight is None:
                    weight = self._stem_expansion_weight(flags, options)
                    weight_cache[flags] = weight
                processed_weight += weight
                progress_callback(
                    {
                        "phase": "generate",
                        "processed": processed,
                        "total": total_stems,
                        "processed_weight": float(processed_weight),
                        "total_weight": float(total_weight),
                        "words": generated,
                    }
                )
        return generated

    def expand_dictionary(
        self,
        dic_path: str,
        normalize_word: WordNormalizer,
        max_total_words: int = DEFAULT_MAX_TOTAL_WORDS,
        max_forms_per_stem: int = DEFAULT_MAX_FORMS_PER_STEM,
        max_depth: int = DEFAULT_MAX_DEPTH,
        max_word_length: int = DEFAULT_MAX_WORD_LENGTH,
        cancelled: Callable[[], bool] | None = None,
        form_options: Mapping[str, bool] | None = None,
    ) -> set[str] | None:
        words = set()
        for word, flags in self._iter_dictionary_entries(
            dic_path,
            normalize_word,
            cancelled,
        ):
            if cancelled is not None and cancelled():
                return None
            forms = self.derive_forms(
                word,
                flags,
                normalize_word,
                budget=ExpansionBudget(
                    max_depth=max_depth,
                    max_forms=max_forms_per_stem,
                    max_word_length=max_word_length,
                ),
                options=form_options,
                cancelled=cancelled,
            )
            words.update(forms)
            if len(words) > max_total_words:
                raise AffixLimitExceeded(
                    "total expansion limit exceeded"
                )
        if cancelled is not None and cancelled():
            return None
        return words
