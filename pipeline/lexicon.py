"""Build the CLDF dataset (../cldf) from raw/ and etc/, and read it back for the pages.

Called by cldfbench (../cldfbench_rogn.py, `cldfbench makecldf`) on every build, so the dataset is always
regenerated from the sources plus the curation in etc/. It is never edited by hand: a decision about a
row goes in etc/decisions.csv (see apply_decisions below and etc/README.md).
"""
import csv, re, unicodedata
from collections import defaultdict

from pycldf import Dataset, Source

import step4_build_pages as pages
import grammar
import noun_plurals
import feminine
import verb_conjugator as conj
from paths import RAW, ETC, CLDF, DATA, TEXT

METADATA = CLDF / "Dictionary-metadata.json"
DAGGER = " †"
TERMS = "http://cldf.clld.org/v1.0/terms.rdf#"

LOMBARD = ("lomb1257", "lmo")
LANGUAGES = [  # ID, Name, Glottocode, ISO 639-3, description, short label used on the pages
    ("rogn", "Lombard: Rögn (Arogno)", *LOMBARD, "The dialect of the course, Lugano district", "Rögn"),
    ("basso-ceresio", "Lombard: Basso Ceresio", *LOMBARD, "Gaggini's glossary", "Basso Ceresio"),
    ("mendrisiotto", "Lombard: Mendrisiotto", *LOMBARD, "", "Mendrisiotto"),
    ("lumino", "Lombard: Lumino (Bellinzonese)", *LOMBARD, "", "Lumino (Bellinzonese)"),
    ("giubiasco", "Lombard: Giubiasco", *LOMBARD, "", "Giubiasco"),
    ("lugano-old", "Lombard: Lugano, older printed texts", *LOMBARD, "Paul e Ghita a Lügan", "Lugano (old printed play)"),
    ("ticinese", "Lombard: Ticino, variety not identified", *LOMBARD, "Sources whose variety is not yet known", ""),
    ("ita", "Italian", "ital1282", "ita", "Meta-language: sense descriptions and translations", None),
    ("eng", "English", "stan1293", "eng", "Meta-language: added translations", None),
]
LABEL = {l[0]: l[5] for l in LANGUAGES}
VARIETY_OF = {"Rögn": "rogn", "Rögn (Arogno)": "rogn", "Basso Ceresio": "basso-ceresio",
              "Mendrisiotto": "mendrisiotto", "Lumino (Bellinzonese)": "lumino", "Giubiasco": "giubiasco",
              "Lugano (old printed play)": "lugano-old"}
# Authors of documents not by the teacher, as in ATTRIBUTIONS.md. Keyed by the document's title:
# its file name without the date prefix (2024-03-05-1249-) and extension, so every version of a
# document gets its author (see doc_title()).
AUTHORS = {
    "Dizionario con filastrocche di R. Gaggini": "Gaggini, Raffaele",
    "dialett-poesia-Spartaco-Arigoni": "Arigoni, Spartaco",
    "NUVANT'ANN": "Tantardini, Celso",
    "Piove governo ladro di Fausto Boffi": "Boffi, Fausto",
    "Filatrocca di Carlino": "Delucchi, Mario",
    "GP Lavelli 2x": "Lavelli, G. P.",
    "dal dialett a l'italian": "Pescia, Giuseppe",
    "Giuseppe Cerutti": "Cerutti, Giuseppe",
    "CDE_come_si_scrive_in_dialetto": "{Centro di dialettologia e di etnografia}",
}


def doc_title(name):
    """A source file's name without its date prefix (2024-03-05-1249- or 2024-03-05-) and extension."""
    return re.sub(r"^\d{4}-\d{2}-\d{2}-(\d{4}-)?", "", re.sub(r"\.(docx|pdf|txt)$", "", name))
STATUS = {
    "entries": "accepted|pending|inferred|rejected",
    "senses": "attested|supplied|confirmed|pending|rejected",
    "examples": "accepted|pending|rejected",
    "variants": "accepted|pending|typo|rejected",
    "paradigms": "attested|inferred|rejected",
}
UNSURE = {"direction?": "direction", "split?": "split", "pairing?": "pairing", "meaning?": "meaning"}
SUPPLIED_NOTE = "Italian and English supplied; the lesson gives the dialect only"
CONFIRMED_NOTE = "Italian and English supplied (the lesson gives the dialect only) and confirmed by the owner"
NO_ITALIAN_NOTE = "the source gives no Italian; the English is shown in brackets"
TABLE_OF = {"entries.csv": "EntryTable", "senses.csv": "SenseTable", "examples.csv": "ExampleTable",
            "languages.csv": "LanguageTable", "contributions.csv": "ContributionTable", "media.csv": "MediaTable"}
# What kind of expression a row is: set per document in etc/lesson_sources.csv (column genre), or per
# expression in etc/expression_topics.csv. Texts are read in order; the others are grouped by topic.
# `grammar`: the numbered examples of the grammar (etc/grammar_examples.csv), shown only there.
GENRES = ("phrase", "saying", "exercise", "text", "grammar")


def slug(text, limit=48):
    s = unicodedata.normalize("NFD", str(text).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:limit].strip("-") or "x"


class Ids:
    """Readable, unique IDs matching CLDF's [a-zA-Z0-9_-]+."""
    def __init__(self, used=()):
        self.used = set(used)

    def make(self, base):
        base, n = slug(base), 2
        out = base
        while out in self.used:
            out, n = f"{base}-{n}", n + 1
        self.used.add(out)
        return out


# ------------------------------------------------------------------ sources
def source_key(name):
    if name == "notes_added_by_hand.csv":
        return "owner-notes"
    if name.startswith("Rosetta Stone"):
        return "owner-spreadsheet"
    return slug(re.sub(r"\.(docx|pdf|txt)$", "", name), 60)


def bib_entry(name, lesson_meta):
    meta = lesson_meta.get(name, {})
    fields = {"title": doc_title(name), "note": f"raw/{name}"}
    if name.startswith("Rosetta Stone"):
        fields["title"] = "Rosetta Stone: English, Italian, Ticino dialect (owner's own spreadsheet)"
    elif name == "notes_added_by_hand.csv":
        fields["title"] = "Vocabulary from the owner's handwritten course notes"
    elif meta.get("canonical") == "yes":
        fields.update(author="Casellini, Guido", howpublished="Cors da dialett da Rögn, course material")
    if doc_title(name) in AUTHORS:
        fields["author"] = AUTHORS[doc_title(name)]
    year = re.match(r"(20\d\d)-", name)
    if year:
        fields["year"] = year.group(1)
    return Source("misc", source_key(name), **fields)


def cite(name, line=None):
    k = source_key(name)
    return f"{k}[l.{line}]" if line not in (None, "", "0", 0) else k


