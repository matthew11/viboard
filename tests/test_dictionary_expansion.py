"""Language-independent tests for Hunspell affix handling."""

import json
import os
import threading
import time

import pytest

from viboard.dictionary.dictionaries import (
    DICTIONARY_GENERATION_NEVER,
    DICTIONARY_GENERATION_PRE_GENERATE,
    DICTIONARY_SOURCE_CUSTOM,
    DictionaryService,
    HunspellDictionary,
    normalize_dictionary_config,
)
from viboard.dictionary.hunspell_affix import AffixLimitExceeded, HunspellAffix
from viboard.dictionary.morphology import (
    ExpansionBudget,
    SimpleTarget,
)
from viboard.dictionary.pre_generation import (
    sort_words_cooperatively,
)


def expand_affix(
    affix,
    word,
    flags,
    normalize_word,
    *,
    max_depth=6,
    max_forms=2048,
    max_word_length=64,
    max_steps=None,
    word_filter=None,
    start_chars=None,
    end_chars=None,
    form_options=None,
    cancelled=None,
    raise_on_limit=True,
    target=None,
):
    active_target = target
    if active_target is None and (
        word_filter is not None
        or start_chars is not None
        or end_chars is not None
    ):
        active_target = SimpleTarget(
            word_filter,
            starts=start_chars,
            ends=end_chars,
        )
    return affix.derive_forms(
        word,
        flags,
        normalize_word,
        target=active_target,
        budget=ExpansionBudget(
            max_depth=max_depth,
            max_forms=max_forms,
            max_word_length=max_word_length,
            max_steps=max_steps,
        ),
        options=form_options,
        cancelled=cancelled,
        raise_on_limit=raise_on_limit,
    )


def write_dictionary(directory, name, words):
    path = directory / f"{name}.dic"
    path.write_text(
        f"{len(words)}\n" + "\n".join(words) + "\n",
        encoding="utf-8",
    )
    return path


def write_affix(directory, name, content):
    path = directory / f"{name}.aff"
    path.write_text(content, encoding="utf-8")
    return path


def load_dictionary(dictionary):
    dictionary.start_loading()
    dictionary.ensure_loaded()
    return dictionary


AFFIX_CONTENT = """\
SET UTF-8
AF 4
AF S # 1
AF PS # 2
AF T # 3
AF SP # 4
SFX S Y 1
SFX S 0 k/3 .
SFX T Y 1
SFX T 0 ban .
PFX P Y 1
PFX P 0 leg .
"""


def build_language(directory):
    write_dictionary(
        directory,
        "xx",
        ["alma/1", "almafa/2", "szer/4"],
    )
    write_affix(directory, "xx", AFFIX_CONTENT)
    return HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(directory,),
    )


def test_affix_expander_supports_aliases_continuation_and_prefixes(
    tmp_path,
):
    write_affix(tmp_path, "xx", AFFIX_CONTENT)
    affix = HunspellAffix(tmp_path / "xx.aff")
    dictionary = HunspellDictionary("xx", search_dirs=(tmp_path,))

    forms = expand_affix(affix, 
        "alma",
        affix.aliases[2],
        dictionary.normalize_word,
    )

    assert "alma" in forms
    assert "almak" in forms
    assert "almakban" in forms
    assert "legalma" in forms
    assert "legalmak" in forms

    prefix_forms = expand_affix(affix, 
        "szer",
        affix.aliases[4],
        dictionary.normalize_word,
    )
    assert "legszer" in prefix_forms
    assert "legszerk" in prefix_forms


def test_affix_form_options_limit_prefix_suffix_and_chain_use(tmp_path):
    write_affix(tmp_path, "xx", AFFIX_CONTENT)
    affix = HunspellAffix(tmp_path / "xx.aff")
    dictionary = HunspellDictionary("xx", search_dirs=(tmp_path,))
    flags = affix.aliases[2]

    def expand(options):
        return expand_affix(affix, 
            "almafa",
            flags,
            dictionary.normalize_word,
            form_options=options,
        )

    no_prefixes = expand({"prefixes": False})
    assert "almafak" in no_prefixes
    assert "almafakban" in no_prefixes
    assert "legalmafa" not in no_prefixes

    no_suffixes = expand({"suffixes": False})
    assert "almafa" in no_suffixes
    assert "legalmafa" in no_suffixes
    assert "almafak" not in no_suffixes

    no_chains = expand({"suffix_chains": False})
    assert "almafak" in no_chains
    assert "legalmafak" in no_chains
    assert "almafakban" not in no_chains
    assert "legalmafakban" not in no_chains

    no_cross = expand({"cross_product": False})
    assert "legalmafa" in no_cross
    assert "almafak" in no_cross
    assert "legalmafak" not in no_cross
    assert "legalmafakban" not in no_cross


