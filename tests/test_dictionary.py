"""The dictionary look-ups (Dictionary/*.md and the dictionary PDF)."""
import functools
import re

import pytest

from conftest import DICT, ETC, DATA, build, headword, letter_pages, lookup_rows, pdf_pages, read_csv, report

PAGES = ["dialett.md", "italiano.md", "english.md"]
LOOKUP = {"italian": ("italiano.md", "Italiano"), "english": ("english.md", "English")}


@pytest.mark.parametrize("lang", ["english", "italian"])
def test_every_translation_word_is_a_headword(lang):
    """viagg means 'journey, trip': both journey and trip are English headwords (owner, 2026-10-29).
    Every word of every translation on the Dialett page is a headword of that language's look-up."""
    page, col = LOOKUP[lang]
    heads = {headword(r["_head"]) for r in lookup_rows(page)}
    missing = []
    for r in lookup_rows("dialett.md"):
        if "(= " in r["_head"]:
            continue                                   # an alternate spelling's line: its entry is checked
        for sense in r["_senses"][col]:
            if not sense or sense.startswith("["):
                continue
            for w in build.split_translation(sense, verb=lang == "english" and sense.startswith("to ")):
                if build.key(w) not in heads:
                    missing.append(f"{w!r} (from {r['_head'][:40]!r})")
    report(missing, f"words of a translation with no headword on {page}")


@pytest.mark.parametrize("page", PAGES)
def test_no_row_without_translation(page):
    """Every sense of every row has its Italian and its English (the cross-reference lines too:
    'cumün (= comün)' once had neither, owner 2026-10-28)."""
    bad = []
    for r in lookup_rows(page):
        head_col = next(iter(r))                      # the look-up language: one headword per row
        if not r["_head"].strip():
            bad.append(f"empty headword in section {r['_section']}")
        for c in ("Dialett", "Italiano", "English"):
            if c != head_col and any(not s.strip() for s in r["_senses"][c]):
                bad.append(f"{r['_head'][:50]!r}: no {c}")
    report(bad, f"rows with a missing translation on {page}")


@pytest.mark.parametrize("page", PAGES)
def test_no_repeated_sense(page):
    """A row never shows the same sense twice (rügà once had 'mescolare' twice, 2026-10-28)."""
    bad = []
    for r in lookup_rows(page):
        cols = [c for c in ("Dialett", "Italiano", "English") if c in r]
        senses = list(zip(*(r["_senses"][c] for c in cols)))
        dup = {s for s in senses if senses.count(s) > 1}
        if dup:
            bad.append(f"{r['_head'][:40]!r}: {min(dup)}")
    report(bad, f"rows repeating a sense on {page}")


def test_no_double_arrow():
    """Each line of the PDF has one arrow between headword and translations ('cumün → → comün', 2026-10-28)."""
    bad = [l.strip() for p in pdf_pages("Dictionary/arogno-dictionary.pdf") for l in p.splitlines()
           if re.search(r"→\s*→", l)]
    bad += [f"{page}: {l[:80]}" for page in PAGES for f in letter_pages(page)
            for l in f.read_text().splitlines() if re.search(r"→\s*→", l)]
    report(bad, "lines with a double arrow")