# ------------------------------------------------------------------ candidates: what the lessons say today
def candidates():
    """Rows in CLDF shape, with provisional IDs, from everything steps 1-2 and etc/ provide."""
    uniq, tables, eng = pages.assemble()
    lesson_meta = {r["file"]: r for r in pages.read(ETC / "lesson_sources.csv")}
    files = set()
    ids = {t: Ids() for t in ("entries", "senses", "examples", "variants", "paradigms")}
    entries, senses, examples, variants, paradigms = {}, [], [], [], []
    by_key = {}

    def entry_for(headword, language, verb=False, **extra):
        # homographs stay apart: the verb `vert` (to open) is not the colour `vert` (green)
        k = (pages.key(headword), language, "verb" if verb else "")
        if k not in by_key:
            eid = ids["entries"].make(headword if language == "rogn" else f"{headword}-{language}")
            by_key[k] = eid
            entries[eid] = {"ID": eid, "Language_ID": language, "Headword": headword, "Part_Of_Speech": None,
                            "Variant_Of": None, "Feminine_Of": None, "Base_Verb": None, "Conjugation_Class": None, "Auxiliary": None,
                            "Gender": None, "Plural": None, "Feminine": None, "Feminine_Status": None,
                            "Masculine_Status": None, "Headword_Status": None, "Status": "accepted",
                            "Comment": None, "Note": None, "Note_English": None, "Source": []}
        e = entries[by_key[k]]
        for f, v in extra.items():
            if v:
                e[f] = v
        return e

    def add_source(row, ref):
        if ref not in row["Source"]:
            row["Source"].append(ref)

    # verbs first: they own their headwords
    verb_rows = pages.read(DATA / "extracted_verb_forms.csv")
    manual = {pages.key(r["italian"]): r for r in pages.read(ETC / "verb_details.csv")}
    seen_at = defaultdict(list)

    def as_shown(v):
        name = manual.get(pages.key(v["italian"]), {}).get("merge_into") or v["italian"]
        return pages.key(pages.shown_form(name, v["tense"], v["form"], manual))
    for v in verb_rows:
        seen_at[(v["tense"], v["person"], as_shown(dict(v, italian=v["verb_italian"])))].append(cite(v["source"], v["line"]))
        files.add(v["source"])
    confirmed = {}                                            # forms the owner has confirmed (no document)
    for v in pages.read(ETC / "verb_forms_from_texts.csv"):     # forms found in running text, where noted
        if v.get("source") and v.get("basis") == "attested":
            seen_at[(v["tense"], v["person"], as_shown(v))].append(cite(v["source"], v["line"]))
            files.add(v["source"])
        elif v.get("basis") == "confirmed":
            confirmed[(pages.key(v["italian"]), v["tense"], v["person"], as_shown(v))] = "confirmed by the owner"
    aux_essere = {pages.key(r["italian"]): r.get("aux") == "essere" for r in pages.read(ETC / "verb_details.csv")}
    for name in sorted(tables):
        t = tables[name]
        head = t["dialect"][0] if t["dialect"] else name
        grid = t["grid"]
        aux = "ves" if re.match(r"(ma )?(sum|ta se|l’è)\b", grid["passato prossimo"]["1s"][0]) else "vegh"
        if grid["passato prossimo"]["1s"][0] == "–":    # no compound tense to read it from: the general rule
            head_word = head.split()[0]
            aux = "ves" if aux_essere.get(pages.key(name)) or (head_word.endswith("ss") or
                                                                head_word.endswith("as") and len(head_word) > 3) else "vegh"
        e = entry_for(head, "rogn", verb=True, Part_Of_Speech="verb", Conjugation_Class=t["class"].split(":")[0],
                      Auxiliary=aux, Status="inferred" if t["basis"] == "inferred" else "accepted",
                      Comment=t.get("evidence") or None)
        for f in t["sources"]:
            add_source(e, cite(f))
            files.add(f)
        for form in t["dialect"][1:]:
            variants.append({"ID": ids["variants"].make(f"{e['ID']}-{form}"), "Entry_ID": e["ID"], "Form": form,
                             "Kind": "spelling", "Status": "accepted", "Comment": None, "Source": list(e["Source"])})
        for i, italian in enumerate([name] + t["aliases"]):
            en = eng.get(pages.key(italian))
            senses.append({"ID": ids["senses"].make(f"{e['ID']}-{italian}"), "Entry_ID": e["ID"],
                           "Description": italian, "Description_English": pages.to_verb(en) or None,
                           "Status": "attested", "Unsure_About": None,
                           "Comment": f"Italian synonym of {name}" if i else None, "Source": list(e["Source"])})
        for tense in pages.ALL_TENSES:
            for person, (form, inferred) in grid[tense].items():
                if form == "–":
                    continue
                # a cell with several forms (u dormii / u dörmii) cites the documents of each
                src = [] if inferred else sorted({c for f in (form, *form.split(" / "))
                                                  for c in seen_at.get((tense, person, pages.key(f)), [])})[:4]
                paradigms.append({"ID": ids["paradigms"].make(f"{e['ID']}-{tense}-{person}"), "Entry_ID": e["ID"],
                                  "Tense": tense, "Person": person if person != "-" else None, "Form": form,
                                  "Status": "inferred" if inferred else "attested",
                                  "Comment": None if inferred else confirmed.get((pages.key(name), tense, person, pages.key(form))),
                                  "Source": src})

    for p in uniq:
        files.add(p["source"])
        language = VARIETY_OF.get(p.get("variety") or "") or \
            VARIETY_OF.get(lesson_meta.get(p["source"], {}).get("variety", "")) or "ticinese"
        ref = cite(p["source"], p["line"])
        # a translation aligned with its Italian original (etc/parallel_texts.csv) cites both documents
        refs = [ref] + ([cite(p["italian_source"], p.get("italian_line"))] if p.get("italian_source") else [])
        if p.get("italian_source"):
            files.add(p["italian_source"])
        unsure = UNSURE.get(p["check"]) if p["check"] else None
        if p["kind"] == "expression":
            examples.append({"ID": ids["examples"].make(f"{p['source'][:24]}-{p['line']}"), "Language_ID": language,
                             "Primary_Text": unquote(p["dialect"]), "Translated_Text": unquote(p["italian"]),
                             "Meta_Language_ID": "ita", "Translated_Text_English": unquote(p["english"]) or None,
                             "Status": "pending" if unsure else "accepted", "Unsure_About": unsure,
                             "Comment": p["note"] or None, "Source": refs})
            continue
        # a word pair whose Italian is one of a verb's infinitives belongs to that verb ("andare = na"), and so
        # does one marked "verb" (by the lesson or in etc/pair_corrections.csv): a further meaning of that verb
        # (esclamare = vosà o vusà, from the owner's notes)
        vk = (pages.key(p["dialect"]), language, "verb")
        verb_entry = entries.get(by_key.get(vk))
        is_verb_sense = verb_entry and ((p.get("note") or "").strip() == "verb" or any(
            s["Entry_ID"] == verb_entry["ID"] and pages.key(s["Description"]) == pages.key(p["italian"])
            for s in senses))
        e = verb_entry if is_verb_sense else entry_for(p["dialect"], language)
        if unsure:
            e["Status"] = "pending"
        add_source(e, ref)
        italian, missing = p["italian"], not p["italian"].strip()
        if missing:
            italian = f"[{p['english'] or '?'}]"             # "[?]": neither Italian nor English is known
        if any(s["Entry_ID"] == e["ID"] and pages.key(s["Description"]) == pages.key(italian) for s in senses):
            continue
        senses.append({"ID": ids["senses"].make(f"{e['ID']}-{italian}"), "Entry_ID": e["ID"], "Description": italian,
                       "Description_English": p["english"] or None,
                       "Status": ("confirmed" if p.get("confirmed") else "supplied") if p.get("supplied") else
                                 ("pending" if unsure or missing else "attested"),
                       "Unsure_About": unsure or ("meaning" if missing else None),     # meaning: no Italian given
                       "Comment": (CONFIRMED_NOTE if p.get("confirmed") else SUPPLIED_NOTE) if p.get("supplied") else (p["note"] or NO_ITALIAN_NOTE) if missing else (p["note"] or None),
                       "Source": [ref]})
    bib = [bib_entry(f, lesson_meta) for f in sorted(files)]
    return {"entries.csv": list(entries.values()), "senses.csv": senses, "examples.csv": examples,
            "variants.csv": variants, "paradigms.csv": paradigms}, bib


# ------------------------------------------------------------------ the dataset
def configure(ds):
    """Declare everything beyond the Dictionary module's defaults in the metadata: components, added
    columns, the allowed Status values and the foreign keys. ds is the writer's pycldf Dataset."""
    source = {"name": "Source", "propertyUrl": TERMS + "source", "separator": ";", "datatype": "string"}
    comment = {"name": "Comment", "propertyUrl": TERMS + "comment", "datatype": "string"}
    status = lambda t: {"name": "Status", "datatype": {"base": "string", "format": STATUS[t]}}
    unsure = {"name": "Unsure_About", "datatype": {"base": "string", "format": "direction|split|pairing|meaning"},
              "dc:description": "What the extraction was unsure about when it marked the row pending"}
    rid = {"name": "ID", "required": True, "propertyUrl": TERMS + "id",
           "datatype": {"base": "string", "format": "[a-zA-Z0-9_\\-]+"}}
    entry_ref = {"name": "Entry_ID", "required": True, "propertyUrl": TERMS + "entryReference"}
    form = {"name": "Form", "required": True, "propertyUrl": TERMS + "form"}
    ds.properties.update({
        "dc:title": "Lexicon of the dialect of Rögn (Arogno), Ticino",
        "dc:description": "Dialect entries, senses (Italian with English), examples and verb paradigms from "
                          "the course Cors da dialett da Rögn and related texts. See README.md.",
        "dc:creator": "Michael Maguire",
        "dc:contributor": "Guido Casellini (course material) and the other authors listed in ATTRIBUTIONS.md",
    })
    ds.add_component("LanguageTable", {"name": "Description", "propertyUrl": TERMS + "description", "datatype": "string"})
    ds.add_component("ExampleTable",
                     {"name": "Translated_Text_English", "datatype": "string",
                      "dc:description": "English translation, added; Translated_Text is the Italian"},
                     status("examples"), unsure, source)
    ds.add_columns("EntryTable",
                   {"name": "Variant_Of", "datatype": "string",
                    "dc:description": "ID of the main entry when this entry is a regional variant of it"},
                   {"name": "Feminine_Of", "datatype": "string",
                    "dc:description": "For a feminine noun of a masculine/feminine pair (nona, nonu; cavala, caval): "
                                      "the ID of the masculine entry. Each is a word of its own, with its own senses, "
                                      "gender and plural. Not a CLDF term; from the Feminine_Of column of etc/nouns.csv"},
                   {"name": "Base_Verb", "datatype": "string",
                    "dc:description": "For a verb with a particle (na giò, tacà sü): the ID of the verb it is made from "
                                      "(na, tacà), whose page in Verbs/ lists it (owner, 2026-11-10). Its forms are "
                                      "those of that verb with the particle. Not a CLDF term; from the merge_into "
                                      "column of etc/verb_details.csv"},
                   {"name": "Conjugation_Class", "datatype": "string"},
                   {"name": "Gender", "datatype": {"base": "string", "format": "m|f"},
                    "dc:description": "Grammatical gender of a noun: m (masculine) or f (feminine). Not a CLDF term "
                                      "(CLDF has none for gender); from the article in the source, else the Italian, "
                                      "else etc/nouns.csv"},
                   {"name": "Plural", "datatype": "string",
                    "dc:description": "Plural of a noun. Not a CLDF term. From the source where it gives one, "
                                      "otherwise predicted from the course's patterns (corrections: etc/nouns.csv)"},
                   {"name": "Feminine", "datatype": "string",
                    "dc:description": "Feminine of an adjective. Not a CLDF term. From etc/parts_of_speech.csv, "
                                      "else predicted from the masculine (pipeline/feminine.py: bagnaa, bagnada)"},
                   {"name": "Feminine_Status", "datatype": {"base": "string", "format": "attested|inferred"},
                    "dc:description": "Whether the Feminine is a word found in a document's text (attested) or "
                                      "predicted (inferred, shown with †). Not a CLDF term"},
                   {"name": "Masculine_Status", "datatype": {"base": "string", "format": "attested|inferred"},
                    "dc:description": "For an adjective: inferred when the source gives only the feminine and the "
                                      "masculine headword comes from the Masculine column of etc/parts_of_speech.csv "
                                      "(shown with †). Not a CLDF term"},
                   {"name": "Headword_Status", "datatype": {"base": "string", "format": "attested|inferred"},
                    "dc:description": "inferred when the headword is predicted, not found in a document: a noun "
                                      "seen only in its Plural (its singular), a verb seen only conjugated (its "
                                      "infinitive); Headword_Basis of etc/words_from_texts.csv, shown with †. "
                                      "Adjectives use Masculine_Status. Not a CLDF term"},
                   {"name": "Auxiliary", "datatype": {"base": "string", "format": "ves|vegh"}},
                   status("entries"), comment,
                   {"name": "Note", "datatype": "string",
                    "dc:description": "A note for learners about the word (origin, usage), in Italian, from "
                                      "etc/notes.csv. Not a CLDF term. A closing † marks a note Claude worked out "
                                      "rather than one the course or the owner gives. Comment, by contrast, records "
                                      "where the entry's data came from"},
                   {"name": "Note_English", "datatype": "string",
                    "dc:description": "English translation of Note"},
                   source)
    ds.add_columns("SenseTable",
                   {"name": "Description_English", "datatype": "string",
                    "dc:description": "English translation of the Description, which is in Italian"},
                   status("senses"), unsure, comment, source)
    ds.add_columns("SenseTable",
                   {"name": "Example_IDs", "propertyUrl": TERMS + "exampleReference", "separator": ";",
                    "dc:description": "Expressions that use this word in this sense (found automatically: the "
                                      "dialect word in the expression and its Italian in the translation)"})
    # the TextCorpus pattern (https://github.com/cldf/cldf/tree/master/modules/TextCorpus): every expression
    # points to the document it comes from (a contribution) and its place there
    ds.add_component("ContributionTable",
                     {"name": "Genre", "datatype": {"base": "string", "format": "|".join(GENRES)},
                      "dc:description": "What the document mostly holds; an expression may override it"},
                     source)
    ds.add_table("topics.csv", rid,
                 {"name": "Name_Dialect", "datatype": "string",
                  "dc:description": "Rögn name of the topic, composed by Claude from words of the course; "
                                    "† marks a word not found in any course document"},
                 {"name": "Name", "required": True, "propertyUrl": TERMS + "name", "dc:description": "Italian name of the topic"},
                 {"name": "Name_English", "datatype": "string"}, primaryKey=["ID"])
    ds.add_columns("ExampleTable",
                   {"name": "Contribution_ID", "propertyUrl": TERMS + "contributionReference"},
                   {"name": "Position", "propertyUrl": TERMS + "position", "datatype": "integer",
                    "dc:description": "Line of the expression in its document (pipeline/cache/lesson_text)"},
                   {"name": "Genre", "datatype": {"base": "string", "format": "|".join(GENRES)}},
                   {"name": "Topic_ID", "dc:description": "What the expression is about (etc/expression_topics.csv); "
                                                         "blank for texts, which are read in order"})
    ds.add_foreign_key("ExampleTable", "Topic_ID", "topics.csv", "ID")
    # the grammar's chapters (CLDF Markdown, Italian and English side by side), copied to cldf/grammar/
    ds.add_component("MediaTable")
    ds.add_foreign_key("EntryTable", "Variant_Of", "EntryTable", "ID")
    ds.add_foreign_key("EntryTable", "Feminine_Of", "EntryTable", "ID")
    ds.add_foreign_key("EntryTable", "Base_Verb", "EntryTable", "ID")
    ds.add_table("variants.csv", rid, entry_ref, form,
                 {"name": "Kind", "datatype": {"base": "string", "format": "spelling|typo|ocr-error|article"}},
                 status("variants"), comment, source, primaryKey=["ID"])
    ds.add_table("paradigms.csv", rid, entry_ref, {"name": "Tense", "required": True},
                 {"name": "Person", "datatype": {"base": "string", "format": "1s|2s|3s|1p|2p|3p"}},
                 form, status("paradigms"), comment, source, primaryKey=["ID"])


