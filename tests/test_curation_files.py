"""The curation files themselves (etc/*.csv)."""
import csv

import pytest

from conftest import ETC, report


@pytest.mark.parametrize("path", sorted(ETC.glob("*.csv")), ids=lambda p: p.name)
def test_every_row_has_the_columns_of_the_header(path):
    """Every row has as many columns as the header. Ten rows of parts_of_speech.csv had an unquoted comma in
    their Reason ('(owner's notes, 2026-11-10)'), so it was cut off and the Date was wrong (2026-11-30)."""
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        bad = [f"{path.name} line {reader.line_num}: {len(row)} columns, not {len(header)}: {row[:3]}"
               for row in reader if len(row) != len(header)]
    report(bad, "rows with the wrong number of columns")


def test_found_forms_are_on_their_cited_line():
    """2026-12-21, in giro per l'Europa: words (etc/words_from_texts.csv) and verb forms
    (etc/verb_forms_from_texts.csv, etc/verb_forms_without_page.csv) taken from a document cite a line of it;
    the word, or the verb form's last word, must be on that line or the next (a pair's dialect may wrap).
    Needs the private raw/ submodule; skipped without it. Checked for rows from 2026-12-21 on (words by
    Date, verb forms by the date in the document's name): about 100 older rows cite the line of a pair as
    step 2 counted it then, which no longer matches the text's own line numbers."""
    import re
    from conftest import PRIVATE, read_csv
    text_dir = PRIVATE / "lesson_text"
    if not text_dir.is_dir():
        pytest.skip("raw/ submodule not present")
    import unicodedata
    # accents ignored: the teacher writes dopu and dòpu, danee and danée
    norm = lambda s: "".join(c for c in unicodedata.normalize("NFD", re.sub(r"[’‘]", "'", s.lower()))
                             if not unicodedata.combining(c))
    cache, bad = {}, []

    def check(name, n, source, line, word):
        if not source or not line or not word:
            return
        path = text_dir / f"{source}.txt"
        if not path.exists():
            return
        lines = cache.setdefault(source, path.read_text(encoding="utf-8").split("\n"))
        i = int(line) - 1
        near = norm(" ".join(lines[i:i + 2]))
        if norm(word) not in near:
            bad.append(f"etc/{name}:{n} {word!r} not on {source} line {line}")

    conjugated = {r["Headword"] for r in read_csv(ETC / "verb_forms_without_page.csv")}
    for n, r in enumerate(read_csv(ETC / "words_from_texts.csv"), 2):
        if r["Date"] >= "2026-12-21":
            if r.get("Headword_Basis") == "inferred" and r["Part_Of_Speech"] == "verb":
                # a predicted infinitive (surid †): the form found is in verb_forms_without_page.csv, checked below
                if r["Form"] not in conjugated:
                    bad.append(f"etc/words_from_texts.csv:{n} {r['Form']!r}: no form found in verb_forms_without_page.csv")
                continue
            # a predicted headword (sctradina †) is not in the text: its plural or feminine is
            found = (r["Plural"] or r["Feminine"]) if r.get("Headword_Basis") == "inferred" else r["Form"]
            check("words_from_texts.csv", n, r["Source"], r["Line"], found)
    for n, r in enumerate(read_csv(ETC / "verb_forms_from_texts.csv"), 2):
        if r["basis"] == "attested" and r["source"][:10] >= "2026-12-20":
            check("verb_forms_from_texts.csv", n, r["source"], r["line"], r["form"].split("/")[-1].split()[-1])
    for n, r in enumerate(read_csv(ETC / "verb_forms_without_page.csv"), 2):
        if r["Date"] >= "2026-12-21":
            check("verb_forms_without_page.csv", n, r["Source"], r["Line"], r["Form"].split()[-1])
    report(bad, "found forms not on their cited line")


# the teacher's Italian has an irregular past of the verb, which no stem matches
KNOWN_IRREGULAR = {"scurlà": "scosse (scuotere)", "romp": "ruppe (rompere)", "riess": "riesco (riuscire)"}


