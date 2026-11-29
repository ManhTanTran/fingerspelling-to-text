import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark_unisign_openfs_fusion import conservative_merge, normalize


def test_unique_similar_candidate_is_visible_as_change():
    text, edits = conservative_merge("We visited Bostn today.", ["boston"])
    assert text == "We visited Boston today."
    assert edits[0]["from"] == "Bostn"
    assert edits[0]["to"] == "Boston"


def test_does_not_choose_ambiguous_repeated_word_or_insert_new_word():
    sentence = "Bostn and Bostn."
    assert conservative_merge(sentence, ["boston", "padua"])[0] == sentence


def test_skips_digits_short_fragments_and_exact_matches():
    sentence = "Go to Padua 1234."
    assert conservative_merge(sentence, ["padua", "1234", "go"])[0] == sentence
    assert normalize("Hi, Eric!") == "hi eric"