QUOTED = re.compile(r'^\s*([«“"])([^«»“”"]*)([»”"])\s*$')


def unquote(text):
    """'«Dài, ta spéci l’ann che vegn!»' -> 'Dài, ta spéci l’ann che vegn!': quotation marks around a whole
    expression add nothing (most are written without). Quotes inside the text are kept."""
    m = QUOTED.match(text or "")
    return m.group(2).strip() if m else text


def fold_entry(rows, e, target, kind, status, note, vids, same=None):
    """Fold entry e into target: its sources, senses and variants move over, and e's headword is kept in
    variants.csv with the given Kind and Status. A sense the target already has (same(description) equal)
    is kept but rejected as a duplicate."""
    S, V = rows["senses.csv"], rows["variants.csv"]
    same = same or pages.key
    target["Source"] = list(dict.fromkeys((target["Source"] or []) + (e["Source"] or [])))
    have = {same(s["Description"]) for s in S if s["Entry_ID"] == target["ID"]}
    for s in S:
        if s["Entry_ID"] == e["ID"]:
            if same(s["Description"]) in have:
                s["Status"], s["Comment"] = "rejected", f"duplicate of a sense of {target['ID']}"
            s["Entry_ID"] = target["ID"]
    for v in V:
        if v["Entry_ID"] == e["ID"]:
            v["Entry_ID"] = target["ID"]
    twin = next((v for v in V if v["Entry_ID"] == target["ID"] and pages.key(v["Form"]) == pages.key(e["Headword"])), None)
    if twin:                                                   # the target already has this form: add the sources
        twin["Source"] = list(dict.fromkeys((twin["Source"] or []) + (e["Source"] or [])))
        twin["Comment"] = twin["Comment"] or note
    elif pages.key(e["Headword"]) != pages.key(target["Headword"]):   # moved to another variety unchanged: no new form
        V.append({"ID": vids.make(f"{target['ID']}-{e['Headword']}"), "Entry_ID": target["ID"], "Form": e["Headword"],
                  "Kind": kind, "Status": status, "Comment": note, "Source": e["Source"]})
    rows["entries.csv"].remove(e)


# ------------------------------------------------------------------ nouns
# A dialect article at the start of a headword: ul/un, la/na, l'/un, l'/n', al, la, i ... (the lesson tables
# write nouns with both articles to show the gender).
ARTICLE = re.compile(r"^(?:(?:al|ul|el|la|i|un|na|una)(?:/(?:un|na|una|n['’]))?\s+|l['’](?:/(?:n['’]|una?\s+))?\s*|['‘’][ln]\s+)", re.I)
GENDER_OF_ARTICLE = {"al": "m", "ul": "m", "el": "m", "un": "m", "'l": "m", "'n": "m", "l'/un": "m",
                     "la": "f", "na": "f", "una": "f", "l'/n'": "f", "l'/una": "f"}
IT_GENDER = re.compile(r"^(?:(?P<m>il|lo|un|uno|i|gli)|(?P<f>la|una|le|un['’]))(?:/\S+)?\s", re.I)
EN_ARTICLE = re.compile(r"^(?:the/an?|the|an?)\s+", re.I)
PLURAL_NOTE = re.compile(r"^i\s+([^;]+?)\s*(?:;\s*(.+))?$")          # lesson 6 notes: 'i purcei', 'i gai; canta'


def _article_gender(article):
    a = re.sub(r"\s+", "", article.lower()).replace("’", "'")
    return GENDER_OF_ARTICLE.get(a) or GENDER_OF_ARTICLE.get(a.split("/")[0])


def _strip_articles(form):
    """'al bagat / al sciavatin' -> 'bagat / sciavatin': the article off each alternative."""
    rest = ARTICLE.sub("", form, count=1)                       # the leading pair first: 'ul/un piöcc'
    return " / ".join(ARTICLE.sub("", part).strip() for part in re.split(r"\s*/\s*(?=\S)", rest))


def noun_forms(rows):
    """Nouns get their bare citation form as headword, with Part_Of_Speech 'noun', a Gender and a Plural.

    A leading article is the article of a noun when it is a pair (ul/un, la/na: never a clitic) or when one
    of the senses' Italian starts with an article too; otherwise it is a clitic and the headword is left
    alone ('al piöf' = piove: 'al' is the subject clitic of the verb). The gender comes from the article
    (ul, al, un: m; la, na: f), or for an article that does not show it (l', i) from the Italian. The plural
    comes from the headword ('al tecc / i tecc', 'la poma – i pomm') or a lesson 6 note ('i purcei').
    etc/nouns.csv marks further nouns (bare headwords) and overrides gender and plural. The original form
    stays in variants.csv as Kind `article`; entries that become the same word are merged (a Ticinese
    entry into the Rögn one when the two differed only by the article: 'piöcc' and 'ul/un piöcc').
    Runs after the decisions, so a decision always applies to the entry it names. Returns a summary."""
    E, S, V = rows["entries.csv"], rows["senses.csv"], rows["variants.csv"]
    vids = Ids(v["ID"] for v in V)
    curated = {(r["Language_ID"], pages.key(r["Form"])): r for r in pages.read(ETC / "nouns.csv")}
    # the nouns of etc/words_from_texts.csv, with their gender (and a plural where the texts show one)
    for r in pages.read(ETC / "words_from_texts.csv"):
        if r["Part_Of_Speech"] == "noun":
            curated.setdefault((r["Language_ID"], pages.key(r["Form"])),
                               {"Form": r["Form"], "Gender": r["Gender"], "Plural": r["Plural"], "Feminine_Of": "",
                                "Headword_Basis": r.get("Headword_Basis") or ""})
    senses = defaultdict(list)
    for x in S:
        if x["Status"] != "rejected":
            senses[x["Entry_ID"]].append(x)
    stripped, used = set(), set()
    for e in E:
        if e["Status"] == "rejected" or e["Part_Of_Speech"] == "verb":
            continue
        mine = senses[e["ID"]]
        cur = curated.get((e["Language_ID"], pages.key(e["Headword"])))
        m = ARTICLE.match(e["Headword"])
        if m and not ("/" in m.group(0) or cur or any(pages.IT_ARTICLE.match(x["Description"]) for x in mine)):
            m = None                                             # a clitic, not an article
        if m and re.match(r"[èéaà]\b", e["Headword"][m.end():]):
            m = None                                             # "l'è sofic", "l'a ...": clitic + verb
        if not (m or cur):
            continue
        if cur:
            used.add((e["Language_ID"], pages.key(e["Headword"])))
        original = e["Headword"]
        rest, plural = original, None
        pm = re.match(r"^(.*?\S)\s*(?:/|–|-)\s*i\s+(\S.*)$", original)
        if pm and ARTICLE.match(original):                       # 'al tecc / i tecc', 'la poma – i pomm'
            rest, plural = pm.group(1), pm.group(2).strip()
        rest = _strip_articles(rest) if m else rest
        if cur and cur.get("Plural"):                            # 'curtel/curtei', 'sedèla (sedèl)': the plural is not the headword
            singular = re.sub(rf"\s*(?:/|\()\s*{re.escape(cur['Plural'])}\s*\)?$", "", rest) or rest
            if singular != rest:                                 # and 'coltello/coltelli' has its plural too
                for x in mine:
                    for k in ("Description", "Description_English"):
                        if x.get(k) and x[k].count("/") == 1:
                            x[k] = x[k].split("/")[0].strip()
            rest = singular
        gender = _article_gender(m.group(0)) if m else None
        if not gender:
            g = next((IT_GENDER.match(x["Description"] + " ") for x in mine if IT_GENDER.match(x["Description"] + " ")), None)
            gender = (g and ("m" if g.group("m") else "f")) or None
        for x in mine:
            note = PLURAL_NOTE.match(x["Comment"] or "")
            if note and m:
                plural, x["Comment"] = plural or note.group(1).strip(), note.group(2)
            if m and pages.IT_ARTICLE.match(x["Description"]):
                x["Description"] = re.split(r"\s+[–-]\s+", pages.IT_ARTICLE.sub("", x["Description"]))[0].strip()
                if x["Description_English"]:
                    x["Description_English"] = re.split(r"\s+[–-]\s+", EN_ARTICLE.sub("", x["Description_English"]))[0].strip()
        if cur:
            gender = cur.get("Gender") or gender
            plural = cur.get("Plural") or plural
            if (cur.get("Feminine_Of") or "").strip():
                e["Feminine_Of"] = cur["Feminine_Of"].strip()       # a headword until link_feminine_nouns()
        e.update(Headword=rest, Part_Of_Speech="noun", Gender=gender, Plural=plural)
        if cur and cur.get("Headword_Basis") == "inferred":
            # the documents show only the plural (sctradin): the singular headword is predicted, shown with †
            # (owner, 2026-12-21: such words are never left out)
            e["Headword_Status"] = "inferred"
        if pages.key(rest) != pages.key(original):
            V.append({"ID": vids.make(f"{e['ID']}-{original}"), "Entry_ID": e["ID"], "Form": original,
                      "Kind": "article", "Status": "accepted", "Comment": "the form written in the source",
                      "Source": e["Source"]})
            stripped.add(e["ID"])

    # entries that are now the same word. A bare word that etc/parts_of_speech.csv types as something
    # other than a noun is a homograph, not the noun written without its article: the adjective frecc
    # (freddo) stays apart from the noun al frecc (il freddo), as the verb vert stays apart from the colour.
    typed = {(r["Language_ID"], pages.key(r["Headword"])) for r in pages.read(ETC / "parts_of_speech.csv")
             if r["Part_Of_Speech"].strip() != "noun"} if (ETC / "parts_of_speech.csv").exists() else set()
    bare_it = lambda d: pages.plain(pages.bare(d or ""))
    groups = defaultdict(list)
    for e in E:
        if e["Status"] != "rejected" and e["Part_Of_Speech"] != "verb":
            other = e["Part_Of_Speech"] != "noun" and (e["Language_ID"], pages.key(e["Headword"])) in typed
            groups[(pages.key(e["Headword"]), other)].append(e)
    merged = []
    for group in groups.values():
        group.sort(key=lambda e: (e["Language_ID"] != "rogn", e["ID"] not in stripped, e["ID"]))
        target = group[0]
        for e in group[1:]:
            if e["Language_ID"] == target["Language_ID"] or e["ID"] in stripped or target["ID"] in stripped:
                for k in ("Gender", "Plural", "Part_Of_Speech"):
                    target[k] = target.get(k) or e.get(k)
                fold_entry(rows, e, target, "article", "accepted",
                           f"the same word as {target['Headword']} (merged automatically)", vids, same=bare_it)
                merged.append((e["Headword"], target["Headword"]))
    # every noun gets a plural: the source's, else etc/nouns.csv's, else predicted (noun_plurals.py)
    predicted = 0
    for e in E:
        if e.get("Part_Of_Speech") == "noun" and not e.get("Plural"):
            e["Plural"], predicted = noun_plurals.predict(e["Headword"], e.get("Gender")), predicted + 1
    unused = [r["Form"] for k, r in curated.items() if k not in used]
    return {"nouns": sum(e.get("Part_Of_Speech") == "noun" for e in E), "stripped": len(stripped),
            "predicted": predicted,
            "merged": merged, "unused": unused}


