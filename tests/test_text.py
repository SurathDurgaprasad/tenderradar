from tenderradar.text import TfidfModel, find_phrases, tokenize


def test_tokenize_lowercases_and_drops_stopwords():
    assert tokenize("The CCTV and Cameras for Offices") == ["cctv", "camera", "office"]


def test_tokenize_handles_punctuation_and_numbers():
    assert tokenize("UPS-10kVA, (3-phase)") == ["ups", "10kva", "3", "phase"]


def test_find_phrases_matches_multiword_phrases_on_token_boundaries():
    text = "Structured cabling and CCTV works"
    assert find_phrases(["structured cabling", "cctv", "cable tray", "abling"], text) == [
        "structured cabling",
        "cctv",
    ]


def test_tfidf_identical_documents_have_cosine_one():
    model = TfidfModel(["cctv camera install", "road paving work"])
    assert abs(model.cosine("cctv camera install", "cctv camera install") - 1.0) < 1e-9


def test_tfidf_disjoint_documents_have_cosine_zero():
    model = TfidfModel(["cctv camera install", "road paving work"])
    assert model.cosine("cctv camera", "road paving") == 0.0


def test_tfidf_empty_text_is_zero_not_error():
    model = TfidfModel([])
    assert model.cosine("", "cctv") == 0.0
