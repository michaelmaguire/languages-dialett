"""The verb pages (Verbs/*.md)."""
import re

import pytest

from conftest import VERBS, report, table_rows

PAGES = sorted(p for p in VERBS.glob("*.md") if p.name != "README.md")
SECTIONS = ["Infinitive", "Indicativo", "Condizionale", "Congiuntivo", "Imperativo"]
PERSONS = ["mi", "ti", "le / lü", "nüm", "vialtri", "lur"]
IMPERATIVE = ["ti", "nüm", "vialtri"]


def test_there_are_verb_pages():
    assert len(PAGES) > 100, f"only {len(PAGES)} verb pages"


def test_same_sections_in_order():
    """Every verb page has the same sections, in the same order (decided 2026-10-14)."""
    bad = []
    for p in PAGES:
        found = re.findall(r"^## (.+)$", p.read_text(), flags=re.M)
        if found != SECTIONS:
            bad.append(f"{p.name}: {found}")
    report(bad, "verb pages with other sections")


def test_infinitive_table():
    """The Infinitive table gives Dialett, Italiano and English, the English as 'to …'."""
    bad = []
    for p in PAGES:
        # 'Dialett †' when the infinitive itself is inferred
        rows = [cells for section, header, cells in table_rows(p)
                if header[0].startswith("Dialett") and header[1:3] == ["Italiano", "English"]]
        if not rows:
            bad.append(f"{p.name}: no infinitive table")
            continue
        di, it, en = rows[0][:3]
        if not (di.strip("* ") and it and en):
            bad.append(f"{p.name}: empty cell in {rows[0][:3]}")
        elif not en.startswith("to ") or en.startswith("to to "):
            bad.append(f"{p.name}: English {en!r}")
    report(bad, "verb pages with a wrong infinitive table")


def tense_tables(p):
    """(section, header, rows) of each conjugation table: the tables whose first column is the person."""
    tables, cur = [], None
    for section, header, cells in table_rows(p):
        if header[0] != "":
            continue
        if cur is None or cur[1] is not header:
            cur = (section, header, [])
            tables.append(cur)
        cur[2].append(cells)
    return tables


def test_every_person_in_every_table():
    """Each tense table lists the six persons in order (the imperative: ti, nüm, vialtri), with a form
    in every cell."""
    bad = []
    for p in PAGES:
        for section, header, rows in tense_tables(p):
            want = IMPERATIVE if section == "Imperativo" else PERSONS
            got = [r[0].strip("*") for r in rows]
            if got != want:
                bad.append(f"{p.name} {header[1:]}: persons {got}")
            for r in rows:
                for tense, form in zip(header[1:], r[1:]):
                    if not form.strip():
                        bad.append(f"{p.name}: {tense}, {r[0].strip('*')} is empty")
    report(bad, "tense tables with a missing person or form")


def test_inferred_column_marked_in_heading_only():
    """A fully inferred column carries † in its heading and not on each form (decided 2026-10-14)."""
    bad = []
    for p in PAGES:
        for section, header, rows in tense_tables(p):
            for i, tense in enumerate(header[1:], 1):
                if "†" in tense and any("†" in r[i] for r in rows):
                    bad.append(f"{p.name}: {tense}")
    report(bad, "columns marked † in the heading and on forms")


def test_index_lists_every_page():
    """Verbs/README.md links every verb page, and every link there leads to a page."""
    text = (VERBS / "README.md").read_text()
    links = set(re.findall(r"\]\(([^)/]+\.md)\)", text))
    pages = {p.name for p in PAGES}
    bad = [f"not in the index: {n}" for n in sorted(pages - links)] + \
          [f"no such page: {n}" for n in sorted(links - pages - {"README.md"})]
    report(bad, "mismatches between the verb index and the pages")


@pytest.mark.parametrize("page", PAGES[:1] or [None])
def test_no_doubled_to(page):
    """No 'to to' on any verb page (2026-10-28)."""
    bad = [f"{p.name}: {line[:80]}" for p in PAGES for line in p.read_text().splitlines()
           if re.search(r"\bto to\b", line)]
    report(bad, "lines with 'to to'")