def link_feminine_nouns(rows):
    """Feminine_Of: the masculine headword named in etc/nouns.csv becomes the ID of that entry (a noun of
    the same variety). Run after renumber_entries(), when IDs are final. Returns the names that matched none."""
    nouns = {(e["Language_ID"], pages.key(e["Headword"])): e["ID"] for e in rows["entries.csv"]
             if e["Part_Of_Speech"] == "noun" and e["Status"] != "rejected"}
    missing = []
    for e in rows["entries.csv"]:
        if e.get("Feminine_Of"):
            target = nouns.get((e["Language_ID"], pages.key(e["Feminine_Of"])))
            if not target:
                missing.append(f"{e['Headword']} -> {e['Feminine_Of']}")
            e["Feminine_Of"] = target
    return missing


def link_phrasal_verbs(rows):
    """Base_Verb: a Rögn entry whose headword is a verb with a particle named in etc/verb_details.csv (dialect
    with a particle, merge_into = the base verb's Italian) gets the ID of the base verb's entry, the verb with a
    table whose sense is that Italian (owner, 2026-11-10: na giò is shown on the page of na). Run after
    renumber_entries(). Returns the rows whose base verb has no entry."""
    manual = {pages.key(r["italian"]): r for r in pages.read(ETC / "verb_details.csv")}
    tabled = {p["Entry_ID"] for p in rows["paradigms.csv"]}
    verb_of = {}
    for s in rows["senses.csv"]:
        if s["Entry_ID"] in tabled and s["Status"] != "rejected":
            verb_of.setdefault(pages.key(s["Description"]), s["Entry_ID"])
    base_of, missing = {}, []
    for k, (base, _) in pages.phrasal_verbs(manual).items():
        if pages.key(base) not in verb_of:
            missing.append(f"{manual[k]['dialect']} -> {base}")
            continue
        for d in manual[k]["dialect"].split(" / "):
            base_of[pages.key(d)] = verb_of[pages.key(base)]
    for e in rows["entries.csv"]:
        if e["Language_ID"] == "rogn" and e["Status"] != "rejected" and pages.key(e["Headword"]) in base_of:
            e["Base_Verb"] = base_of[pages.key(e["Headword"])]
    return missing


def renumber_entries(rows):
    """IDs follow the headword ([a-zA-Z0-9_-]+, CLDF): after noun_forms() 'ul-un-piocc' becomes 'piocc'.
    References (senses, variants, paradigms, Variant_Of) follow."""
    E = rows["entries.csv"]
    ids = Ids()
    new = {}
    for e in sorted(E, key=lambda e: (e["Language_ID"] != "rogn", e["ID"])):
        base = e["Headword"] if e["Language_ID"] == "rogn" else f"{e['Headword']}-{e['Language_ID']}"
        if e["Part_Of_Speech"] == "verb":
            base = e["ID"]                                       # verb IDs name the verb pages: unchanged
        new[e["ID"]] = ids.make(base)
    for e in E:
        e["ID"] = new[e["ID"]]
        if e.get("Variant_Of"):
            e["Variant_Of"] = new.get(e["Variant_Of"], e["Variant_Of"])
    for t in ("senses.csv", "variants.csv", "paradigms.csv"):
        for r in rows.get(t, []):
            r["Entry_ID"] = new.get(r["Entry_ID"], r["Entry_ID"])


def apply_decisions(rows, decisions):
    """Apply etc/decisions.csv. One row per decision:

      Decision        typo | reject | accept | variant | correct
      Language_ID     variety of the form the decision is about (e.g. rogn, ticinese)
      Form            the headword as it appears in the data, or for an expression its dialect text
      Sense           optional: the Italian of one sense of the entry, to limit the decision to it
      Target_Form     typo/variant: the correct or main headword; correct: the corrected dialect
      Target_Language_ID   typo/variant: the variety the target belongs to, if different
      Italian, English     correct: the corrected Italian and English (blank = unchanged)
      Reason, Date    recorded in the Comment of the rows affected ("Claude inferred: …" when the
                      decision came from Claude's review rather than from the owner)

    typo     the form's entry is folded into the target entry (created if needed), and the form is kept
             in variants.csv with Kind and Status `typo`, so it is recognized but never shown.
    reject   the entry (or with Sense, that sense; or the expression) gets Status `rejected` and the
             reason; the pages leave it out.
    accept   a `pending` entry and its pending senses (or the expression) become accepted / attested.
    variant  same variety: the form becomes an accepted spelling in variants.csv of the target entry;
             other variety: the form's entry gets Variant_Of = the target entry, or if the target does
             not exist yet, is folded into a new target entry with the form kept as a spelling.
    correct  replaces the dialect, Italian and/or English of an entry's sense (all of them, or the one
             named in Sense) or of an expression, and marks it accepted.
    expression  the entry is an idiom, a saying or a sentence rather than a word: it leaves the dictionary
             and becomes an expression (examples.csv), its senses joined as the translation.
    Expressions (examples.csv) can be rejected, accepted or corrected; Form is then their dialect text.
    Returns the decisions that matched nothing, so they can be reported.
    """
    E, S, V, X = rows["entries.csv"], rows["senses.csv"], rows["variants.csv"], rows["examples.csv"]
    ids = Ids(e["ID"] for e in E)
    xids = Ids(x["ID"] for x in X)
    vids = Ids(v["ID"] for v in V)
    unmatched = []
    key = pages.key

    def find(form, language):
        return next((e for e in E if key(e["Headword"]) == key(form) and e["Language_ID"] == language), None)

    def find_example(form, language):
        return next((x for x in X if key(x["Primary_Text"]) == key(form) and x["Language_ID"] == language), None)

    for d in decisions:
        note = "; ".join(x for x in (d.get("Reason"), d.get("Date") and f"decided {d['Date']}") if x)
        kind = d["Decision"].strip().lower()
        e = find(d["Form"], d["Language_ID"])
        if e is None:
            x = find_example(d["Form"], d["Language_ID"]) if kind in ("reject", "accept", "correct") else None
            if x is None:
                unmatched.append(d)
            elif kind == "reject":
                x["Status"], x["Comment"] = "rejected", note
            else:                                         # the expression's own note stays as the page note
                x["Status"], x["Unsure_About"] = "accepted", None
                if kind == "correct":
                    for field, col in (("Primary_Text", "Target_Form"), ("Translated_Text", "Italian"),
                                       ("Translated_Text_English", "English")):
                        if (d.get(col) or "").strip():
                            x[field] = d[col].strip()
            continue
        mine = [s for s in S if s["Entry_ID"] == e["ID"]]
        if kind == "expression":
            live = [s for s in mine if s["Status"] != "rejected"] or mine
            english = [s["Description_English"] for s in live if s["Description_English"]]
            X.append({"ID": xids.make(e["ID"]), "Language_ID": e["Language_ID"], "Primary_Text": e["Headword"],
                      "Translated_Text": "; ".join(s["Description"] for s in live), "Meta_Language_ID": "ita",
                      "Translated_Text_English": "; ".join(english) or None,
                      "Status": "pending" if e["Status"] == "pending" else "accepted",
                      "Unsure_About": next((s["Unsure_About"] for s in live if s["Unsure_About"]), None)
                      if e["Status"] == "pending" else None,
                      "Comment": next((s["Comment"] for s in live if s["Comment"] and s["Comment"] not in
                                       (SUPPLIED_NOTE, NO_ITALIAN_NOTE)), None),
                      "Source": list(e["Source"] or [])})
            E.remove(e)
            S[:] = [s for s in S if s["Entry_ID"] != e["ID"]]
            V[:] = [v for v in V if v["Entry_ID"] != e["ID"]]
            continue
        if (d.get("Sense") or "").strip():
            mine = [s for s in mine if key(s["Description"]) == key(d["Sense"])]
            if not mine:
                unmatched.append(d)
                continue
        if kind == "reject" and (d.get("Sense") or "").strip():
            for s in mine:
                s["Status"], s["Comment"] = "rejected", note
        elif kind == "reject":
            e["Status"], e["Comment"] = "rejected", note
        elif kind == "accept":
            e["Status"], e["Comment"] = "accepted", note or e["Comment"]
            for s in mine:
                if s["Status"] == "pending":
                    s["Status"] = "attested"
        elif kind == "correct":
            if (d.get("Target_Form") or "").strip():
                e["Headword"] = d["Target_Form"].strip()
            e["Status"], e["Comment"] = "accepted", note
            for s in mine:
                if (d.get("Italian") or "").strip():
                    s["Description"] = d["Italian"].strip()
                    if s["Comment"] == NO_ITALIAN_NOTE:
                        s["Comment"] = None
                if (d.get("English") or "").strip():
                    s["Description_English"] = d["English"].strip()
                s["Status"], s["Unsure_About"] = "attested", None
        elif kind in ("typo", "variant"):
            language = d.get("Target_Language_ID") or d["Language_ID"]
            target = find(d["Target_Form"], language)
            if kind == "variant" and target and language != d["Language_ID"]:
                e["Variant_Of"], e["Comment"] = target["ID"], note
                continue
            if target is None:
                target = dict(e, ID=ids.make(d["Target_Form"] if language == "rogn" else f"{d['Target_Form']}-{language}"),
                              Headword=d["Target_Form"], Language_ID=language, Source=[], Comment=None)
                E.append(target)
            fold_entry(rows, e, target, "typo" if kind == "typo" else "spelling",
                       "typo" if kind == "typo" else "accepted", note, vids)
        else:
            unmatched.append(d)
    return unmatched