def test_alternate_spellings_have_their_own_line():
    """Every spelling in etc/spelling_variants.csv can be looked up: it is a headword, or it has an
    'alt (= main)' line with the main entry's senses, or it differs from a headword only by accents or a
    doubled letter (it then sorts next to it; owner 2026-10-15)."""
    rows = lookup_rows("dialett.md")
    heads = {}
    for r in rows:
        for f in re.split(r"\s+/\s+|\s+o\s+", re.sub(r"\s*\*.*$", "", r["_head"])):
            # a word can head several rows (adess of the owner's spreadsheet and adess of Rögn)
            heads.setdefault(build.key(f.replace("†", "").strip()), []).append(r)
    refs = {build.key(r["_head"].split(" (= ")[0]): r for r in rows if " (= " in r["_head"]}
    near = {build.same_letters(h) for h in heads}
    bad = []
    for v in read_csv(ETC / "spelling_variants.csv"):
        forms = [f.strip() for f in [v["Headword"]] + v["Variants"].split(";") if f.strip()]
        for f in (x for y in forms for x in build.SPELLINGS.split(re.sub(r"\([^)]*\)", "", y).strip())):   # nef / fioca
            k = build.key(f)
            if k in heads or k in refs or build.same_letters(f) in near:
                if k in refs:
                    main = build.key(refs[k]["_head"].split(" (= ")[1].rstrip(")"))
                    ms = heads.get(main, [])
                    if ms and all(set(refs[k]["_senses"]["Italiano"]) - set(m["_senses"]["Italiano"]) for m in ms):
                        bad.append(f"{f!r}: senses differ from {main!r}")
                continue
            bad.append(f"{f!r} ({';'.join(forms)}) cannot be looked up")
    report(bad, "alternate spellings")


@functools.cache
def lookup_rows_dialett():
    return lookup_rows("dialett.md")


def word_classes():
    """Part of speech of every dialect headword, from pipeline/data/dictionary.csv."""
    out = {}
    for w in read_csv(DATA / "dictionary.csv"):
        out.setdefault(build.key(w["dialect"]), set()).add(w["pos"])
    return out


def test_homographs_keep_each_part_of_speech():
    """A noun and an adjective written alike stay two senses with two labels (frecc, owner 2026-10-28)."""
    classes = word_classes()
    labels = {"noun": "n.", "adjective": "adj.", "verb": "v.", "adverb": "adv."}
    bad = []
    for r in lookup_rows("dialett.md"):
        k = headword(r["_head"])
        for pos in classes.get(k, set()) & set(labels):
            # another region's chi (here) is in the row of the Rögn chì / chi (2026-12-21)
            if not any(f"*{labels[pos]}" in x["_head"] and (k == headword(x["_head"]) or k in headword(x["_head"]).split(" / ")) for x in lookup_rows_dialett()):
                bad.append(f"{r['_head'][:60]!r}: no {labels[pos]} label")
    report(bad, "homographs missing a part of speech")


def test_adjectives_show_both_genders():
    """Every adjective is shown masculine/feminine (bagnaa/bagnada; owner 2026-10-28), unless
    etc/parts_of_speech.csv says it has none ('-'). The adjective of a homograph row (frecc, noun and
    adjective) shows it too."""
    none = {build.key(r.get("Headword") or r.get("Form") or "") for r in read_csv(ETC / "parts_of_speech.csv")
            if (r.get("Feminine") or "").strip() == "-"}
    adjectives = {build.key(w["dialect"]): w for w in read_csv(DATA / "dictionary.csv") if w["pos"] == "adjective"}
    shown = {}
    for r in lookup_rows("dialett.md"):
        if "*adj." in r["_head"] or " *adj.*" in r["_head"]:
            shown[headword(r["_head"].split("/")[0])] = r["_head"]
    bad = []
    for k, w in adjectives.items():
        if k in none or not w["feminine"] and k in none:
            continue
        row = next((r["_head"] for r in lookup_rows("dialett.md") if headword(r["_head"]) == k
                    or headword(r["_head"]).split("/")[0] == k), None)
        if row is None:
            continue                                   # another region's word, merged: checked elsewhere
        if w["feminine"] and w["feminine"] != "-" and build.key(w["feminine"]) not in build.key(row):
            bad.append(f"{w['dialect']!r}: feminine {w['feminine']!r} not shown in {row[:60]!r}")
    report(bad, "adjectives without their feminine")


