"""The dictionary as one structure, which both the Markdown pages and the PDF are rendered from (owner,
2026-10-29). Every decision about what the dictionary shows is made here, once: which entries each look-up
lists, under which headword, in what order, which senses merge into one headword, and how each form and label
is written (daggers, feminines, parts of speech). The renderers only lay it out: step4_build_pages.py
writes the Markdown, step5_build_pdfs.py fills templates/dictionary.html.j2. Until then each built its own
look-ups, and fixes had to be made twice (the double arrow, the homograph labels of frecc).

    book = build(words, pages)     # words: the dictionary rows of lexicon.for_pages(); pages: the verbs' pages
    book["parts"][0]               # Dialett → Italiano → English
        ["sections"][0]            # the letter A ("#" last: entries with no word to sort on)
            ["entries"][0]         # one headword: head, words, flag, notes, no_word
                ["senses"][0]      # dialect, label, italian, english, region, note, source, more_sources, check,
                                   # new_word, verb_page

Saved by step 4 as pipeline/cache/dictionary_model.json (not committed: rebuilt on every build), which
step 5 and the tests read.
"""
import json

import step4_build_pages as pages

PATH = pages.HERE / "cache" / "dictionary_model.json"

# head: the column looked up; lang: the language of the labels (n./s., adj./agg.) and learner's notes;
# others: the columns that tell senses apart when merging (merge_same_head)
PARTS = [
    {"head": "dialect", "lang": "en", "others": ["italian", "english"],
     "title": "Dialett → Italiano → English", "pdf_title": "Dialett → Italiano · English", "no_word": "Other"},
    {"head": "italian", "lang": "it", "others": ["dialect", "english"],
     "title": "Italiano → Dialett → English", "pdf_title": "Italiano → Dialett · English", "no_word": "No Italian yet"},
    {"head": "english", "lang": "en", "others": ["dialect", "italian"],
     "title": "English → Dialett → Italiano", "pdf_title": "English → Dialett · Italiano", "no_word": "No English yet"},
]


def sort_key(head):
    """The text a row is sorted on, and its first letter decides its section."""
    if head == "dialect":
        return lambda p: pages.DI_ARTICLE.sub("", pages.key(p["dialect"]))
    if head == "italian":
        return lambda p: "" if p["italian"].startswith("[") else pages.bare(p["italian"])
    return lambda p: pages.EN_ARTICLE.sub("", p["english"])


def order(rows, head):
    """Rows in look-up order. Ties: by spelling (pero before però); in English, the Rögn word first, then
    the dialect alphabetically, and entries with no English last."""
    k = sort_key(head)
    if head == "english":
        return sorted(rows, key=lambda p: (not p["english"], pages.plain(k(p)), p["canonical"] != "yes",
                                           pages.plain(p["dialect"])))
    return sorted(rows, key=lambda p: (pages.plain(k(p)), k(p)))


def rows_for(words, head):
    """The rows a look-up lists: every entry, plus a line for each alternate spelling in the Dialett one
    (cross_references); in Italian and English, each entry under every word of its translation (lookup_rows)."""
    if head == "dialect":
        return words + pages.cross_references(words)
    return pages.lookup_rows(words, head)


def fold_spellings(groups):
    """The Dialett look-up's groups (one headword each), with a word of another region folded into the row of the
    same word spelled another way: còrp is shown right after the headword, 'corp / còrp', and coll with its region,
    'col / coll (Basso Ceresio)' (owner, 2026-12-21: they looked like two words). Only an accent, an apostrophe or a
    doubled letter may differ, and the part of speech and an Italian word must be the same. The folded word's
    source is linked after the main one's; a meaning the main word does not have stays as a line of its own.
    Rögn spellings of one word are one entry already (fold_spellings() in lexicon.py)."""
    def spellings(p):
        return pages.SPELLINGS.split(p["dialect"])

    def alike(p, q):
        return p["pos"] == q["pos"] and letters(p) & letters(q)

    def letters(p):                                # an adjective's feminine too: sctrac/straca, stracch/stracca
        return {pages.same_letters(f) for x in (p["dialect"], p["feminine"] or "") for f in pages.SPELLINGS.split(x) if f}

    def italian(p):
        return {pages.plain(pages.bare(w)) for w in pages.split_translation(p["italian"].replace(pages.INFERRED, ""))}

    def own(p):                                    # not the 'x (= y)' line of an alternate spelling
        return "(= " not in p["dialect"]
    groups = [list(g) for g in groups]
    for i, g in enumerate(groups):
        rogn_pos = {p["pos"] for p in g if p["canonical"] == "yes" and own(p)}
        for pos in dict.fromkeys(p["pos"] for p in g if p["canonical"] != "yes" and own(p)):
            if pos in rogn_pos:                    # the same word, spelled the same: already one row
                continue
            folded = [p for p in g if p["pos"] == pos and p["canonical"] != "yes" and own(p)]
            for j, t in sorted(enumerate(groups), key=lambda x: not any(p["canonical"] == "yes" for p in x[1])):
                main = next((p for p in t if j != i and own(p) and (p["canonical"] == "yes" or j < i)
                             and alike(p, folded[0]) and any(italian(p) & italian(q) for q in folded)), None)
                if main:
                    fold(t, main, folded, spellings, italian)
                    g[:] = [p for p in g if not any(p is q for q in folded)]
                    break
    return [g for g in groups if g]