def make(writer):
    """cldfbench's cmd_makecldf: fill the writer with the whole dataset."""
    configure(writer.cldf)
    rows, bib = candidates()
    unmatched = apply_decisions(rows, pages.read(ETC / "decisions.csv"))
    nouns = noun_forms(rows)
    renumber_entries(rows)
    unlinked = link_feminine_nouns(rows)
    unbased = link_phrasal_verbs(rows)
    missing_spellings = add_spellings(rows)
    missing_notes = add_notes(rows)
    missing_pos = add_parts_of_speech(rows)
    missing_forms = add_forms_without_page(rows, bib)
    folded = fold_spellings(rows)
    verbs_in_english(rows)
    unsorted = place_examples(rows, bib)
    lesson_meta = {r["file"]: r for r in pages.read(ETC / "lesson_sources.csv")}
    grammar_warnings = grammar.cldf_rows(rows, bib, cite, bib_entry, lesson_meta, writer.cldf_spec.dir)
    link_examples(rows)
    # only the documents something cites: a story whose lines are not published is not listed either
    cited = {ref.split("[")[0] for rs in rows.values() for r in rs for ref in (r.get("Source") or [])
             if isinstance(r.get("Source"), list)}
    writer.cldf.add_sources(*sorted((b for b in bib if b.id in cited), key=lambda b: b.id))   # same order with or without raw/
    writer.objects["LanguageTable"] = [{"ID": i, "Name": n, "Glottocode": g, "ISO639P3code": iso, "Description": d}
                                       for i, n, g, iso, d, _ in LANGUAGES]
    for url, rs in rows.items():
        # topics keep the order of etc/topics.csv, which is the order of the pages
        writer.objects[TABLE_OF.get(url, url)] = rs if url == "topics.csv" else sorted(rs, key=lambda r: r["ID"])
    print(f"cldf: {len(rows['entries.csv'])} entries, {len(rows['senses.csv'])} senses, "
          f"{len(rows['examples.csv'])} examples, {len(rows['variants.csv'])} variants, "
          f"{len(rows['paradigms.csv'])} paradigm cells, {len(writer.cldf.sources)} sources, "
          f"{len(rows['contributions.csv'])} contributions, {len(rows['topics.csv'])} topics")
    linked = [s for s in rows["senses.csv"] if s["Example_IDs"]]
    print(f"  {len(linked)} senses linked to {len({x for s in linked for x in s['Example_IDs']})} expressions")
    print(f"  {len(folded)} entries folded into the same word spelled another way: " + "; ".join(folded))
    for r in missing_spellings:
        print(f"  WARNING: spelling variant row matched no entry: {r['Language_ID']} {r['Headword']!r}")
    for r in missing_pos:
        print(f"  WARNING: etc/parts_of_speech.csv row matched no entry: {r['Language_ID']} {r['Headword']!r}")
    for r in missing_forms:
        print(f"  WARNING: etc/verb_forms_without_page.csv row matched no verb without a page: "
              f"{r['Language_ID']} {r['Headword']!r}")
    untyped = [e for e in rows["entries.csv"] if e["Status"] not in ("rejected", "typo") and not e.get("Variant_Of")
               and not e.get("Part_Of_Speech")]
    if untyped:
        print(f"  {len(untyped)} entries have no part of speech: add them to etc/parts_of_speech.csv "
              f"({', '.join(e['Headword'] for e in untyped[:8])}{' …' if len(untyped) > 8 else ''})")
    for r in missing_notes:
        print(f"  WARNING: etc/notes.csv row matched no entry: {r['Language_ID']} {r['Headword']!r}")
    print(f"  {nouns['nouns']} nouns ({nouns['stripped']} headwords lost their article, "
          f"{nouns['predicted']} plurals predicted); "
          f"{len(nouns['merged'])} entries merged into the same word: "
          + "; ".join(f"{a} -> {b}" for a, b in nouns["merged"]))
    for form in nouns["unused"]:
        print(f"  WARNING: etc/nouns.csv row matched no entry: {form!r}")
    for pair in unlinked:
        print(f"  WARNING: etc/nouns.csv Feminine_Of names no masculine noun: {pair}")
    for pair in unbased:
        print(f"  WARNING: etc/verb_details.csv merge_into names a verb without a table: {pair}")
    for d in unmatched:
        print(f"  WARNING: decision matched nothing: {d['Decision']} {d['Language_ID']} {d['Form']!r}")
    for t in unsorted["topics"]:
        print(f"  WARNING: expression topic matched nothing: {t['Language_ID']} {t['Form']!r}")
    n_grammar = sum(x["Genre"] == "grammar" for x in rows["examples.csv"])
    print(f"  grammar: {len(rows.get('media.csv', []))} chapters, {n_grammar} glossed examples")
    for w in grammar_warnings:
        print(f"  WARNING: {w}")
    if unsorted["examples"]:
        print(f"  {len(unsorted['examples'])} expressions have no topic yet: add them to etc/expression_topics.csv "
              f"(tool_expression_topics.py list)")


def add_spellings(rows):
    """etc/spelling_variants.csv: other spellings of an entry that the lessons use (giò, giô, giõ). All are
    accepted, none is preferred: each goes into variants.csv with Kind and Status spelling/accepted, and the
    dictionary shows them together. Returns the rows that matched no entry."""
    E, V = rows["entries.csv"], rows["variants.csv"]
    ids, missing = Ids(v["ID"] for v in V), []
    for r in pages.read(ETC / "spelling_variants.csv"):
        matches = [e for e in E if pages.key(e["Headword"]) == pages.key(r["Headword"]) and e["Language_ID"] == r["Language_ID"]]
        if not matches:
            missing.append(r)
        if (r.get("Part_Of_Speech") or "").strip():     # one homograph's only: viv is vif, alive, not vif, to live;
            continue                                    # its own entry is folded in by fold_spellings()
        for e in matches:                      # homographs (vert, to open / green) share the spellings
            have = {pages.key(v["Form"]) for v in V if v["Entry_ID"] == e["ID"]} | {pages.key(e["Headword"])}
            for form in (f.strip() for f in r["Variants"].split(";")):
                if form and pages.key(form) not in have:
                    V.append({"ID": ids.make(f"{e['ID']}-{form}"), "Entry_ID": e["ID"], "Form": form, "Kind": "spelling",
                              "Status": "accepted", "Comment": r.get("Evidence") or None, "Source": list(e["Source"] or [])})
    return missing


def fold_spellings(rows):
    """One entry per word, however it is spelled (owner, 2026-12-21: efet and efett, effetto, were two): an entry
    whose headword etc/spelling_variants.csv gives as a spelling of another, with the same part of speech and an
    Italian word in common, is folded into that one. Its sources, English words, verb forms and note move over, and
    a feminine or plural found in a document replaces a predicted one (two found feminines are both kept). Only
    spellings written in a document belong in that file, never one worked out from a plural or a feminine: ciara
    is a feminine of ciaar, not proof of a Rögn spelling ciar (owner, 2026-12-21). Run after every file of etc/ has
    found its entries. Returns what was folded, for the build's summary."""
    E, S, V = rows["entries.csv"], rows["senses.csv"], rows["variants.csv"]
    vids, done = Ids(v["ID"] for v in V), []
    plurals = {(r["Language_ID"], pages.key(r["Form"])): r["Plural"].strip()
               for r in pages.read(ETC / "words_from_texts.csv") if (r["Plural"] or "").strip()}

    def meanings(e):
        return {pages.plain(pages.bare(w)) for s in S if s["Entry_ID"] == e["ID"] and s["Status"] != "rejected"
                for w in pages.split_translation(s["Description"] or "")}

    def live(form, language):
        return [e for e in E if pages.key(e["Headword"]) == pages.key(form) and e["Language_ID"] == language
                and e["Status"] not in ("rejected", "typo")]
    for r in pages.read(ETC / "spelling_variants.csv"):
        lang = r["Language_ID"]
        for form in (f.strip() for f in r["Variants"].split(";") if f.strip()):
            for e in live(form, lang):
                target = next((t for t in live(r["Headword"], lang) if t is not e and meanings(t) & meanings(e)
                               and t["Part_Of_Speech"] == e["Part_Of_Speech"]
                               and (r.get("Part_Of_Speech") or "").strip() in ("", e["Part_Of_Speech"])), None)
                if not target:
                    continue
                own = {pages.key(s["Description"]): s for s in S if s["Entry_ID"] == target["ID"] and s["Status"] != "rejected"}
                for s in (s for s in S if s["Entry_ID"] == e["ID"] and s["Status"] != "rejected"):
                    twin = own.get(pages.key(s["Description"]))
                    if twin:                                   # the same Italian: keep every English word
                        have = pages.split_translation(twin["Description_English"] or "")
                        twin["Description_English"] = ", ".join(have + [
                            w for w in pages.split_translation(s["Description_English"] or "") if w not in have]) or None
                if e.get("Feminine_Status") == "attested":
                    both = [target["Feminine"], e["Feminine"]] if target.get("Feminine_Status") == "attested" else [e["Feminine"]]
                    target["Feminine"], target["Feminine_Status"] = " / ".join(dict.fromkeys(both)), "attested"
                if (lang, pages.key(form)) in plurals and (lang, pages.key(r["Headword"])) not in plurals:
                    target["Plural"] = e["Plural"]
                for col in ("Note", "Note_English"):
                    target[col] = target.get(col) or e.get(col)
                # add_spellings() cited the main entry's documents for this spelling: it has its own
                V[:] = [v for v in V if not (v["Entry_ID"] == target["ID"] and pages.key(v["Form"]) == pages.key(form))]
                for t in rows.values():                        # whatever pointed at the entry now points at the other
                    for x in t:
                        for col in ("Entry_ID", "Variant_Of", "Feminine_Of", "Base_Verb"):
                            if t is not S and t is not V and x.get(col) == e["ID"]:
                                x[col] = target["ID"]
                fold_entry(rows, e, target, "spelling", "accepted", r.get("Evidence") or None, vids)
                done.append(f"{form} -> {target['Headword']}")
    return done