def test_words_from_texts_pass_the_confidence_test():
    """2026-12-21 (owner: every word used at least once, with a confidence test). A word taken from the
    course's translated sentences goes in etc/words_from_texts.csv only when its meaning is certain from the
    text: Confidence high, and one of its Italian words (the same first letters: four, or all but the last of a shorter word; accents ignored) is in the
    teacher's Italian beside the cited line (four lines before it to one after) or in the Italian of a pair
    holding the word (raw/extracted/extracted_pairs.csv: the Dante cantos are aligned from another file). Everything else, medium or
    low, goes to etc/words_to_check.csv with its reason, for the owner: no word is left out silently.
    Rows from 2026-12-21 on; needs the private raw/ submodule for the text."""
    import re
    import unicodedata
    from conftest import PRIVATE, read_csv
    text_dir = PRIVATE / "lesson_text"
    if not text_dir.is_dir():
        pytest.skip("raw/ submodule not present")

    def plain(s):
        return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))
    cache, bad = {}, []
    pairs = read_csv(PRIVATE / "extracted_pairs.csv")
    # a verb whose infinitive is predicted (burdegà †) is found as the form in verb_forms_without_page.csv
    conjugated = {}
    for r in read_csv(ETC / "verb_forms_without_page.csv"):
        conjugated.setdefault(r["Headword"], []).append(r["Form"])
    for n, r in enumerate(read_csv(ETC / "words_from_texts.csv"), 2):
        if r["Date"] < "2026-12-21":
            continue
        if r["Confidence"] != "high":
            bad.append(f"etc/words_from_texts.csv:{n} {r['Form']!r}: Confidence {r['Confidence']!r}, not high")
            continue
        path = text_dir / f"{r['Source']}.txt"
        if not path.exists():
            bad.append(f"etc/words_from_texts.csv:{n} {r['Form']!r}: no text for {r['Source']}")
            continue
        lines = cache.setdefault(r["Source"], path.read_text(encoding="utf-8").split("\n"))
        i = int(r["Line"]) - 1
        text = " ".join(lines[max(0, i - 4):i + 2])
        # and the Italian of the pairs that hold the word (the Dante cantos are aligned from another file)
        found = plain((r["Plural"] or r["Feminine"] or " ".join(conjugated.get(r["Form"], [])))
                      if r.get("Headword_Basis") == "inferred" else r["Form"]).split()
        if found:
            text += " " + " ".join(p["italian"] for p in pairs if p["source"] == r["Source"]
                                   and found[-1] in re.findall(r"[^\W\d_]+", plain(p["dialect"])))
        near = set(re.findall(r"[^\W\d_]+", plain(text)))
        def alike(a, b):            # mese and mesi, sbaglio and sbagli, pregare and prego, accendere and accese
            n = 0
            while n < min(len(a), len(b)) and a[n] == b[n]:
                n += 1
            return n >= max(3, min(4, len(a) - 1, len(b) - 1))
        wanted = [w for w in re.findall(r"[^\W\d_]+", plain(r["Italian"])) if len(w) >= 3]
        if r["Form"] in KNOWN_IRREGULAR:
            continue
        if wanted and not any(alike(w, x) for w in wanted for x in near if len(x) >= 3):
            bad.append(f"etc/words_from_texts.csv:{n} {r['Form']!r}: Italian {r['Italian']!r} not beside line {r['Line']}")
    for n, r in enumerate(read_csv(ETC / "words_to_check.csv"), 2):
        if r["Confidence"] not in ("medium", "low") or not r["Reason"].strip():
            bad.append(f"etc/words_to_check.csv:{n} {r['Form']!r}: needs Confidence medium/low and a reason")
    report(bad, "words failing the confidence test")


def test_every_word_of_the_texts_is_accounted_for():
    """2026-12-21 (owner: never leave a word out silently): every word of three letters or more in the dialect of
    the canonical documents' translated sentences is a form of a Rögn entry (headword, plural, feminine,
    variant or verb form), or a row of etc/words_from_texts.csv, words_to_check.csv (with its reason) or
    words_left_out.csv (with its reason), or a verb form in etc/verb_forms_*.csv. A word inside a longer
    headword does not count (bel of bel temp, laur of laur / loiro): tool_words_from_texts.py's known_forms()
    counted those, and hid 83 words (temp, machina, dòna, pagüra …) and 193 more (che, vialtri,
    futugrafii …) from the review. People's names are in the private raw/extracted/min1_people_left_out.txt.
    Needs the private raw/ submodule; skipped without it."""
    import re
    from conftest import CLDF, PRIVATE, read_csv
    if not (PRIVATE / "extracted_pairs.csv").exists():
        pytest.skip("needs the private extraction in raw/extracted/")
    import tool_words_from_texts as tool
    plain = tool.plain

    def parts(s):
        return [plain(w) for w in re.split(r"[\s/,()'’]+", s or "") if w]

    def one(s):                                  # a single word (not a longer headword's part)
        p = parts(s)
        return p if len(p) == 1 else []

    have, rogn = set(), set()
    for e in read_csv(CLDF / "entries.csv"):
        if e["Language_ID"] == "rogn" and e["Status"] != "rejected":
            rogn.add(e["ID"])
            have.update(one(e["Headword"]))
            for col in ("Feminine", "Plural"):
                for alt in (e.get(col) or "").split("/"):
                    have.update(one(alt))
    have.update(w for v in read_csv(CLDF / "variants.csv") if v["Entry_ID"] in rogn for w in one(v["Form"]))
    for p in read_csv(CLDF / "paradigms.csv"):
        if p["Entry_ID"] in rogn:
            have.update(parts(alt)[-1] for alt in p["Form"].split("/") if parts(alt))
    for name, cols in (("words_to_check", ("Form",)), ("words_left_out", ("Form",)),
                       ("words_from_texts", ("Form", "Plural", "Feminine"))):
        have.update(plain(r[c].replace("†", "").strip()) for r in read_csv(ETC / f"{name}.csv") for c in cols if r.get(c))
    for name, col in (("verb_forms_from_texts", "form"), ("verb_forms_without_page", "Form")):
        have.update(parts(r[col])[-1] for r in read_csv(ETC / f"{name}.csv") if parts(r[col]))
    have.update(plain(w) for r in read_csv(ETC / "spelling_variants.csv") for w in r["Variants"].split(";"))
    people = PRIVATE / "min1_people_left_out.txt"
    if people.exists():
        have.update(plain(w) for w in people.read_text(encoding="utf-8").split())
    missing = {}
    for p in read_csv(tool.extraction("extracted_pairs.csv")):
        if p["canonical"] == "yes" and p["kind"] == "expression":
            for w in tool.words(p["dialect"]):
                if len(w) >= 3 and plain(w) not in have:
                    missing.setdefault(plain(w), f"{w!r}: {p['source']} line {p['line']}")
    report(sorted(missing.values()), "words of the texts in no entry and on no list")