def fold(row, main, folded, spellings, italian):
    """Put the rows of one word of another region (folded) into the row of the same word, main (fold_spellings)."""
    same = [n for n, p in enumerate(row) if (p["dialect"], p["pos"]) == (main["dialect"], main["pos"])]
    known = {pages.key(f) for f in spellings(main)}
    where = pages.region(folded[0])
    if pages.key(folded[0]["dialect"]) in known:   # Rögn writes trüsà too: a line with the region, no new spelling
        new = []
    else:
        new = [folded[0]["dialect"] + (f" ({where})" if where else "")]
    for n in same:
        row[n] = dict(row[n], other_spellings=[*row[n].get("other_spellings", []), *new])
    for q in folded:
        n = next((n for n in same if italian(q) & italian(row[n])), None)
        if new and italian(q) <= set().union(*(italian(row[n]) for n in same)):
            row[n]["more_sources"] = [*row[n].get("more_sources", []), q["source"]]
            row[n]["note"] = "; ".join(x for x in dict.fromkeys([row[n]["note"], q["note"]]) if x)
        else:                                      # a line of its own, under the main word's name, with its region
            row.append(dict(q, dialect=main["dialect"], other_spellings=row[same[0]]["other_spellings"],
                            **{k: main[k] for k in ("gender", "plural", "feminine", "feminine_inferred", "partner",
                                                    "masculine_inferred", "headword_inferred", "principal")}))


def sense(p, part, verb_pages):
    lang = part["lang"]
    first = pages.SPELLINGS.split(p["dialect"])[0].strip()
    page = verb_pages.get(pages.key(p["dialect"])) or verb_pages.get(pages.key(first)) if p.get("pos") == "verb" else None
    return {"dialect": pages.dialect_shown(dict(p, dialect=" / ".join([p["dialect"], *p.get("other_spellings", [])]))), "label": pages.word_label(p, lang), "pos": p.get("pos") or "",
            # a verb's page (Verbs/<file>), which the PDF links the verb to (owner, 2026-10-30)
            "verb_page": page or "",
            "italian": p["italian"] + (pages.INFERRED if p.get("supplied") else ""),
            "english": p["english"], "region": pages.region(p), "note": p["note"],
            "entry_note": p.get("entry_note_en" if lang == "en" else "entry_note", ""),
            "source": p["source"], "more_sources": [x for x in dict.fromkeys(p.get("more_sources", [])) if x != p["source"]],
            "check": bool(p["check"])}


def entry(group, part, verb_pages):
    """One headword and its senses (several when a word has several meanings or regional forms)."""
    head = part["head"]
    senses = [sense(p, part, verb_pages) for p in group]
    first = senses[0]
    for s in senses:
        # a homograph's later part of speech is a new word, with its own forms and label (frecc, the noun,
        # then frecc/frecia, the adjective)
        s["new_word"] = bool(head == "dialect" and s is not first and s["label"]
                             and (s["pos"], s["dialect"]) != (first["pos"], first["dialect"]))
    raw = group[0][head]
    return {"head": first["dialect"] if head == "dialect" else first[head],
            # the words of a Dialett headword: each form with its label, once ('frecc n. m., pl. frecc',
            # 'frecc/frecia adj.')
            "words": list(dict.fromkeys(s["dialect"] + (f" *{s['label']}*" if s["label"] else "") for s in senses)),
            "flag": first["check"],
            # each sense's own comment, then the word's learner's note once
            "notes": [n for n in dict.fromkeys([s["note"] for s in senses] + [s["entry_note"] for s in senses]) if n],
            "no_word": not raw or raw.startswith("["),
            "senses": senses}


def part_model(words, part, verb_pages):
    head, k = part["head"], sort_key(part["head"])
    rows = order(rows_for(words, head), head)
    letters = {}
    for p in rows:
        first = (pages.plain(k(p)) or "#")[0].upper()
        letters.setdefault(first if first.isalpha() else "#", []).append(p)
    names = sorted(x for x in letters if x != "#") + (["#"] if "#" in letters else [])
    sections = []
    for name in names:
        group = letters[name]
        merged = pages.merge_same_head([p for p in group if p[head]], head, part["others"], pages.region) \
            + [[p] for p in group if not p[head]]
        if head == "dialect":
            merged = fold_spellings(merged)
        sections.append({"letter": name, "name": part["no_word"] if name == "#" else name,
                         "entries": [entry(g, part, verb_pages) for g in merged]})
    return {**{x: part[x] for x in ("head", "lang", "title", "pdf_title")}, "rows": len(rows),
            "blank": sum(not p[head] for p in rows), "sections": sections}


def build(words, verb_pages=None):
    """verb_pages: {dialect infinitive (key): its page in Verbs/}, for the links of the PDF."""
    verb_pages = verb_pages or {}
    return {"words": len(words), "flagged": sum(bool(p["check"]) for p in words),
            "parts": [part_model(words, part, verb_pages) for part in PARTS]}


def save(book):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(book, ensure_ascii=False, indent=1))


def load():
    return json.loads(PATH.read_text()) if PATH.exists() else None


def entries(book, head):
    """Every entry of one look-up, in order."""
    part = next(p for p in book["parts"] if p["head"] == head)
    return [e for s in part["sections"] for e in s["entries"]]