def test_nouns_show_gender_and_plural():
    """Every noun shows its gender and plural: 'purcel n. m., pl. purcei' (owner, 2026-10-15)."""
    bad = []
    for r in lookup_rows("dialett.md"):
        for label in re.findall(r"\*(n\.[^*]*)\*", r["_head"]):
            if not re.match(r"n\. [mf]\., pl\. \S", label):
                bad.append(f"{r['_head'][:60]!r}")
    report(bad, "nouns without gender or plural")


# the five verb headwords that are not infinitives, so they have no forms to show (step 5 lists them too)
NOT_INFINITIVE = {"taass", "vann", "punda giò", "sgraffirala", "ciapàr = take myself"}


def test_verbs_show_three_forms():
    """Every verb shows infinitive, 1st person singular and participle: 'truà v. (trövi, truaa)'
    (owner, 2026-10-28)."""
    bad = []
    for r in lookup_rows("dialett.md"):
        for label in re.findall(r"\*(v\.[^*]*)\*", r["_head"]):
            if headword(r["_head"]) in NOT_INFINITIVE:
                continue
            if not re.match(r"v\. \(.+, .+\)$", label):
                bad.append(f"{r['_head'][:60]!r}")
    report(bad, "verbs without their 1st singular and participle")


def test_verb_forms_without_page():
    """A form in etc/verb_forms_without_page.csv is shown in the dictionary without † and its verb has no
    verb page (owner, 2026-11-30: possi of pusà, which the dictionary showed as the predicted pusi †)."""
    from conftest import CLDF, VERBS
    entries = {e["ID"]: e for e in read_csv(CLDF / "entries.csv")}
    cells = {(entries[p["Entry_ID"]]["Headword"], p["Tense"], p["Person"]): p for p in read_csv(CLDF / "paradigms.csv")
             if not entries[p["Entry_ID"]]["Conjugation_Class"]}
    titles = {re.sub(r" †$", "", re.search(r"^# (.+)$", p.read_text(encoding="utf-8"), flags=re.M).group(1))
              for p in VERBS.glob("*.md") if p.name != "README.md"}
    labels = {}
    for r in lookup_rows("dialett.md"):
        # a head with its spellings (scperà / sperà) gives the label to each
        for h in headword(r["_head"]).split(" / "):
            labels.setdefault(h, []).extend(re.findall(r"\*(v\.[^*]*)\*", r["_head"]))
    bad = []
    for r in read_csv(ETC / "verb_forms_without_page.csv"):
        p = cells.get((r["Headword"], r["Tense"], r["Person"]))
        # two forms found for one cell share it (i cosctan / i costan, 2026-12-21)
        # as the verb tables show it (la pregaa is l’a pregaa, owner 2026-11-30)
        shown = build.shown_form(r["Headword"], r["Tense"], r["Form"], {})
        if not p or shown not in p["Form"].split(" / ") or p["Status"] != "attested":
            bad.append(f"{r['Headword']}: {r['Form']!r} is not an attested form in cldf/paradigms.csv")
        if r["Headword"] in titles:
            bad.append(f"{r['Headword']}: has a verb page")
        if (r["Tense"], r["Person"]) == ("presente", "1s") and not any(
                re.match(rf"v\. \((?:[^,]* / )?{re.escape(shown)}( / [^,]*)?,", lab)
                for lab in labels.get(build.key(r["Headword"]), [])):
            bad.append(f"{r['Headword']}: the dictionary shows {labels.get(build.key(r['Headword']))}, not {r['Form']!r}")
    report(bad, "verb forms without a page not shown as agreed")


def test_no_doubled_to():
    """English verbs are 'to …' once ('to to arrive', 2026-10-28)."""
    bad = [f"{p}: {l[:80]}" for p in PAGES for f in letter_pages(p)
           for l in f.read_text().splitlines() if re.search(r"\bto to\b", l)]
    report(bad, "lines with 'to to'")


