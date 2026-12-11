from reg_intent_reviewer.sources import locate, normalise, source_text, xml_text
from reg_intent_reviewer import config


def test_normalise_collapses_typography():
    assert normalise("A\u2019s  \u201cquote\u201d \u2013\n x\u000c y") == "A's \"quote\" - x y"


def test_locate_exact_and_missing():
    text = "The licensee must not own, develop, manage or operate an electricity storage facility"
    assert locate(text, "si-2020-1401") == "exact"
    assert locate("The licensee must not own, develop, manage or OPERATE a nuclear reactor", "si-2020-1401") is None


def test_one_changed_word_is_detected():
    real = ("The licensee must not own, develop, manage or operate an electricity storage facility, except where")
    fake = real.replace("must not", "may not")
    assert locate(real, "si-2020-1401") == "exact"
    assert locate(fake, "si-2020-1401") is None


def test_list_labels_are_ignored_for_multiline_quotes():
    quote = ("The licensing objectives are\u2014\n(a) the prevention of crime and disorder;\n(b) public safety;\n"
             "(c) the prevention of public nuisance; and\n(d) the protection of children from harm.")
    assert locate(quote, "la2003-s4") == "exact"


def test_hyphenated_pdf_line_breaks_are_rejoined():
    # In the BNetzA PDF this word is split across a line as "Energiever-\nsorgungssystems".
    assert "Energiever- sorgungssystems" in source_text("bnetza-kupferzell-2023")
    assert locate("Sicherheit und Zuverlässigkeit des Energieversorgungssystems", "bnetza-kupferzell-2023") == "exact"


def test_xml_text_skips_clause_numbers():
    text = xml_text(config.SOURCES_DIR / "si2020-1401.xml")
    assert "The standard conditions of an electricity transmission licence are amended as follows" in text
    assert "3 1 The standard conditions of an electricity transmission licence" not in text  # clause numbers dropped


def test_lex_json_sources_are_searchable():
    assert locate("late night refreshment means the supply of hot food or hot drink to the public",
                  "lex-la2003-en-sch2") == "exact"