def test_pdf_and_pages_show_the_same_verbs_and_forms():
    """The PDF sheets and the pages are rendered from one model (pipeline/verbs_model.py, owner 2026-10-30):
    the same verbs in the same order (the index's), and every tense table with the same forms and the same
    † on each form."""
    import html
    from conftest import ROOT
    page = ROOT / "pipeline" / "cache" / "print_verbs.html"
    if not page.exists():
        pytest.skip("the verbs PDF has not been printed")
    text = html.unescape(page.read_text(encoding="utf-8"))
    sheets = re.split(r'<section id="v-\d+"[^>]*>', text)[1:]
    order = re.findall(r"^\| \[[^]]+\]\(([^)]+\.md)\)", (VERBS / "README.md").read_text(), flags=re.M)
    bad = [] if len(sheets) == len(order) else [f"{len(sheets)} sheets in the PDF, {len(order)} verbs in the index"]
    for name, sheet in zip(order, sheets):
        pdf = [re.sub(r"<sup>†</sup>", " †", c) for c in re.findall(r"<td>(.*?)</td>", sheet)]
        md = [c for _, _, rows in tense_tables(VERBS / name) for row in rows for c in row[1:]]
        if pdf != md:
            i = next((i for i, (x, y) in enumerate(zip(pdf, md)) if x != y), min(len(pdf), len(md)))
            bad.append(f"{name}: form {i}: PDF {pdf[i:i + 1]}, page {md[i:i + 1]}")
    report(bad, "verbs that differ between the PDF and the pages")


def test_phrasal_verbs_on_their_base_page():
    """A verb with a particle (na giò, tacà sü) has no page of its own: it is listed under "Also" on the page of
    the verb it is made from (owner, 2026-11-10: "Also: tacà là = aggiungere, tacà sü = appendere" on tacà's
    page). Reflexives with a particle (setas giò, vöras ben) keep their own pages. Every row of
    etc/verb_details.csv with a particle and merge_into must be listed on its base verb's page."""
    import csv
    import sys
    from conftest import ROOT
    sys.path.insert(0, str(ROOT / "pipeline"))
    import verb_conjugator as conjugate
    bad = []
    texts = {p.name: p.read_text() for p in PAGES}
    for name, text in texts.items():
        head, particle = conjugate.split_infinitive(re.search(r"^# (.+)$", text, flags=re.M).group(1).rstrip(" †"))
        reflexive = head.endswith(("as", "ss")) and len(head) > 3
        if particle and not reflexive:
            bad.append(f"{name}: a verb with a particle has its own page")
    rows = list(csv.DictReader((ROOT / "etc" / "verb_details.csv").open()))
    italian = {r["italian"]: r for r in rows}
    for r in rows:
        if not (r["merge_into"] and conjugate.split_infinitive(r["dialect"].split(" / ")[0])[1]):
            continue
        base = italian.get(r["merge_into"], {})
        page = next((n for n, t in texts.items() if re.search(rf"^\| \*\*[^|]*\*\* \| {re.escape(r['merge_into'])}\b", t, flags=re.M)), None)
        if not page:
            bad.append(f"{r['dialect']}: no page for its base verb {r['merge_into']} ({base.get('dialect', '?')})")
        elif not re.search(rf"^\*\*Also:\*\*.*\*{re.escape(r['dialect'].split(' / ')[0])}\*", texts[page], flags=re.M):
            bad.append(f"{r['dialect']}: not listed under Also on {page}")
    report(bad, "verbs with a particle not on their base verb's page")