def add_notes(rows):
    """etc/notes.csv: a note for learners on an entry (origin, usage), in Italian and English. Goes into
    the entry's Note and Note_English; Basis 'inferred' (Claude's, not the course's or the owner's) adds a
    closing †. An optional Part_Of_Speech limits a note to one of two homographs (vert, to open / green);
    without it both get the note. Returns the rows that matched no entry."""
    path = ETC / "notes.csv"
    if not path.exists():
        return []
    missing = []
    for r in pages.read(path):
        mark = " †" if (r.get("Basis") or "").strip() == "inferred" else ""
        matches = [e for e in rows["entries.csv"] if e["Language_ID"] == r["Language_ID"]
                   and pages.key(e["Headword"]) == pages.key(r["Headword"])
                   and (not (r.get("Part_Of_Speech") or "").strip()
                        or (e.get("Part_Of_Speech") or "") == r["Part_Of_Speech"].strip())]
        if not matches:
            missing.append(r)
        for e in matches:
            e["Note"] = (r.get("Note") or "").strip() + mark or None
            e["Note_English"] = (r.get("Note_English") or "").strip() + mark or None
    return missing


def add_forms_without_page(rows, bib):
    """etc/verb_forms_without_page.csv: a form found in a document of a verb that has no verb page (owner,
    2026-11-30: possi, I rest, of pusà). It becomes an attested row of paradigms.csv, so the dictionary shows
    it instead of a predicted form; for_pages() makes no page for a verb without a Conjugation_Class. Run
    after add_parts_of_speech(). Returns the rows that matched no verb, or a verb that has a page (its forms
    belong in verb_forms_from_texts.csv)."""
    path = ETC / "verb_forms_without_page.csv"
    if not path.exists():
        return []
    lesson_meta = {r["file"]: r for r in pages.read(ETC / "lesson_sources.csv")}
    have = {b.id for b in bib}
    missing = []
    for r in pages.read(path):
        matches = [e for e in rows["entries.csv"] if e["Language_ID"] == r["Language_ID"]
                   and pages.key(e["Headword"]) == pages.key(r["Headword"]) and e["Part_Of_Speech"] == "verb"
                   and e["Status"] != "rejected" and not e.get("Conjugation_Class")]
        if not matches:
            missing.append(r)
        # as the verb tables show it: la pregaa, the auxiliary written as one word with its clitic, is l’a
        # pregaa (owner, 2026-11-30; step4's shown_form())
        r = dict(r, Form=pages.shown_form(r["Headword"], r["Tense"], r["Form"], {}))
        for e in matches:
            person = r["Person"].strip() or None
            pid = f"{e['ID']}-{Ids().make(r['Tense'])}-{person or 'x'}"
            # two forms found for one cell (i costan, i cosctan) share it, as in the verb tables (2026-12-21)
            same = next((p for p in rows["paradigms.csv"] if p["ID"] == pid), None)
            if same:
                if r["Form"] not in same["Form"].split(" / "):
                    same["Form"] += f" / {r['Form']}"
                same["Source"].append(cite(r["Source"], r["Line"]))
            else:
                rows["paradigms.csv"].append({
                    "ID": pid, "Entry_ID": e["ID"], "Tense": r["Tense"],
                    "Person": person, "Form": r["Form"], "Status": "attested", "Comment": None,
                    "Source": [cite(r["Source"], r["Line"])]})
            if source_key(r["Source"]) not in have:
                have.add(source_key(r["Source"]))
                bib.append(bib_entry(r["Source"], lesson_meta))
    return missing


def add_parts_of_speech(rows):
    """etc/parts_of_speech.csv: the part of speech of the entries that are neither a noun found by noun_forms()
    nor a verb of the verb tables (adjective, adverb, preposition, conjunction, pronoun, numeral, interjection,
    phrase, verb, noun), and corrections of a noun that is not one (bianch). A verb of the verb tables is
    never changed (so the row vert = verde reaches only the colour). Adjectives get a Feminine: the row's,
    else predicted by feminine.py, else the masculine itself (invariable: blö/blö); every adjective shows
    both (owner, 2026-10-28). Feminine_Status is `attested` when the feminine is a word of a document's
    text (a canonical one for Rögn), else `inferred` (†). A row's Masculine replaces a headword the source
    only gives in the feminine (seca -> sec/seca): the source form becomes the attested feminine and the
    masculine is inferred (Masculine_Status). A noun made something else loses its Gender and Plural.
    Returns the rows that matched no entry."""
    path = ETC / "parts_of_speech.csv"
    if not path.exists():
        return []
    attested = attested_words()
    seen = set()                                   # (scope, word) found, saved for builds without raw/
    def found(form, language):
        # every alternative (rubaa / rubada, vösct (vöi)) counts by its last word: 'mia cuntenta' -> cuntenta
        scope = "rogn" if language == "rogn" else "any"
        alts = [re.findall(r"[^\W\d_]+", a.lower()) for a in re.split(r"\s*/\s*|\(|\)", form) if a.strip()]
        ok = all(a and a[-1] in attested[scope] for a in alts if a)
        if ok:
            seen.update((scope, a[-1]) for a in alts if a)
        return ok
    missing = []
    # the other words of etc/words_from_texts.csv (adjectives, adverbs, verbs ...) carry their part of speech
    texts = [dict(r, Headword=r["Form"], Masculine="", _text=True) for r in pages.read(ETC / "words_from_texts.csv")
             if r["Part_Of_Speech"] != "noun"]
    # a feminine given in etc/parts_of_speech.csv (bun: bona) is not replaced by the prediction of the word's
    # row in etc/words_from_texts.csv, read after it (it was until 2026-12-21)
    given_feminine = {(r["Language_ID"], pages.key(r["Headword"])) for r in pages.read(path)
                      if (r.get("Feminine") or "").strip().strip("-").strip()}
    for r in pages.read(path) + texts:
        pos = r["Part_Of_Speech"].strip()
        matches = [e for e in rows["entries.csv"] if e["Language_ID"] == r["Language_ID"]
                   and pages.key(e["Headword"]) == pages.key(r["Headword"]) and e["Part_Of_Speech"] != "verb"
                   and e["Status"] != "rejected"]
        if not matches:
            missing.append(r)
        if pos != "noun" and any(e["Part_Of_Speech"] != "noun" for e in matches):
            # a noun and a homograph (frecc, il freddo / freddo): the row is about the homograph
            matches = [e for e in matches if e["Part_Of_Speech"] != "noun"]
        for e in matches:
            if e["Part_Of_Speech"] == "noun" and pos != "noun":
                e["Gender"] = e["Plural"] = None
            e["Part_Of_Speech"] = pos
            if pos != "adjective" and r.get("Headword_Basis") == "inferred":
                e["Headword_Status"] = "inferred"               # a verb seen only conjugated: its infinitive
            if pos == "adjective" and r.get("Headword_Basis") == "inferred" and (r.get("Feminine") or "").strip():
                # etc/words_from_texts.csv: the documents show only the feminine (gigantesca); the masculine
                # headword is predicted, shown with † (owner, 2026-12-21: such words are never left out)
                e["Feminine"], e["Feminine_Status"], e["Masculine_Status"] = r["Feminine"].strip(), "attested", "inferred"
                continue
            if pos == "adjective" and r.get("_text") and not (r.get("Feminine") or "").strip() \
                    and (e["Language_ID"], pages.key(e["Headword"])) in given_feminine:
                continue
            if pos == "adjective":
                masculine = (r.get("Masculine") or "").strip()
                if masculine and pages.key(masculine) != pages.key(e["Headword"]):
                    e["Feminine"], e["Headword"] = e["Headword"], masculine
                    e["Feminine_Status"], e["Masculine_Status"] = "attested", "inferred"
                    continue
                given = (r.get("Feminine") or "").strip().strip("-").strip()
                e["Feminine"] = given or feminine.feminine_all(e["Headword"]) or e["Headword"]
                # the same form as the masculine (invariable) is a guess too: the text only shows the masculine
                e["Feminine_Status"] = "attested" if pages.key(e["Feminine"]) != pages.key(e["Headword"]) \
                    and found(e["Feminine"], e["Language_ID"]) else "inferred"
                e["Masculine_Status"] = "attested"
    if TEXT.is_dir():
        with ATTESTED.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["scope", "word"])
            w.writerows(sorted(seen))
    return missing


def verbs_in_english(rows):
    """A verb's English is 'to …' in every sense ('deal with, treat' -> to deal with, to treat), whatever the
    source, so the English look-up files it with the other verbs (owner, 2026-10-29). Headwords that are not
    an infinitive (taass, be quiet) keep their English."""
    verbs = {e["ID"] for e in rows["entries.csv"] if e.get("Part_Of_Speech") == "verb"
             and "=" not in e["Headword"] and e["Headword"] not in NOT_INFINITIVE}
    for s in rows["senses.csv"]:
        en = s.get("Description_English")
        if s["Entry_ID"] in verbs and en:
            s["Description_English"] = ", ".join(pages.to_verb(w.strip()) for w in en.split(",") if w.strip())