def test_on_demand_suggestions_include_derived_forms(tmp_path):
    dictionary = load_dictionary(build_language(tmp_path))

    suggestions = dictionary.get_suggestions("alma", limit=20)
    assert "almak" in suggestions
    assert "almakban" in suggestions

    continued = dictionary.get_suggestions("almak", limit=20)
    assert continued == ["almakban"]

    prefixed = dictionary.get_suggestions("leg", limit=20)
    assert "legalmafa" in prefixed
    assert "legszer" in prefixed


def test_suggestions_respect_generation_options(tmp_path):
    build_language(tmp_path)
    no_chains = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                "generation": "on_demand",
                "forms": {"suffix_chains": False},
            },
        )
    )
    suggestions = no_chains.get_suggestions("alma", limit=20)
    assert "almak" in suggestions
    assert "almakban" not in suggestions

    never = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={"generation": "never"},
        )
    )
    assert "almak" not in never.get_suggestions("alma", limit=20)
    assert never.get_suggestions("almak", limit=20) == []

    no_prefixes = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                "generation": "on_demand",
                "forms": {"prefixes": False},
            },
        )
    )
    assert no_prefixes.get_suggestions("leg", limit=20) == []


def test_suggestions_fall_back_to_on_demand_without_pre_generated_cache(
    tmp_path,
):
    build_language(tmp_path)
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                "generation": DICTIONARY_GENERATION_PRE_GENERATE,
            },
            cache_dir=str(tmp_path / "pregen-cache"),
        )
    )

    assert dictionary.pre_generate_status == "missing"
    suggestions = dictionary.get_suggestions("alma", limit=20)
    assert "almak" in suggestions
    assert "almakban" in suggestions


def test_pre_generate_respects_form_options(tmp_path):
    build_language(tmp_path)
    dictionary = load_pre_generated(
        tmp_path,
        {"forms": {"suffix_chains": False}},
    )

    assert dictionary.pre_generate_status == "complete"
    assert "almafak" in dictionary.words
    assert "legalmafak" in dictionary.words
    assert "almafakban" not in dictionary.words