@pytest.mark.parametrize("page", ["italiano.md", "english.md"])
def test_lookup_gives_the_rogn_word(page):
    """Looking up from Italian or English, another region's word is left out when Rögn has the same word
    (owner, 2026-10-14): a row never mixes Rögn with other regions."""
    bad = []
    for r in lookup_rows(page):
        regions = r["_senses"]["Region"]
        if "Rögn" in regions and any(x != "Rögn" for x in regions):
            bad.append(f"{r['_head'][:40]!r}: {regions}")
    report(bad, f"rows mixing Rögn with other regions on {page}")


def test_readme_counts_match_pages():
    """Dictionary/README.md counts the entries of dictionary.csv and the rows of each look-up page."""
    text = (DICT / "README.md").read_text()
    counts = dict(re.findall(r"\[(\w+)\]\(\w+\.md\) \| [^|]+ \| (\d+)", text))
    n_entries = len(read_csv(DATA / "dictionary.csv"))
    bad = []
    if int(counts.get("Dialett", -1)) != n_entries:
        bad.append(f"Dialett: README says {counts.get('Dialett')}, dictionary.csv has {n_entries}")
    report(bad, "counts that do not match")


def test_every_entry_has_a_part_of_speech():
    """Every dictionary entry in cldf/ has a part of speech (owner, 2026-10-29; until then the build only
    warned). Nouns get it from their article, table verbs from their table, the rest from
    etc/parts_of_speech.csv or etc/words_from_texts.csv."""
    from conftest import CLDF
    bad = [f"{e['Headword']!r} ({e['Language_ID']})" for e in read_csv(CLDF / "entries.csv")
           if e["Status"] != "rejected" and not e["Part_Of_Speech"]]
    report(bad, "entries without a part of speech")


def test_curation_rows_all_match():
    """Every row of etc/ that names an entry matches one: the build's 'matched no entry' warnings are
    failures here (a renamed headword left 'ungia / unghie: uncc' behind in parts_of_speech.csv, 2026-10-29)."""
    import subprocess
    import sys
    from conftest import ROOT
    r = subprocess.run([sys.executable, "step3_make_cldf.py"], cwd=ROOT / "pipeline", capture_output=True,
                       text=True, check=False)
    bad = [line.strip() for line in (r.stdout + r.stderr).splitlines()
           if "matched no" in line or "matched nothing" in line]
    report(bad, "curation rows that match nothing")


def test_pdf_and_pages_list_the_same_headwords_in_the_same_order():
    """The PDF and the Markdown pages are rendered from one model (pipeline/dictionary_model.py, owner
    2026-10-29), so each look-up lists the same headwords in the same order in both."""
    import html
    from conftest import ROOT
    page = ROOT / "pipeline" / "cache" / "print_dictionary.html"
    if not page.exists():
        pytest.skip("the dictionary PDF has not been printed")
    text = html.unescape(page.read_text(encoding="utf-8"))
    parts = re.split(r'<div class="part" id="part-\d">', text)[1:]
    bad = []
    for part, md in zip(parts, PAGES):
        # a verb's headword is a link to its page (2026-10-30): compare the text only
        pdf_heads = [build.key(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r'<div class="e"><b>(.*?)</b>', part)]
        md_heads = [build.key(re.sub(r" \*.*$", "", r["_head"].split(" · ")[0]).replace(" ⚠", ""))
                    for r in lookup_rows(md) if not r["_head"].startswith("[")]
        if pdf_heads != md_heads:
            i = next((i for i, (x, y) in enumerate(zip(pdf_heads, md_heads)) if x != y), min(len(pdf_heads), len(md_heads)))
            bad.append(f"{md}: first difference at row {i}: PDF {pdf_heads[i:i + 2]}, page {md_heads[i:i + 2]}")
    report(bad, "look-ups that differ between the PDF and the pages")


def test_no_empty_source_links():
    """2026-11-10: bürlà denta, a verb with a particle given only in etc/verb_details.csv, had no source, and its
    dictionary row linked to the bare raw repository (…/blob/main/). Every source link must name a document."""
    failures = [f"{p.name}:{n}: {line[:80]}" for p in sorted(DICT.rglob("*.md"))
                for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if "/blob/main/)" in line]
    report(failures, "dictionary rows linking to no document")


