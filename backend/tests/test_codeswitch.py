from app.codeswitch import Word, join, phonetic_ratio, refine, skeleton


def W(t, s, e, p=0.9):
    return Word(t, s, e, p)


def test_skeleton_matches_loanwords():
    assert skeleton("meeting") == skeleton("mITiMga")      # Devanagari मीटिंग in ITRANS
    assert phonetic_ratio("मीटिंग", "meeting", "Devanagari") <= 0.34
    assert phonetic_ratio("ಮೀಟಿಂಗ್", "meeting", "Kannada") <= 0.34
    assert phonetic_ratio("ப்ரொஜெக்ட்", "project", "Tamil") <= 0.34
    assert phonetic_ratio("రిపోర్ట్", "report", "Telugu") <= 0.34


def test_translation_is_never_substituted():
    assert phonetic_ratio("मेरी", "mine", "Devanagari") > 0.34
    assert phonetic_ratio("आज", "today", "Devanagari") > 0.34
    native = [W(" आज", 0, .5), W(" मेरी", .5, .9), W(" मीटिंग", .9, 1.3)]
    english = [W("Today", 0, .5, .95), W(" my", .5, .8, .98), W(" meeting", .8, 1.2, .99)]
    out, n, _ = refine(native, english, "Devanagari")
    assert join(out) == "आज मेरी meeting" and n == 1       # only the phonetic match is replaced


def test_low_probability_english_is_ignored():
    out, n, _ = refine([W(" मीटिंग", 0, 1)], [W("meeting", 0, 1, 0.5)], "Devanagari")
    assert n == 0 and join(out) == "मीटिंग"


def test_unromanisable_script_skipped():
    out, n, _ = refine([W(" میٹنگ", 0, 1)], [W("meeting", 0, 1, 0.99)], "Arabic")
    assert n == 0


def test_punctuation_and_order_preserved():
    native = [W(" ನಾಳೆ", 0, .5), W(" ಮೀಟಿಂಗ್,", .5, 1.2), W(" ಇದೆ.", 1.3, 1.6)]
    out, n, _ = refine(native, [W("meeting", .6, 1.1, .9)], "Kannada")
    assert join(out) == "ನಾಳೆ meeting, ಇದೆ." and n == 1


def test_confirmed_latin_words_count_as_verified_english():
    native = [W(" రేపు", 0, .5), W(" office", .5, 1.0), W(" ఉంది", 1.1, 1.5)]
    out, replaced, confirmed = refine(native, [W("office", .5, 1.0, .8)], "Telugu")
    assert (replaced, confirmed) == (0, 1)
    # unverified Latin output (romanised native speech, not English) is NOT confirmed
    _, _, confirmed = refine([W(" maare", 0, .5), W(" bethak", .5, 1.0)], [W("Mary", 0, .5, .9)], "Gujarati")
    assert confirmed == 0