def test_affix_start_end_filters_preserve_chains_and_prefixes(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
AF 4
AF A # 1
AF P # 2
AF C # 3
AF AP # 4
SFX A Y 1
SFX A 0 x/B .
SFX B Y 1
SFX B 0 n .
SFX C Y 2
SFX C 0 q .
SFX C 0 n .
PFX P Y 1
PFX P 0 leg/K .
PFX K Y 1
PFX K 0 szem .
""",
    )
    write_dictionary(
        tmp_path,
        "xx",
        ["alma/1", "szer/2", "alma/C"],
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    dictionary = HunspellDictionary("xx", search_dirs=(tmp_path,))

    # The intermediate ``almax`` ends in x, but its continuation suffix adds
    # n, so pruning only leaf rules must still keep the chain.
    chained = expand_affix(affix, 
        "alma",
        affix.aliases[1],
        dictionary.normalize_word,
        start_chars={"a"},
        end_chars={"n"},
    )
    assert "almaxn" in chained

    leaf_forms = expand_affix(affix, 
        "alma",
        affix.aliases[3],
        dictionary.normalize_word,
        start_chars={"a"},
        end_chars={"n"},
    )
    assert "alman" in leaf_forms
    assert "almaq" not in leaf_forms

    prefixed = expand_affix(affix, 
        "szer",
        affix.aliases[2],
        dictionary.normalize_word,
        start_chars={"s"},
        end_chars={"r"},
    )
    assert "szemlegszer" in prefixed
    assert "legszer" not in prefixed

    cross = expand_affix(affix, 
        "alma",
        affix.aliases[2],
        dictionary.normalize_word,
        start_chars={"l"},
        end_chars={"a"},
        form_options={
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": True,
            "cross_product": True,
        },
    )
    assert "legalma" in cross
    cross_from_x = expand_affix(affix, 
        "alma",
        affix.aliases[4],
        dictionary.normalize_word,
        start_chars={"l"},
        end_chars={"n"},
    )
    assert "legalmaxn" in cross_from_x


def test_affix_expander_checks_conditions_and_stripping(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
AF 1
AF A # 1
SFX A Y 2
SFX A y ies [^aeiou]y
SFX A 0 s [aeiou]y
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    dictionary = HunspellDictionary("xx", search_dirs=(tmp_path,))

    assert expand_affix(affix, "baby", (ord("A"),), dictionary.normalize_word) == {
        "baby",
        "babies",
    }
    assert expand_affix(affix, "day", (ord("A"),), dictionary.normalize_word) == {
        "day",
        "days",
    }


def test_affix_expander_enforces_limits(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
AF 1
AF A # 1
SFX A Y 2
SFX A 0 a .
SFX A 0 aa .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    dictionary = HunspellDictionary("xx", search_dirs=(tmp_path,))

    with pytest.raises(AffixLimitExceeded):
        expand_affix(affix, 
            "x",
            (ord("A"),),
            dictionary.normalize_word,
            max_forms=1,
        )


def test_affix_expansion_filters_words_and_enforces_max_word_length(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX A Y 2
SFX A 0 bc .
SFX A 0 bcd .
PFX P Y 2
PFX P 0 pr .
PFX P 0 pre .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    assert expand_affix(affix, 
        "a", (ord("A"),), normalize, max_word_length=3
    ) == {"a", "abc"}
    assert expand_affix(affix, 
        "a",
        (ord("A"),),
        normalize,
        max_word_length=3,
        word_filter=lambda word: word != "abc",
    ) == {"a"}
    assert expand_affix(affix, 
        "a",
        (ord("P"),),
        normalize,
        form_options={"prefixes": True, "suffixes": False},
    ) == {"a", "pra", "prea"}
    assert expand_affix(affix, 
        "a",
        (ord("P"),),
        normalize,
        word_filter=lambda word: word != "prea",
        form_options={"prefixes": True, "suffixes": False},
    ) == {"a", "pra"}


def test_affix_expansion_cancellation_returns_base_word(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX A Y 1
SFX A 0 s .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    assert expand_affix(affix, 
        "a",
        (ord("A"),),
        normalize,
        cancelled=lambda: True,
    ) == {"a"}


def test_affix_expansion_max_steps_returns_partial_results(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX A Y 2
SFX A 0 b .
SFX A 0 c .
PFX P Y 2
PFX P 0 p .
PFX P 0 q .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    assert expand_affix(affix, 
        "a", (ord("A"),), normalize, max_steps=1
    ) == {"a", "ab"}
    assert expand_affix(affix, 
        "a",
        (ord("P"),),
        normalize,
        max_steps=1,
        form_options={"prefixes": True, "suffixes": False},
    ) == {"a", "pa"}


def test_affix_expansion_limit_without_raising_returns_partial(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX A Y 2
SFX A 0 b .
SFX A 0 c .
PFX P Y 2
PFX P 0 p .
PFX P 0 q .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    assert expand_affix(affix, 
        "a",
        (ord("A"),),
        normalize,
        max_forms=1,
        raise_on_limit=False,
    ) == {"a", "ab"}
    assert expand_affix(affix, 
        "a",
        (ord("P"),),
        normalize,
        max_forms=0,
        raise_on_limit=False,
        form_options={"prefixes": True, "suffixes": False},
    ) == {"a", "pa"}


def test_prefix_conditions_match_at_word_start(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
PFX P Y 2
PFX P 0 re [^aeiou]
PFX P 0 un [aeiou]
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    assert expand_affix(affix, "cat", (ord("P"),), normalize) == {
        "cat",
        "recat",
    }
    assert expand_affix(affix, "apple", (ord("P"),), normalize) == {
        "apple",
        "unapple",
    }


def test_cross_product_only_uses_cross_prefix_rules(tmp_path):
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
PFX A Y 1
PFX A 0 pre .
PFX B N 1
PFX B 0 un .
SFX S Y 1
SFX S 0 s .
""",
    )
    affix = HunspellAffix(tmp_path / "xx.aff")
    normalize = HunspellDictionary("xx").normalize_word

    forms = expand_affix(affix, 
        "x", (ord("A"), ord("B"), ord("S")), normalize
    )

    assert forms == {"x", "xs", "prex", "unx", "prexs"}
    assert "unxs" not in forms


def test_dictionary_keeps_base_words_and_derives_gesture_forms(
    tmp_path,
):
    dictionary = load_dictionary(build_language(tmp_path))

    assert dictionary.words == ["alma", "almafa", "szer"]
    assert dictionary._affix is not None

    candidates = dictionary.gesture_candidates(
        tuple("almakban"),
        start_keys={"a"},
        end_keys={"n"},
        allowed_chars=set("almakbn"),
    )

    assert "almakban" in candidates
    assert "alma" not in candidates
    assert "almak" not in candidates

    prefixed = dictionary.gesture_candidates(
        tuple("legszerk"),
        start_keys={"l"},
        end_keys={"k"},
        allowed_chars=set("legszerk"),
    )
    assert "legszerk" in prefixed
    assert "szer" not in prefixed