def test_quoted_dialogue_is_not_a_word():
    """2026-12-21, in giro per l'Europa: short lines of dialogue such as (V)«Coraggio.» / “Curagg.” became
    dictionary words, because the full stop hidden by the closing quotation mark was not seen. A quoted line
    that ends in . ! or ? is a sentence (kind expression), as is one without quotation marks."""
    import step2_find_pairs_and_verbs as step2
    cases = [("(V)«Coraggio.»", "“Curagg.”"), ("«Una serata?»", "“Na sirada?”"),
             ("“Avete fame?” — “Sempre.”", "“Ghii fam?” – “Sempru.”"), ("provvidenza divina.”", "Pruvidenza divina”"),
             ("Coraggio.", "Curagg.")]
    bad = [it for it, di in cases if step2.kind_of(it, di) != "expression"]
    assert not bad, f"{len(bad)} quoted sentences taken as words: {bad}"
    assert step2.kind_of("il freddo", "al frecc") == "word"


@pytest.mark.parametrize("page", PAGES)
def test_every_entry_is_on_its_letter_page(page):
    """Each look-up is an index and a page per letter (owner, 2026-12-21). Every entry of the dictionary model
    is on the page of its letter, once and in order, and the index counts each page's words. An entry without
    the look-up's word (no Italian yet) has no letter and is left out there."""
    import dictionary_model
    book = dictionary_model.load()
    part = dict(zip(["dialett.md", "italiano.md", "english.md"], book["parts"]))[page]
    stem, bad = page.removesuffix(".md"), []
    index = dict(re.findall(r"\| \[(\w)\]\(" + stem + r"/\w\.md\) \| (\d+) \|", (DICT / page).read_text(encoding="utf-8")))
    on_page = {}
    for r in lookup_rows(page):
        on_page.setdefault(r["_section"], []).append(r["_head"].replace(" ⚠", ""))
    for s in part["sections"]:
        if s["letter"] == "#":
            bad += [f"{e['head']!r} is on no page" for e in s["entries"] if not e["no_word"]]
            continue
        want = [" · ".join(e["words"]) if part["head"] == "dialect" else e["head"] for e in s["entries"]]
        got = on_page.pop(s["letter"], [])
        if [build.cell(w) for w in want] != [build.cell(g) for g in got]:
            bad.append(f"{s['letter']}: {len(got)} rows on the page, {len(want)} entries, or in another order")
        if index.get(s["letter"]) != str(len(want)):
            bad.append(f"{s['letter']}: the index says {index.get(s['letter'])}, not {len(want)}")
    report(bad + [f"a page for {x}, which has no entries" for x in on_page], f"letters of {page}")


@pytest.mark.parametrize("page", PAGES)
def test_every_row_links_to_its_source_in_full(page):
    """↗ is always a link with its address written out. Numbered reference links ([↗][12]), used for a few hours on
    2026-12-21, left 983 rows of dialett.md with plain text: GitHub stops resolving them in a long page."""
    link = re.compile(r"\[↗\]\(https://github\.com/\S+?/blob/main/[^)\s]+\)")
    bad = [f"{r['_head'][:40]!r}: {s!r}" for r in lookup_rows(page) for s in r["_senses"]["Source"]
           if not all(link.fullmatch(x) for x in s.split())]
    assert any(link.search(r["Source"]) for r in lookup_rows(page))
    report(bad, f"source links on {page}")