def test_links_to_verb_pages_lead_somewhere():
    """Every link to a verb page from the generated Markdown leads to a page that exists (2026-11-10: when the
    verbs with a particle lost their pages, the grammar's table of na föra, catà fö and met sü dropped out
    unnoticed; their links now lead to the base verb's page)."""
    from urllib.parse import unquote
    from conftest import ROOT
    bad = []
    for folder in ("Dictionary", "Expressions", "Verbs", "Grammar"):
        for page in (ROOT / folder).rglob("*.md"):
            for target in re.findall(r"\]\(((?:\.\./)?Verbs/[^)#]+\.md|[^)/#]+\.md)\)", page.read_text()):
                if "Verbs/" not in target and folder != "Verbs":
                    continue
                path = (page.parent / unquote(target)).resolve()
                if not path.exists():
                    bad.append(f"{folder}/{page.name} -> {target}")
    for target in re.findall(r"\]\((Verbs/[^)#]+\.md)\)", (ROOT / "README.md").read_text() + (ROOT / "TO-CHECK.md").read_text()):
        if not (ROOT / unquote(target)).exists():
            bad.append(f"README/TO-CHECK -> {target}")
    report(bad, "links to verb pages that do not exist")


def test_auxiliary_is_written_l_a():
    """In a compound tense the auxiliary is l'a, never la (la fai, la ciapaa na piumba): the owner asked for
    it to be corrected as a typo wherever we show it, 2026-11-30. Checked in the 3rd person of the passato
    prossimo and in the expressions; raw/ keeps the teacher's spelling."""
    from conftest import CLDF, read_csv
    participle = r"(?:\w+(?:aa|üü|ii)|fai|dai|dii|visct|töi|metüü)"
    pat = re.compile(rf"(?<![\w'’])la {participle}(?!\w)", re.I)
    bad = [f"{p['ID']}: {p['Form']!r}" for p in read_csv(CLDF / "paradigms.csv")
           if p["Tense"] == "passato prossimo" and p["Person"] == "3s" and pat.search(p["Form"])]
    bad += [f"{x['ID']}: {x['Primary_Text'][:70]!r}" for x in read_csv(CLDF / "examples.csv")
            if x["Language_ID"] == "rogn" and x["Status"] != "rejected" and pat.search(x["Primary_Text"])]
    report(bad, "la written for the auxiliary l'a")


def test_participle_is_the_one_the_lessons_teach():
    """A participle written in a lesson's verb table (eva dormii, lesson 18) is the verb's participle, whatever a
    story writes once: u dörmii of in giro per l'Europa had replaced dormii in the grammar and in most of the
    verb's compound tenses (owner, 2026-12-21). etc/verb_details.csv can still give another (pp)."""
    from conftest import CLDF, DATA, ETC, build, read_csv
    entries = {e["ID"]: e for e in read_csv(CLDF / "entries.csv")}
    verb_of = {}
    for s in read_csv(CLDF / "senses.csv"):
        if entries[s["Entry_ID"]]["Conjugation_Class"]:
            verb_of.setdefault(build.key(s["Description"]), s["Entry_ID"])
    participle = {p["Entry_ID"]: p["Form"] for p in read_csv(CLDF / "paradigms.csv") if p["Tense"] == "participio passato"}
    details = {build.key(r["italian"]): r for r in read_csv(ETC / "verb_details.csv")}
    taught = {}
    for r in read_csv(DATA / "extracted_verb_forms.csv"):
        name = build.key(r["verb_italian"])
        words = re.sub(r"\([^)]*\)", "", r["form"]).split()
        if r["canonical"] == "yes" and r["person"] == "1s" and len(words) == 2 and not details.get(name, {}).get("pp") \
                and r["tense"] in ("passato prossimo", "trapassato prossimo", "futuro prossimo", "condizionale passato"):
            taught.setdefault(name, set()).add(words[1])
    checked = {n: f for n, f in taught.items() if participle.get(verb_of.get(n))}
    assert "dormire" in checked, "the case this test is for is not checked"
    report([f"{n}: {participle[verb_of[n]]!r}, but the lessons write {sorted(f)}" for n, f in checked.items()
            if not f & set(participle[verb_of[n]].split(" / "))], "participles that are not the lessons'")


def test_no_che_in_verb_forms():
    """The subjunctive's che (that) is not part of the form: che i fagan stood beside i faga (owner, 2026-12-21)."""
    from conftest import CLDF, read_csv
    report([f"{p['ID']}: {p['Form']!r}" for p in read_csv(CLDF / "paradigms.csv")
            if re.search(r"(^|/ )che ", p["Form"])], "verb forms with che")