def test_on_demand_finds_forms_after_stem_ending_mutation(tmp_path):
    write_dictionary(tmp_path, "xx", ["baby/Y", "foxy/X"])
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX Y Y 1
SFX Y y ies .
SFX X Y 1
SFX X xy xies .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
        )
    )

    assert "babies" in dictionary.get_suggestions("babie", limit=20)
    assert "foxies" in dictionary.get_suggestions("foxie", limit=20)
    assert "babies" in dictionary.gesture_candidates(
        tuple("babies"),
        start_keys={"b"},
        end_keys={"s"},
        allowed_chars=set("babies"),
    )
    assert "foxies" in dictionary.gesture_candidates(
        tuple("foxies"),
        start_keys={"f"},
        end_keys={"s"},
        allowed_chars=set("foxies"),
    )


def test_on_demand_follows_mutating_suffix_continuation_chains(tmp_path):
    write_dictionary(tmp_path, "xx", ["stony/A"])
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
SFX A Y 1
SFX A y k/B .
SFX B Y 2
SFX B onk xz .
SFX B onk x .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
        )
    )

    assert "stxz" in dictionary.get_suggestions("stx", limit=20)
    assert "stxz" in dictionary.gesture_candidates(
        tuple("stxz"),
        start_keys={"s"},
        end_keys={"z"},
        allowed_chars=set("stxz"),
    )


def test_targeted_expansion_skips_irrelevant_chain_rules(tmp_path):
    write_dictionary(tmp_path, "xx", ["kern/PA"])
    noisy_rules = "".join(
        f"SFX B 0 bx .\n" for _ in range(1600)
    )
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
PFX P Y 1
PFX P 0 meg .
SFX A Y 2
SFX A 0 heten/BD .
SFX A 0 z .
SFX B Y 1600
"""
        + noisy_rules
        + """\
SFX D Y 1
SFX D 0 ul .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
        )
    )

    assert "megkernhetenul" in dictionary.get_suggestions(
        "megkernhetenu", limit=20
    )


def test_on_demand_prefix_and_mutating_suffix_combine(tmp_path):
    write_dictionary(tmp_path, "xx", ["baby/PY"])
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
PFX P Y 1
PFX P 0 leg .
SFX Y Y 1
SFX Y y ies .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
        )
    )

    assert "legbabies" in dictionary.get_suggestions(
        "legbabie", limit=20
    )
    assert "legbabies" in dictionary.gesture_candidates(
        tuple("legbabies"),
        start_keys={"l"},
        end_keys={"s"},
        allowed_chars=set("legbabies"),
    )