# verb headwords that are not an infinitive, so no forms are predicted from them (listed by the build):
# imperatives (taass = taci, vann = vattene), a past (punda giò = posarono), a verb with its pronoun
NOT_INFINITIVE = {"taass", "vann", "punda giò", "sgraffirala"}


def predict_guide_forms(entries, guide):
    """Every verb in the dictionary shows its infinitive, 1st singular present and participle (owner,
    2026-10-28). A verb with no table (mostly Gaggini's Basso Ceresio list) gets the two forms predicted,
    always with †: from the tabled verb it is built on (vegh pagüra: gò pagüra, vüü pagüra; tirà sü from
    tirà via), else from verb_conjugator.py by the infinitive's ending. A headword that is a participle
    (perdüü, sbagliaa) is its own participle, with the 1st singular from its stem. Headwords that are not
    an infinitive (imperatives such as taass, forms with a pronoun such as sgraffirala) are left alone and
    returned, so the build can list them."""
    def alts(h):
        return [a.strip() for a in re.split(r"\s+o\s+|\s*/\s*", h) if a.strip()]

    def parts(h):
        words = alts(h)[0].split()
        return (words[0], " ".join(words[1:])) if words else ("", "")

    def strip_mark(f):
        return f.replace(" †", "")

    tabled = {}
    for eid, e in entries.items():
        if e["Part_Of_Speech"] == "verb" and guide.get(eid, {}).get("presente") and guide[eid].get("participio passato"):
            for a in alts(e["Headword"]):
                head, rest = a.split()[0], " ".join(a.split()[1:])
                tabled.setdefault(conj.plain(head), (rest, guide[eid]))
    left = []
    for eid, e in entries.items():
        if e["Part_Of_Speech"] != "verb" or (guide.get(eid, {}).get("presente") and guide[eid].get("participio passato")):
            continue
        g = guide.setdefault(eid, {})
        head, rest = parts(e["Headword"])
        tail = f" {rest}" if rest else ""
        base = tabled.get(conj.plain(head))
        if base:
            base_rest, forms = base
            def move(f, base_rest=base_rest, tail=tail):
                f = strip_mark(f).strip()
                if base_rest and f.endswith(" " + base_rest):
                    f = f[:-len(base_rest) - 1]
                return f + tail + " †"
            g.setdefault("presente", move(forms["presente"]))
            g.setdefault("participio passato", move(forms["participio passato"]))
            continue
        w = conj.plain(head)
        if re.search(r"(aa|üü|uu|ii)$", head) and len(w) > 4:            # a participle as headword
            stem = head[:-2]
            g.setdefault("participio passato", e["Headword"])
            g.setdefault("presente", conj.join(stem, "i") + tail + " †")
            continue
        if "=" in e["Headword"] or e["Headword"] in NOT_INFINITIVE:
            left.append(e["Headword"])
            continue
        # Gaggini writes fischiá, cüsí, basás, catáss: the course's spelling is fischià, cüsì, basas
        inf = re.sub(r"[áà]ss?$", "as", alts(e["Headword"])[0].split()[0])
        inf = re.sub(r"á$", "à", re.sub(r"í$", "ì", inf)) + tail
        w = conj.plain(inf.split()[0])
        cls = "1" if w.endswith("as") or w[-1] == "a" else "2" if w[-1] == "e" else "4" if w[-1] == "i" else "3"
        forms = conj.conjugate(inf, cls, {}, {})
        pres, pp = forms.get("presente", {}).get("1s"), forms.get("participio passato", {}).get("-")
        if not (pres and pp):
            left.append(e["Headword"])
            continue
        g.setdefault("presente", pres + " †")
        g.setdefault("participio passato", pp + " †")
    return left


ATTESTED = DATA / "attested_feminines.csv"


def attested_words():
    """The words of the documents' text (raw/extracted/lesson_text, private): 'rogn' from the canonical
    documents, 'any' from every included one. Used to tell a feminine found in a document from a predicted
    one. Without raw/, the feminines found by the last full build (pipeline/data/attested_feminines.csv,
    a word list, no text) stand in."""
    out = {"rogn": set(), "any": set()}
    if not TEXT.is_dir():
        for r in pages.read(ATTESTED) if ATTESTED.exists() else []:
            out[r["scope"]].add(r["word"])
            if r["scope"] == "rogn":
                out["any"].add(r["word"])
        return out
    for m in pages.read(ETC / "lesson_sources.csv"):
        path = TEXT / (m["file"] + ".txt")
        if m["include"].strip().lower() != "yes" or not path.exists():
            continue
        words = set(re.findall(r"[^\W\d_]+", path.read_text().lower()))
        out["any"] |= words
        if m["canonical"].strip().lower() == "yes":
            out["rogn"] |= words
    notes = RAW / "notes_added_by_hand.csv"
    for f in (notes, DATA / "owner_notes.csv"):
        if f.exists():
            words = set(re.findall(r"[^\W\d_]+", f.read_text().lower()))
            out["rogn"] |= words
            out["any"] |= words
            break
    return out


def place_examples(rows, bib):
    """The TextCorpus side of the dataset: one contribution per document that has expressions, each
    expression's place in it (Contribution_ID, Position), its genre and its topic.
    Returns what could not be placed: topic rows that matched nothing and expressions with no topic."""
    meta = {source_key(r["file"]): r for r in pages.read(ETC / "lesson_sources.csv")}
    titles = {b.id: b for b in bib}
    topics = pages.read(ETC / "topics.csv")
    rows["topics.csv"] = [{"ID": t["ID"], "Name_Dialect": t.get("Name_Dialect") or None, "Name": t["Name"],
                           "Name_English": t["Name_English"] or None} for t in topics]
    known = {t["ID"] for t in topics}
    given = {}
    for t in pages.read(ETC / "expression_topics.csv"):
        given[(t["Language_ID"], pages.key(unquote(t["Form"])))] = t
    used, unsorted, contributions = set(), [], {}
    for x in rows["examples.csv"]:
        m = re.match(r"([^\[]+)(?:\[l\.(\d+)\])?", (x["Source"] or [""])[0])
        cid, line = m.group(1), m.group(2)
        doc_genre = (meta.get(cid, {}).get("genre") or "").strip()
        if doc_genre == "?":
            # not yet classified in etc/lesson_sources.csv: hold its lines back like a text's until a
            # genre is chosen, so a story or poem never reaches the expression pages by default
            doc_genre = "text"
        doc_genre = doc_genre if doc_genre in GENRES else "phrase"
        if cid not in contributions:
            b = titles.get(cid)
            contributions[cid] = {"ID": cid, "Name": b["title"] if b else cid, "Description": None,
                                  "Contributor": (b.get("author") if b else None) or None, "Citation": None,
                                  "Genre": doc_genre, "Source": [cid] if b else []}
        t = given.get((x["Language_ID"], pages.key(x["Primary_Text"])))
        if t:
            used.add((t["Language_ID"], pages.key(unquote(t["Form"]))))
        genre = (t or {}).get("Genre", "").strip() or doc_genre
        topic = (t or {}).get("Topic", "").strip() or None
        if topic and topic not in known:
            raise SystemExit(f"etc/expression_topics.csv: unknown topic {topic!r} for {x['Primary_Text']!r}")
        x.update({"Contribution_ID": cid, "Position": int(line) if line else None, "Genre": genre,
                  "Topic_ID": None if genre == "text" else topic})
        if genre != "text" and not topic and x["Status"] != "rejected":
            unsorted.append(x)
    # the lines of stories, poems and articles are not published, not even in cldf/ (owner, 2026-10-28:
    # no permission to publish the material itself); the sayings and phrases kept from them stay
    rows["examples.csv"] = [x for x in rows["examples.csv"] if x["Genre"] != "text"]
    # but every document the course used is still listed, with its title, author, year and genre (no text),
    # whether or not any line of it is published: La spesa che non ti aspetti, the Dante cantos ...
    sources = pages.read(ETC / "lesson_sources.csv")
    lesson_meta = {r["file"]: r for r in sources}
    for r in sources:
        cid = source_key(r["file"])
        if r["include"].strip().lower() != "yes" or r["layout"].strip() == "skip" or cid in contributions:
            continue
        if cid not in titles:
            titles[cid] = bib_entry(r["file"], lesson_meta)
            bib.append(titles[cid])
        doc_genre = (r.get("genre") or "").strip()
        b = titles[cid]
        contributions[cid] = {"ID": cid, "Name": b["title"], "Description": None,
                              "Contributor": b.get("author") or None, "Citation": None,
                              "Genre": doc_genre if doc_genre in GENRES else "text", "Source": [cid]}
    rows["contributions.csv"] = list(contributions.values())
    return {"examples": unsorted, "topics": [t for k, t in given.items() if k not in used]}


WORD = re.compile(r"[^\W\d_]+")
# particles of verbs such as turnà indré, nà föra: shared by many verbs, so not evidence for any one
PARTICLES = {"indré", "indrè", "föra", "fora", "giò", "giõ", "giü", "sü", "via", "dent", "denta", "scià", "innanz", "inanz"}


def link_examples(rows):
    """Sense -> expressions that use it (Example_IDs). A Rögn word is linked to an expression when the
    expression has the word (or, for a verb, one of its forms) and its Italian translation has a word
    starting like the sense's Italian ("mangi-" for mangiare, "pomodor-" for pomodoro). Requiring both
    sides keeps the links fairly safe; short words (under four letters) and verb particles (indré, föra)
    are not used."""
    tokens = lambda s: set(WORD.findall((s or "").lower().replace("’", "'")))
    examples = [(x["ID"], tokens(x["Primary_Text"]), tokens(x["Translated_Text"]))
                for x in rows["examples.csv"] if x["Status"] != "rejected" and x["Language_ID"] == "rogn"
                and x.get("Genre") != "grammar"]
    forms = defaultdict(set)
    for p in rows["paradigms.csv"]:
        last = p["Form"].split("/")[0].split()
        if last:
            forms[p["Entry_ID"]].add(last[-1].lower())
    for v in rows["variants.csv"]:
        if v["Status"] == "accepted":
            forms[v["Entry_ID"]].add(v["Form"].lower())
    entries = {e["ID"]: e for e in rows["entries.csv"] if e["Language_ID"] == "rogn" and e["Status"] != "rejected"}
    for s in rows["senses.csv"]:
        s["Example_IDs"] = []
        e = entries.get(s["Entry_ID"])
        if not e or s["Status"] == "rejected":
            continue
        verb = e["Part_Of_Speech"] == "verb"
        head = pages.DI_ARTICLE.sub("", pages.key(e["Headword"]))
        heads = {alt.split()[0] for alt in re.split(r"\s+o\s+|\s*[/,]\s*", head) if alt.split()}
        mine = {w for f in forms[e["ID"]] | heads for w in WORD.findall(f) if len(w) >= 4 and w not in PARTICLES}
        italian = pages.bare(s["Description"])
        if " " in italian or not mine:
            continue
        stem = italian[:-3] if verb and italian.endswith(("are", "ere", "ire")) else italian[:max(4, len(italian) - 2)]
        if len(stem) < 4:
            continue
        s["Example_IDs"] = [i for i, di, it in examples if di & mine and any(w.startswith(stem) for w in it)]