def test_links_between_pages_lead_somewhere():
    """Every link from README.md, TO-CHECK.md and the dictionary's pages to another page of the repository leads to a
    file that exists (2026-12-21: TO-CHECK.md linked to the letters of italiano.md, now pages of their own)."""
    from urllib.parse import unquote
    from conftest import ROOT
    bad = [f"{f.relative_to(ROOT)} -> {t}" for f in [ROOT / "README.md", ROOT / "TO-CHECK.md", *sorted(DICT.rglob("*.md"))]
           for t in sorted(set(re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", f.read_text(encoding="utf-8"))))
           if not (f.parent / unquote(t)).exists()]
    report(bad, "links to pages that do not exist")


# pairs left as two rows: Basso Ceresio's rügà is under R, beside the line rügà (= trüsà), and trüsà under T
DIFFERENT_WORDS = {("rügà", "trüsà / rügà")}


def test_one_entry_per_word_however_spelled():
    """2026-12-21 (owner: corp and còrp, both corpo, were two entries; 85 pairs in all, 35 of them Rögn). Two rows of
    the Dialett look-up never have the same part of speech, an Italian word in common and spellings that differ only
    by an accent, an apostrophe or a doubled letter. Rögn spellings go in etc/spelling_variants.csv; another
    region's are folded by the model."""
    import dictionary_model
    groups = {}
    for e in dictionary_model.entries(dictionary_model.load(), "dialect"):
        if " (= " in e["head"]:
            continue
        for s in e["senses"]:
            italian = {build.plain(build.bare(w)) for w in build.split_translation(s["italian"].replace("†", ""))}
            for f in build.SPELLINGS.split(re.sub(r"\s*\([^)]*\)|†", "", s["dialect"])):
                groups.setdefault((build.same_letters(f.split("/")[0]), s["pos"]), []).append((e["head"], italian))
    bad = {tuple(sorted((a, b))) for g in groups.values() for i, (a, x) in enumerate(g) for b, y in g[i + 1:]
           if a != b and x & y}
    report([f"{a} | {b}" for a, b in sorted(bad - DIFFERENT_WORDS)], "words with two entries")


def test_folded_spellings_are_shown():
    """The cases of 2026-12-21: the other spelling is right after the headword, with its region when that is known and
    both sources; no English word is lost. A spelling only worked out from a plural or feminine (ciar from
    ciara, ilegal from ilegala) is not shown as a spelling: the form found is, with the main word (owner, same day)."""
    rows = {r["_head"].split(" *")[0]: r for r in lookup_rows("dialett.md")}
    corp, col = rows["corp / còrp"], rows["col / coll (Basso Ceresio)"]
    assert corp["Italiano"] == "corpo" and corp["Region"] == "Rögn" and len(corp["Source"].split()) == 2
    assert "collo-nuca" in col["Italiano"]
    assert rows["efet / efett"]["Italiano"] == "effetto"
    butega = rows["butéga / butega"]                           # both in the lessons; the plural from in giro per l'Europa
    assert butega["English"] == "shop, workshop" and "pl. butegh*" in butega["_head"]
    for head in ("ciaar/ciara", "illegal/ilegala", "prossim/prossima / prosima"):
        assert head in rows, head


def test_spelling_variants_are_written_in_the_documents():
    """2026-12-21 (owner: "You're inferring an alternative spelling??"): ciar, ilegal and prosim, worked out from
    ciara, ilegala and prosima, were listed as spellings. Every spelling in etc/spelling_variants.csv is
    a word of a course document or of the owner's notes. Needs the private raw/ submodule."""
    import lexicon
    if not lexicon.TEXT.is_dir():
        pytest.skip("needs the private text in raw/extracted/")
    words = {scope: {build.key(w) for w in ws} for scope, ws in lexicon.attested_words().items()}
    bad = []
    for r in read_csv(ETC / "spelling_variants.csv"):
        have = words["rogn" if r["Language_ID"] == "rogn" else "any"]
        for f in r["Variants"].split(";"):
            missing = [w for w in re.findall(r"[^\W\d_]+", build.key(f)) if w not in have]
            if missing:
                bad.append(f"{r['Headword']}: {f.strip()!r}")
    report(bad, "spellings that no document has")