def test_on_demand_suggestions_combine_prefix_with_plain_suffix(tmp_path):
    write_dictionary(tmp_path, "xx", ["talal/PS"])
    write_affix(
        tmp_path,
        "xx",
        """\
SET UTF-8
PFX P Y 1
PFX P 0 meg .
SFX S Y 1
SFX S 0 lak .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
        )
    )

    assert "megtalallak" in dictionary.get_suggestions(
        "megtalall", limit=20
    )
    assert "megtalallak" in dictionary.gesture_candidates(
        tuple("megtalallak"),
        start_keys={"m"},
        end_keys={"k"},
        allowed_chars=set("megtalallak"),
    )


def test_affix_fallbacks_keep_base_words(tmp_path):
    no_affix = tmp_path / "no-affix"
    no_affix.mkdir()
    write_dictionary(no_affix, "xx", ["alma", "almafa"])
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(no_affix,),
        )
    )
    assert dictionary.words == ["alma", "almafa"]
    assert dictionary._affix is None
    assert (
        dictionary.gesture_candidates(
            tuple("almak"),
            {"a"},
            {"k"},
            set("almak"),
        )
        == ()
    )

    unsupported = tmp_path / "unsupported"
    unsupported.mkdir()
    write_dictionary(unsupported, "xx", ["alma"])
    write_affix(
        unsupported,
        "xx",
        """\
SET UTF-8
FLAG long
SFX AA Y 1
SFX AA 0 k .
""",
    )
    dictionary = load_dictionary(
        HunspellDictionary("xx", search_dirs=(unsupported,))
    )
    assert dictionary.words == ["alma"]
    assert dictionary._affix is None

    never = tmp_path / "never"
    never.mkdir()
    build_language(never)
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(never,),
            dictionary_config={
                "source": "auto",
                "generation": DICTIONARY_GENERATION_NEVER,
            },
        )
    )
    assert dictionary.words == ["alma", "almafa", "szer"]
    assert dictionary._affix is None
    assert dictionary._morphology.gesture_entries_by_first == {}
    assert (
        dictionary.gesture_candidates(
            tuple("almakban"),
            {"a"},
            {"n"},
            set("almakbn"),
        )
        == ()
    )


def test_dispose_releases_affix_data(tmp_path):
    dictionary = load_dictionary(build_language(tmp_path))
    assert dictionary._affix is not None
    assert dictionary._morphology.gesture_entries_by_first

    dictionary.dispose()

    assert dictionary._affix is None
    assert dictionary._morphology.gesture_entries_by_first == {}


DEFAULT_FORMS = {
    "prefixes": True,
    "suffixes": True,
    "suffix_chains": True,
    "cross_product": True,
}
DEFAULT_GENERATION_LIMITS = {
    "max_depth": 6,
    "max_forms_per_stem": 2048,
    "max_word_length": 64,
    "max_steps": 1500,
}
DEFAULT_GESTURE_LIMITS = {
    "max_words": 4000,
    "max_stems": 32,
    "max_prefix_stems": 16,
}
DEFAULT_SUGGESTION_LIMITS = {
    "max_stems": 4,
    "max_prefix_stems": 6,
    "min_prefix_length": 2,
    "max_results": 64,
}


def test_dictionary_config_normalization():
    assert normalize_dictionary_config(None) == {
        "source": "auto",
        "dic_path": "",
        "aff_path": "",
        "generation": "on_demand",
        "pre_generate_limit": 500000,
        "forms": DEFAULT_FORMS,
        "generation_limits": DEFAULT_GENERATION_LIMITS,
        "gesture_limits": DEFAULT_GESTURE_LIMITS,
        "suggestion_limits": DEFAULT_SUGGESTION_LIMITS,
    }
    assert normalize_dictionary_config(
        {
            "source": "custom",
            "dic_path": " /tmp/x.dic ",
            "aff_path": "/tmp/x.aff",
            "generation": "pre_generate",
            "pre_generate_limit": "250000",
            "forms": {"suffix_chains": False, "prefixes": "bad"},
        }
    ) == {
        "source": "custom",
        "dic_path": "/tmp/x.dic",
        "aff_path": "/tmp/x.aff",
        "generation": "pre_generate",
        "pre_generate_limit": 250000,
        "forms": {
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": False,
            "cross_product": True,
        },
        "generation_limits": DEFAULT_GENERATION_LIMITS,
        "gesture_limits": DEFAULT_GESTURE_LIMITS,
        "suggestion_limits": DEFAULT_SUGGESTION_LIMITS,
    }
    assert normalize_dictionary_config(
        {"source": "bogus", "generation": "bogus"}
    ) == {
        "source": "auto",
        "dic_path": "",
        "aff_path": "",
        "generation": "on_demand",
        "pre_generate_limit": 500000,
        "forms": DEFAULT_FORMS,
        "generation_limits": DEFAULT_GENERATION_LIMITS,
        "gesture_limits": DEFAULT_GESTURE_LIMITS,
        "suggestion_limits": DEFAULT_SUGGESTION_LIMITS,
    }
    assert normalize_dictionary_config(
        {"pre_generate_limit": 1}
    )["pre_generate_limit"] == 1000
    assert normalize_dictionary_config(
        {"pre_generate_limit": 99999999}
    )["pre_generate_limit"] == 99999999
    assert normalize_dictionary_config(
        {"pre_generate_limit": "bad"}
    )["pre_generate_limit"] == 500000
    limits = normalize_dictionary_config(
        {
            "generation_limits": {
                "max_depth": -5,
                "max_forms_per_stem": "bad",
                "max_word_length": 9999,
            },
            "gesture_limits": {
                "max_words": 0,
                "max_stems": "10",
                "max_prefix_stems": -1,
            },
            "suggestion_limits": {
                "max_stems": 0,
                "max_prefix_stems": 999999,
                "min_prefix_length": 100,
                "max_results": 0,
            },
        }
    )
    assert limits["generation_limits"] == {
        "max_depth": 0,
        "max_forms_per_stem": 2048,
        "max_word_length": 256,
        "max_steps": 1500,
    }
    assert limits["gesture_limits"] == {
        "max_words": 1,
        "max_stems": 10,
        "max_prefix_stems": 0,
    }
    assert limits["suggestion_limits"] == {
        "max_stems": 1,
        "max_prefix_stems": 1000,
        "min_prefix_length": 32,
        "max_results": 1,
    }


def test_pre_generate_adds_affixed_words(tmp_path):
    build_language(tmp_path)
    dictionary = load_pre_generated(tmp_path)

    assert dictionary.pre_generate_status == "complete"
    assert dictionary._affix is None
    assert "almakban" in dictionary.words
    assert "legalmafak" in dictionary.words
    assert dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    ) == ()


def test_custom_dictionary_source_uses_selected_files(tmp_path):
    dictionary_dir = tmp_path / "custom"
    dictionary_dir.mkdir()
    dictionary_path = write_dictionary(
        dictionary_dir, "special", ["alma/1"]
    )
    write_affix(dictionary_dir, "special", AFFIX_CONTENT)

    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            dictionary_config={
                "source": DICTIONARY_SOURCE_CUSTOM,
                "dic_path": str(dictionary_path),
                "aff_path": "",
                "generation": "on_demand",
            },
        )
    )

    assert dictionary.dictionary_path == str(dictionary_path)
    assert dictionary.words == ["alma"]
    assert "almakban" in dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    )


def load_pre_generated(tmp_path, config=None):
    dictionary_config = {
        "generation": DICTIONARY_GENERATION_PRE_GENERATE,
    }
    if config:
        dictionary_config.update(config)
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config=dictionary_config,
            cache_dir=str(tmp_path / "pregen-cache"),
        )
    )
    if dictionary.pre_generate_status != "complete":
        assert dictionary.start_pre_generation() is True
        dictionary.wait_for_pre_generation(10)
    return dictionary


def test_pre_generate_mode_does_not_start_automatically(tmp_path):
    build_language(tmp_path)
    cache_dir = tmp_path / "pregen-cache"
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        },
        cache_dir=str(cache_dir),
    )

    load_dictionary(dictionary)

    assert dictionary.pre_generate_status == "missing"
    assert dictionary.pre_generate_from_cache is False
    assert not (cache_dir / "xx.words").exists()
    assert "almakban" in dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    )


def test_pre_generate_writes_and_reuses_disk_cache(tmp_path, monkeypatch):
    build_language(tmp_path)
    first = load_pre_generated(tmp_path)

    assert first.pre_generate_status == "complete"
    assert first.pre_generate_from_cache is False
    assert "almakban" in first.words
    assert (tmp_path / "pregen-cache" / "xx.words").is_file()
    assert (tmp_path / "pregen-cache" / "xx.meta.json").is_file()
    assert sorted(
        path.name for path in (tmp_path / "pregen-cache").iterdir()
    ) == ["xx.meta.json", "xx.words"]

    def unexpected_expand(*args, **kwargs):
        raise AssertionError("pre-generated cache should have been reused")

    monkeypatch.setattr(
        HunspellAffix,
        "expand_dictionary",
        unexpected_expand,
    )
    second = load_pre_generated(tmp_path)

    assert second.pre_generate_status == "complete"
    assert second.pre_generate_from_cache is True
    assert second.words == first.words


def test_pre_generated_cache_invalidates_on_forms_and_source_changes(
    tmp_path,
):
    build_language(tmp_path)
    first = load_pre_generated(tmp_path)
    assert first.pre_generate_from_cache is False

    second = load_pre_generated(
        tmp_path,
        {"forms": {"suffix_chains": False}},
    )
    assert second.pre_generate_from_cache is False
    assert "almak" in second.words
    assert "almakban" not in second.words

    third = load_pre_generated(
        tmp_path,
        {"forms": {"suffix_chains": False}},
    )
    assert third.pre_generate_from_cache is True

    dictionary_path = tmp_path / "xx.dic"
    stat = dictionary_path.stat()
    os.utime(
        dictionary_path,
        ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000),
    )
    fourth = load_pre_generated(
        tmp_path,
        {"forms": {"suffix_chains": False}},
    )
    assert fourth.pre_generate_from_cache is False
    assert fourth.pre_generate_status == "complete"


def test_stream_dictionary_reports_progress_and_enforces_limit(tmp_path):
    build_language(tmp_path)
    affix = HunspellAffix(tmp_path / "xx.aff")
    progress = []
    streamed = []

    emitted = affix.stream_dictionary(
        tmp_path / "xx.dic",
        HunspellDictionary("xx", search_dirs=(tmp_path,)).normalize_word,
        streamed.append,
        max_total_words=1000,
        max_forms_per_stem=1000,
        progress_callback=progress.append,
    )

    assert emitted == len(streamed)
    assert "almakban" in streamed
    assert progress[0]["processed"] == 0
    assert progress[-1]["processed"] == progress[-1]["total"]
    assert progress[-1]["total"] > 0
    assert progress[-1]["words"] == emitted
    assert all(
        previous["processed"] <= current["processed"]
        for previous, current in zip(progress, progress[1:], strict=False)
    )

    with pytest.raises(AffixLimitExceeded):
        affix.stream_dictionary(
            tmp_path / "xx.dic",
            HunspellDictionary("xx", search_dirs=(tmp_path,)).normalize_word,
            lambda word: None,
            max_total_words=1,
            max_forms_per_stem=1000,
        )


def test_pre_generate_python_falls_back_from_app_executable(
    monkeypatch,
):
    import viboard.dictionary.dictionaries as dictionaries_module

    monkeypatch.setattr(
        dictionaries_module.sys, "executable", "/usr/bin/viboard"
    )
    monkeypatch.setattr(
        dictionaries_module.shutil,
        "which",
        lambda name: "/usr/bin/python3" if name == "python3" else None,
    )

    assert (
        dictionaries_module.pre_generate_python_executable()
        == "/usr/bin/python3"
    )


def test_pre_generation_worker_handles_cli_help(capsys):
    from viboard.dictionary.pre_generation import worker_main

    assert worker_main(["--help"]) == 0
    assert "--help" in capsys.readouterr().out
    assert worker_main(["--unknown"]) == 2
    assert "--help" in capsys.readouterr().err


def test_pre_generate_worker_failure_keeps_error_reason(tmp_path):
    build_language(tmp_path)
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        },
        cache_dir=str(tmp_path / "pregen-cache"),
    )
    dictionary._spawn_pre_generate_worker = lambda: (
        (_ for _ in ()).throw(OSError("worker cannot start"))
    )
    load_dictionary(dictionary)
    assert dictionary.pre_generate_status == "missing"

    assert dictionary.start_pre_generation() is True
    dictionary.wait_for_pre_generation(10)

    assert dictionary.pre_generate_status == "failed"
    assert "worker cannot start" in dictionary.pre_generate_error
    assert dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    )


def test_cancel_pre_generation_stops_worker_and_falls_back(tmp_path):
    build_language(tmp_path)
    cache_dir = tmp_path / "pregen-cache"
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        },
        cache_dir=str(cache_dir),
    )

    class FakeStdin:
        def write(self, data):
            pass

        def close(self):
            pass

    class FakeStdout:
        def __iter__(self):
            return iter(())

        def close(self):
            pass

    class FakeProcess:
        def __init__(self):
            self.stdin = FakeStdin()
            self.stdout = FakeStdout()
            self.returncode = None
            self.stopped = threading.Event()

        def terminate(self):
            if self.returncode is None:
                self.returncode = -15
            self.stopped.set()

        def kill(self):
            self.terminate()

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            if timeout is None:
                self.stopped.wait(5)
            else:
                self.stopped.wait(timeout)
            if self.returncode is None:
                self.returncode = -15
            return self.returncode

    process = FakeProcess()
    dictionary._spawn_pre_generate_worker = lambda: process
    load_dictionary(dictionary)
    assert dictionary.start_pre_generation() is True
    deadline = time.monotonic() + 3.0
    while (
        dictionary._pre_generate_process is not process
        and time.monotonic() < deadline
    ):
        time.sleep(0.01)

    assert dictionary.cancel_pre_generation() is True
    dictionary.wait_for_pre_generation(5)

    assert dictionary.pre_generate_status == "cancelled"
    assert dictionary.pre_generate_from_cache is False
    assert "almakban" in dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    )
    assert not (cache_dir / "xx.words").exists()


def test_pre_generate_worker_receives_generation_limits(tmp_path):
    build_language(tmp_path)
    cache_dir = tmp_path / "pregen-cache"
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
            "generation_limits": {
                "max_depth": 3,
                "max_forms_per_stem": 123,
                "max_word_length": 40,
            },
        },
        cache_dir=str(cache_dir),
    )
    captured = {}

    class FakeStdin:
        def write(self, data):
            captured["payload"] = json.loads(data)

        def close(self):
            pass

    class FakeStdout:
        def __iter__(self):
            return iter(
                ['{"type":"done","status":"limit","reason":"stop"}\n']
            )

        def close(self):
            pass

    class FakeProcess:
        def __init__(self):
            self.stdin = FakeStdin()
            self.stdout = FakeStdout()

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    load_dictionary(dictionary)
    dictionary._spawn_pre_generate_worker = lambda: FakeProcess()
    assert dictionary.start_pre_generation() is True
    dictionary.wait_for_pre_generation(10)

    assert dictionary.pre_generate_status == "limit"
    payload = captured["payload"]
    assert payload["max_words"] == dictionary.pre_generate_limit
    assert payload["max_depth"] == 3
    assert payload["max_forms_per_stem"] == 123
    assert payload["max_word_length"] == 40


def test_pre_generate_limit_falls_back_without_writing_cache(tmp_path):
    build_language(tmp_path)
    cache_dir = tmp_path / "pregen-cache"
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        },
        cache_dir=str(cache_dir),
    )
    dictionary.pre_generate_limit = 2
    load_dictionary(dictionary)
    assert dictionary.pre_generate_status == "missing"

    assert dictionary.start_pre_generation() is True
    dictionary.wait_for_pre_generation(10)

    assert dictionary.pre_generate_status == "limit"
    assert dictionary.pre_generate_from_cache is False
    assert not (cache_dir / "xx.words").exists()
    assert not (cache_dir / "xx.meta.json").exists()
    assert "almakban" in dictionary.gesture_candidates(
        tuple("almakban"), {"a"}, {"n"}, set("almakbn")
    )


def test_corrupt_pre_generated_cache_is_regenerated(tmp_path):
    build_language(tmp_path)
    first = load_pre_generated(tmp_path)
    assert first.pre_generate_status == "complete"

    metadata_path = tmp_path / "pregen-cache" / "xx.meta.json"
    metadata_path.write_text("{broken", encoding="utf-8")
    second = load_pre_generated(tmp_path)

    assert second.pre_generate_status == "complete"
    assert second.pre_generate_from_cache is False
    assert "almakban" in second.words
    assert metadata_path.read_text(encoding="utf-8").startswith("{")


def test_dictionary_service_keys_cache_by_config_and_invalidates():
    service = DictionaryService()
    first = service.get(
        "xx",
        dictionary_config={"generation": "never"},
    )
    same = service.get(
        "xx",
        dictionary_config={"generation": "never"},
    )
    different = service.get(
        "xx",
        dictionary_config={"generation": "on_demand"},
    )
    different_limit = service.get(
        "xx",
        dictionary_config={
            "generation": "never",
            "pre_generate_limit": 100000,
        },
    )

    assert same is first
    assert different is not first
    assert different_limit is not first
    assert different_limit is not different
    service.invalidate("xx")
    assert first.disposed is True
    assert different.disposed is True

def test_generation_limits_affect_expansion_and_cache_signature(tmp_path):
    build_language(tmp_path)
    config = {
        "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        "generation_limits": {"max_depth": 0},
    }
    first = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config=config,
            cache_dir=str(tmp_path / "pregen-cache"),
        )
    )
    assert first.pre_generate_status == "missing"
    assert first.start_pre_generation() is True
    first.wait_for_pre_generation(10)
    assert first.pre_generate_status == "complete"
    assert "almak" in first.words
    assert "almakban" not in first.words

    # Gesture/suggestion budgets do not change pre-generated cache contents.
    second = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                **config,
                "gesture_limits": {"max_words": 1},
                "suggestion_limits": {"max_results": 1},
            },
            cache_dir=str(tmp_path / "pregen-cache"),
        )
    )
    assert second.pre_generate_status == "complete"
    assert second.pre_generate_from_cache is True
    assert "almakban" not in second.words

    third = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                **config,
                "generation_limits": {"max_depth": 6},
            },
            cache_dir=str(tmp_path / "pregen-cache"),
        )
    )
    assert third.pre_generate_status == "missing"
    assert third.pre_generate_from_cache is False

    # A lowered pre-generation limit must ignore a larger existing cache.
    lower_dir = tmp_path / "lowered-limit"
    lower_dir.mkdir()
    build_language(lower_dir)
    first = load_pre_generated(lower_dir)
    assert first.pre_generate_status == "complete"
    cached_count = len(first.words)

    second = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(lower_dir,),
        dictionary_config={
            "generation": DICTIONARY_GENERATION_PRE_GENERATE,
        },
        cache_dir=str(lower_dir / "pregen-cache"),
    )
    second.pre_generate_limit = max(1, cached_count - 1)
    load_dictionary(second)
    assert second.pre_generate_from_cache is False
    assert second.pre_generate_status == "limit"

    third = load_pre_generated(lower_dir)
    assert third.pre_generate_from_cache is True
    assert third.pre_generate_status == "complete"


def test_gesture_and_suggestion_limits_are_applied(tmp_path):
    build_language(tmp_path)
    dictionary = load_dictionary(
        HunspellDictionary(
            "xx",
            system_codes=("xx",),
            search_dirs=(tmp_path,),
            dictionary_config={
                "generation": "on_demand",
                "gesture_limits": {"max_words": 1},
                "suggestion_limits": {"min_prefix_length": 100},
            },
        )
    )
    allowed = set("almakbn")
    candidates = dictionary.gesture_candidates(
        tuple("almakban"),
        {"a"},
        {"n"},
        allowed,
    )
    assert len(candidates) == 1
    assert dictionary.get_suggestions("almak", limit=20) == []


def test_cooperative_sort_matches_normal_sorted_order():
    words = [
        f"word{index:05d}"
        for index in range(5000, 0, -1)
    ]
    words.extend(["a", "aa", "aaa", "ábécé", "űrhajó"])
    assert sort_words_cooperatively(words) == sorted(words)