def load():
    ds = Dataset.from_metadata(METADATA)
    return ds, {t.url.string: [dict(r) for r in t] for t in ds.tables}


# ------------------------------------------------------------------ reading it back for the pages
def for_pages():
    """(uniq, tables, eng) in the shapes step4_build_pages.render() expects, from the lexicon only.
    Rows marked rejected, and variants marked typo, are left out."""
    _, rows = load()
    bib_file = {}
    for line in (CLDF / "sources.bib").read_text().split("@misc{")[1:]:
        k = line.split(",", 1)[0].strip()
        m = re.search(r"note = \{(?:Dialect/)?(?:raw/)?(.+?)\}", line)
        bib_file[k] = m.group(1) if m else k

    def origin(refs):
        if not refs:
            return "", ""
        m = re.match(r"([^\[]+)(?:\[l\.(\d+)\])?", refs[0])
        return bib_file.get(m.group(1), m.group(1)), m.group(2) or "0"

    entries = {e["ID"]: e for e in rows["entries.csv"] if e["Status"] != "rejected"}
    contributions = {c["ID"]: c for c in rows.get("contributions.csv", [])}
    spellings = defaultdict(list)                  # all accepted spellings, shown together: giò / giô / giõ
    for v in rows["variants.csv"]:
        if v["Status"] == "accepted" and v["Kind"] == "spelling":
            spellings[v["Entry_ID"]].append(v["Form"])
    # a verb's guide forms for the dictionary: 1st singular present and participle (truà: trövi, truaa);
    # † on a form predicted, not found in a document, as on the verb pages
    guide = defaultdict(dict)
    for p in rows["paradigms.csv"]:
        if p["Status"] != "rejected" and (p["Tense"], p["Person"] or "-") in (("presente", "1s"), ("participio passato", "-")):
            guide[p["Entry_ID"]][p["Tense"]] = p["Form"] + (" †" if p["Status"] == "inferred" else "")
    # a masculine/feminine pair of nouns (nonu, nona): each row names the other ("f. nona", "m. nonu")
    partner = defaultdict(list)
    for e in entries.values():
        m = entries.get(e.get("Feminine_Of") or "")
        if m:
            partner[m["ID"]].append(f"f. {e['Headword']}")
            partner[e["ID"]].append(f"m. {m['Headword']}")
    left = predict_guide_forms(entries, guide)
    if left:
        print(f"  {len(left)} verbs without 1st singular and participle (headword not an infinitive): " + "; ".join(left))
    principal = {k: ", ".join(v[t] for t in ("presente", "participio passato") if v.get(t)) for k, v in guide.items()}
    uniq = []
    for s in rows["senses.csv"]:
        e = entries.get(s["Entry_ID"])
        if not e or s["Status"] == "rejected" or (e["Part_Of_Speech"] == "verb" and not _in_word_list(s)):
            continue
        src, line = origin(s["Source"] or e["Source"])
        pending = "pending" in (s["Status"], e["Status"])
        shown = " / ".join([e["Headword"]] + [f for f in spellings[e["ID"]] if pages.key(f) != pages.key(e["Headword"])])
        uniq.append({"italian": s["Description"], "dialect": shown,
                     "english": s["Description_English"] or "",
                     "kind": "word", "variety": LABEL.get(e["Language_ID"]) or "",
                     "canonical": "yes" if e["Language_ID"] == "rogn" else "no", "source": src, "line": line,
                     "check": ((s["Unsure_About"] or "direction") + "?") if pending else "",
                     "note": "" if s["Comment"] in (SUPPLIED_NOTE, CONFIRMED_NOTE, NO_ITALIAN_NOTE) else
                             ("" if s["Comment"] == "verb" else s["Comment"] or ""),   # "verb": shown as v.
                     "supplied": s["Status"] == "supplied",
                     "gender": e.get("Gender") or "", "plural": e.get("Plural") or "",
                     "pos": e.get("Part_Of_Speech") or "", "feminine": e.get("Feminine") or "",
                     "feminine_inferred": "yes" if e.get("Feminine_Status") == "inferred" else "",
                     "masculine_inferred": "yes" if e.get("Masculine_Status") == "inferred" else "",
                     "headword_inferred": "yes" if e.get("Headword_Status") == "inferred" else "",
                     "principal": principal.get(e["ID"], "") if e["Part_Of_Speech"] == "verb" else "",
                     "partner": ", ".join(partner.get(e["ID"], [])),
                     "entry_note": e.get("Note") or "", "entry_note_en": e.get("Note_English") or ""})
    for x in rows["examples.csv"]:
        if x["Status"] == "rejected" or x.get("Genre") == "grammar":      # the grammar's own examples
            continue
        src, line = origin(x["Source"])
        c = contributions.get(x["Contribution_ID"], {})
        uniq.append({"italian": x["Translated_Text"] or "", "dialect": x["Primary_Text"],
                     "english": x["Translated_Text_English"] or "", "kind": "expression",
                     "variety": LABEL.get(x["Language_ID"]) or "",
                     "canonical": "yes" if x["Language_ID"] == "rogn" else "no", "source": src, "line": line,
                     "check": ((x["Unsure_About"] or "direction") + "?") if x["Status"] == "pending" else "",
                     "note": x["Comment"] or "", "genre": x["Genre"] or "phrase", "topic": x["Topic_ID"] or "",
                     "text": c.get("Name") or "", "author": c.get("Contributor") or ""})

    variants = defaultdict(list)
    for v in rows["variants.csv"]:
        if v["Status"] == "accepted" and v["Kind"] == "spelling":
            variants[v["Entry_ID"]].append(v["Form"])
    cells = defaultdict(list)
    for p in rows["paradigms.csv"]:
        if p["Status"] != "rejected":
            cells[p["Entry_ID"]].append(p)
    senses_of = defaultdict(list)
    for s in rows["senses.csv"]:
        if s["Status"] != "rejected":
            senses_of[s["Entry_ID"]].append(s)
    tables, eng = {}, {}
    # a verb with a particle has no page: it is listed on the page of its base verb (Base_Verb)
    also = defaultdict(list)
    for e in sorted(entries.values(), key=lambda e: pages.plain(e["Headword"])):
        ss = sorted(senses_of[e["ID"]], key=lambda s: (bool(s["Comment"]), s["ID"]))
        if e.get("Base_Verb") and ss:
            also[e["Base_Verb"]].append({"dialect": e["Headword"], "italian": ss[0]["Description"],
                                         "english": ss[0]["Description_English"] or ""})
    for e in entries.values():
        if e["Part_Of_Speech"] != "verb":
            continue
        ss = sorted(senses_of[e["ID"]], key=lambda s: (bool(s["Comment"]), s["ID"]))
        # a verb from a word list, with no forms (or only those of etc/verb_forms_without_page.csv): no table
        if not ss or not cells[e["ID"]] or not e["Conjugation_Class"]:
            continue
        name = ss[0]["Description"]
        for s in ss:
            if s["Description_English"]:
                eng[pages.key(s["Description"])] = re.sub(r"^to ", "", s["Description_English"])
        grid = {t: {} for t in pages.ALL_TENSES}
        forms = defaultdict(lambda: defaultdict(list))
        for p in cells[e["ID"]]:
            person = p["Person"] or "-"
            grid[p["Tense"]][person] = (p["Form"], p["Status"] == "inferred")
            if p["Status"] == "attested":
                forms[p["Tense"]][person].append(p["Form"])
        for t in pages.ALL_TENSES:
            persons = ["-"] if t in ("gerundio", "participio passato") else \
                ["2s", "1p", "2p"] if t.startswith("imperativo") else [s for s, _ in pages.PERSONS]
            for person in persons:
                grid[t].setdefault(person, ("–", False))
            grid[t] = {person: grid[t][person] for person in persons}      # mi, ti, lü … order
            if "2s" in grid[t] and not t.startswith("imperativo"):
                text, inferred = grid[t]["2s"]
                grid[t]["2s"] = (pages.optional_t(text), inferred)            # ta se(t)
        cls = e["Conjugation_Class"] or ""
        full = next((v for k, v in pages.CLASSES.items() if v.startswith(cls + ":")), cls) if cls else ""
        tables[name] = {"entry_id": e["ID"], "dialect": [e["Headword"]] + variants[e["ID"]], "class": full,
                        "basis": "inferred" if e["Status"] == "inferred" else ("attested" if e["Comment"] else ""),
                        "evidence": e["Comment"] or "", "aliases": [s["Description"] for s in ss[1:]],
                        "grid": grid, "forms": forms, "aux": e["Auxiliary"], "also": also[e["ID"]],
                        "base_id": e.get("Base_Verb") or "",
                        "note": e.get("Note") or "", "note_en": e.get("Note_English") or "",
                        "sources": list(dict.fromkeys(bib_file.get(re.sub(r"\[.*", "", r), r) for r in e["Source"] or []))}
    # a verb with a particle keeps its table (the grammar shows it: na föra, catà fö, met sü) but has no page:
    # "base" names the table of the verb whose page lists it
    name_of = {t["entry_id"]: n for n, t in tables.items()}
    for t in tables.values():
        t["base"] = name_of.get(t.pop("base_id"), "")
    return uniq, tables, eng


def topics():
    """The topics of the expressions, in the order of etc/topics.csv (as written to cldf/topics.csv)."""
    return load()[1].get("topics.csv", [])


def _in_word_list(sense):
    """Verb senses appear in the dictionary too, like any other word."""
    return True
