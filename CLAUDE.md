# languages-dialett: notes for Claude

This file is loaded automatically by Claude Code. It records what the repo is, how it is built and the
decisions already made, so work can resume from a fresh context.

## What this is

A public GitHub repo (`michaelmaguire/languages-dialett`) that is a **cldfbench dataset** (id `rogn`): material
from a weekly course in the Lombard dialect of Arogno (*Rögn*), Lugano district, Ticino. The owner,
Michael Maguire, is a native English speaker who reads Italian. Until 2026-10-14 everything lived in a
`Dialect/` folder; it was moved to the repository root so the repo follows cldfbench conventions (one
dataset per repository, ready for a Zenodo release). For a while `Dialect/` kept copies of the dictionary and
verb PDFs at their old shared URLs; the owner had them removed on 2026-10-19, so those old links no longer work.
The repository itself was renamed on GitHub from `languages` to `languages-dialett` at the same time;
GitHub redirects the old URLs, so never create a new repo called `languages`, or the redirects break. The local checkout may still be in a folder called `languages`.

Course documents (Word, PDF, some scanned) go in `raw/`. A Python pipeline turns them, with the curation
in `etc/`, into a CLDF dataset in `cldf/`, and from that into a three-language dictionary, expression
pages grouped by topic, 501-Verbs-style conjugation charts, a bilingual grammar and four printable PDFs.

## Layout (cldfbench conventions: raw/ → etc/ → cldf/)

```
README.md, TO-CHECK.md       GENERATED from cldf/ (README intro from pipeline/templates/readme_intro.md);
                             TO-CHECK.md is in Italian, for checking with the teacher (owner, 2026-10-14)
CLAUDE.md                    this file
raw/                         SOURCE DATA, never modified: course documents, the owner's spreadsheet
                             (Rosetta Stone_….xlsx) and notes_added_by_hand.csv (owner's handwritten notes).
                             A private git submodule (michaelmaguire/languages-dialett-raw, SSH URL): the
                             build must keep working without it (see "Building")
etc/                         CURATION: every decision and correction (see etc/README.md). Edit these.
cldf/                        THE CLDF DATASET (Dictionary module, https://cldf.clld.org/). Regenerated from
                             etc/ + the extraction of raw/ saved in pipeline/data/ on every build by
                             cldfbench: NEVER edit by hand.
cldfbench_rogn.py            cldfbench dataset definition; makecldf calls pipeline/lexicon.py
metadata.json                cldfbench metadata: licence CC-BY-4.0, creator Michael Maguire (owner's choice)
setup.py, setup.cfg, test.py registers the dataset with cldfbench (`pip install -e .`, then `cldfbench ls rogn`);
                             `pytest` runs the standard pytest-cldf validation
CONTRIBUTORS.md, LICENSE, .zenodo.json   cldfbench / Zenodo release files (hand-written)
ANKI-FLASHCARDS.md           hand-written: the Anki deck script (pipeline/tool_flashcards.py), how to import and update
Dictionary/ Expressions/ Verbs/ Grammar/   GENERATED from cldf/ (pages cleared and rewritten every build; the
                             PDFs are kept until step 5 replaces them). Do not commit while a build is running
ATTRIBUTIONS.md              hand-written: thanks, authors, tools, what Claude generated. Printed after the
                             cover of all four PDFs. Add a row when a new document brings in a new author.
                             The teacher, Guido Casellini, is credited at the owner's request.
pipeline/                    the build: README.md there has the data-flow diagram and all file roles
```

## Building

```sh
pipeline/build_all.sh
```

| Step | Script | Reads | Writes |
|---|---|---|---|
| 1 | `step1_extract_text.py` | `raw/*.docx`, `*.pdf` | `raw/extracted/lesson_text/*.txt` (private); new rows in `etc/lesson_sources.csv` |
| 2 | `step2_find_pairs_and_verbs.py` | the text, `etc/lesson_sources.csv`, `raw/notes_added_by_hand.csv` | full `extracted_pairs.csv` and `unparsed_lines.csv` in `raw/extracted/` (private); public `pipeline/data/extracted_pairs.csv` (without the lines of texts) and `extracted_verb_forms.csv` |
| 3 | `step3_make_cldf.py` → `cldfbench_rogn.py` → `lexicon.py` | step 2 output + all of `etc/` + owner's spreadsheet and notes (from `raw/`, else `pipeline/data/owner_*.csv`) | fresh `pipeline/data/owner_*.csv` copies when `raw/` is there; `cldf/` from scratch; then `cldf validate` (build stops if invalid) |
| 4 | `step4_build_pages.py` (+ `grammar.py`, `dictionary_model.py`, `expressions_model.py`, `verbs_model.py`, `grammar_model.py`) | `cldf/` only (the grammar from `cldf/grammar/`) | all Markdown; the models `pipeline/cache/*_model.json`; `pipeline/data/dictionary.csv`, `expressions.csv`, `verb_tables.csv` |
| 5 | `step5_build_pdfs.py` (+ `grammar.py`) | the four models (from step 4) with `pipeline/templates/dictionary.html.j2`, `expressions.html.j2`, `verbs.html.j2`, `grammar.html.j2`, `pipeline/templates/cover_*.html`, `ATTRIBUTIONS.md` | the four PDFs |
| 6 | `step6_build_app_data.py` | the four models (from step 4) | `pipeline/cache/app_data.json` (not committed), or `--out FILE`: the phone app's data (owner, 2026-11-07). The app is in the separate repository `michaelmaguire/languages-dialett-app` (checked out beside this one); its `scripts/update-data.sh` runs this step into the app. Like the PDF, the app only renders the models: change what an entry shows in the model. |

**One model per book (owner, 2026-10-29).** The dictionary is built once as a structure,
`pipeline/dictionary_model.py` (look-ups, sections, headwords, senses, with every label, dagger and order
decided there), saved by step 4 and rendered twice: Markdown by step 4, the PDF by step 5 through the
Jinja2 template `pipeline/templates/dictionary.html.j2` (delimiters `[[ ]]`, `[% %]`). Change what the
dictionary shows in the model, never in one renderer; a test checks that the PDF and pages list the same
headwords in the same order. The expressions, the verbs and the grammar work the same way since 2026-10-30 (`expressions_model.py`,
`verbs_model.py`, `grammar_model.py` on top of `grammar.parse()`; templates `expressions.html.j2`,
`verbs.html.j2`, `grammar.html.j2`; each book with its own test). The verb forms themselves come from
`full_grid()` in step 4. Step 5 reads only the models, never `cldf/` directly.
**Links in the PDFs (owner, 2026-10-30):** read on screen, a verb in the dictionary and grammar PDFs links
to its page on GitHub (`…/blob/main/Verbs/<file>`). The links (class `web`) are styled exactly like the text
around them, so a printed copy shows nothing: a PDF link itself is never printed. Checked by rendering
every page before and after (only sub-pixel anti-aliasing moved) and by `tests/test_pdfs.py`. No links
between PDF files (they break when one is downloaded alone).
**File sizes (owner, 2026-12-21):** the PDFs are printed without accessibility tags (`--disable-pdf-tagging`; they
were most of the A4 dictionary's 6.8 MB); screen readers have the Markdown pages. Each
dictionary look-up is an index (`Dictionary/dialett.md`) and a page per letter (`Dictionary/dialett/s.md`), since one
page had grown to 660 KB; an entry without its Italian or English is on the Dialett pages only, with a build
warning (`dictionary_pages()` in step 4). Never use numbered reference links (`[↗][12]`) there: GitHub stops resolving
them in a long page (983 rows of `dialett.md` lost their link). To see whether GitHub shows a page, open it in a
browser: its first response says "truncated" for pages that do render.
**Binding margin (owner, 2026-10-30):** the PDFs are printed double-sided and punched for a binder, so the
binding side (left of odd pages, right of even ones; `@page :right` / `:left` in step 5) has 20 mm (verbs
21 mm) and the outer side 8 mm (9 mm): the text keeps its width, only shifted. The covers keep margin 0.
`tests/test_pdfs.py` measures it on every page.
**A5 books (owner, 2026-10-31):** for a print shop to make a glued softcover book; every A5 file is for the
book printer (owner: no colour or screen A5 version). Per book: `*_a5_book.pdf` (inside pages) and
`*_a5_book_cover_expresta.pdf`, `*_a5_book_cover_onlinedruck.pdf` (expresta.eu, onlinedruck.ch).
`print_book()` in step 5 lays the inside out from the same model and template output as the A4 PDF, with
`templates/title_page.html` (plain title page and its back: edition, licence) instead of the cover and book
margins, at A4, then scales it to A5 (x 148/210) with pypdf (draft in `pipeline/cache/`), adds blank pages to a
multiple of 4 (Expresta requires it; book printers fold sheets of four), and `print_ready()` makes it
black and white (owner: cheaper; only the cover in colour), PDF/X-3, output intent FOGRA52 (uncoated, owner's
choice), 2.5 mm white bleed (153 × 215 mm, TrimBox = A5; Expresta asks 2.5, onlinedruck.ch at least 2), no links:
Chrome's RGB greys become DeviceGray, near-black pure black, and Ghostscript (`gs`, `templates/pdfx_gray.ps`)
does the rest. Margins once scaled: 15 mm binding side, 8 mm outer (onlinedruck.ch: 8 mm from the spine, 5 mm
from the trim, so the page number is raised). Body text is about 6.5–6.8 pt.
`book_covers()` makes the cover per shop: back and spine from `templates/cover_back.html` (series, title, the
marker explanations moved from the front's `div.legend`, publisher), front = the A4 cover without its legend
(edition stays on the front), outer edges stretched into the 2.5 mm bleed; spine width from each shop's rule in
`SHOPS` for the papers assumed there (Expresta: book paper 80 g 0.1 mm, laminated 315 g cover 0.31 mm;
onlinedruck: 80 g high-white uncoated, volume 1.3); spine text only from 6 mm. CMYK PDF/X-3 with PSO Coated v3
(FOGRA51) embedded (`templates/pdfx_cmyk.ps`), from `~/.local/share/color/icc/PSOcoated_v3.icc` (eci.org;
covers skipped without it). The A4 PDFs keep the legend on their covers. Owner removed the cover jokes
"(N of them a bit ⚠)" (dictionary) and "now with … forms nobody actually taught us" (verbs), 2026-10-31.
Tests check sizes, boxes, PDF/X marking, fonts, margins, ink (no C/M/Y inside), text against the A4 version,
spine widths and where the legend and edition are.
**Typesetting review (owner, 2026-10-31)**, for the A5 books (`BOOK_CSS` in step 5; A4 sizes there, ×0.705
printed): no type under 6 pt as printed (`BOOK_MIN_PT`; labels, notes, page numbers, table headings and †
were 4.9–5.8 pt), all text and every rule solid black (grey prints as dots), rules at least 0.35 pt
(`BOOK_RULE_PT`; were 0.21). A page left blank so a section starts on the right has no page number (`@page
blank`, A4 too). A dictionary letter heading stays with its first two entries (`div.lead`). Covers stay under
300% total ink (276% at most). Text we write uses curly quotes and ’ (`pipeline/typography.py` `smart()`, applied
to the English, notes and grammar prose in `etc/` and to ATTRIBUTIONS.md); the course's dialect and Italian keep
the teacher's punctuation (straight apostrophes, spaces before ? and !, "…."). Each rule has a test.
**print24 (owner, 2026-10-31)** is the third shop (print24.com/it, "Libri con copertina morbida"): at least 40
pages for glued binding (the grammar has exactly 40), text 1.5 mm from the trim, black-and-white inside and
an unprinted inside cover available, 275 g softcover board. They publish no bleed figure and no spine rule: its
`SHOPS` rule is estimated like Expresta's (0.1 mm per leaf + 2 × 0.3 mm), matching their one example; check the
*dorso* their configurator shows.
**Covers (owner, 2026-10-31):** one layout for all four, after the grammar's: `templates/cover.css` (put into each
`cover_<book>.html` at `{{cover_css}}` by `cover_template()`), each cover setting only `--bg` (a pale tint of the
book's colour), `--ink`, `--accent`, `--accent2` and its own text. Every cover's top band names the series, *Dialett da Rögn* (`SERIES`; owner
dropped "Foreign Language Guides" and the other per-book labels), and the edition. Every cover has the title Rögn / Italian /
English (the Italian word in the accent colour; the same on the title page, back and spine), the dictionary's
DIALETT · ITALIANO · ENGLISH bar, "from the lessons of", a showpiece (the grammar's glossed sentence, a course
quotation or saying for the others), the turned count label, blurb, legend and publisher bar. Every spine
carries the title, its size fitted to the width (`spine_font()`), though Expresta advises no text under 5 mm.

Step 3 uses cldfbench's Python interface because `cldfbench makecldf` on the command line demands a local
Glottolog catalogue, which this dataset does not use (codes set in `lexicon.py`).

### Setting up a machine

These are the packages the owner was asked to install (Ubuntu), plus what was already there:

```sh
sudo apt install python3-venv python3-pip poppler-utils tesseract-ocr tesseract-ocr-ita tesseract-ocr-deu hunspell-it
```

| Package | Why | Status on the owner's machine |
|---|---|---|
| `python3-venv`, `python3-pip` | to create `pipeline/.venv`; Ubuntu blocks system-wide pip | installed on request |
| `openpyxl`, `pycldf`, `cldfbench`, `pypdf`, `genanki`, `pytest-cldf` (pip, inside the venv) | read the owner's spreadsheet; build and validate the CLDF dataset; read back page numbers for the PDF contents pages; write Anki decks (`pipeline/tool_flashcards.py`, owner's request 2026-10-15); run `test.py` (`pipeline/.venv/bin/python -m pytest test.py`, installed 2026-10-19) | installed by `build_all.sh` from `requirements.txt`. The venv holds absolute paths: if the repo folder is renamed or moved, delete `pipeline/.venv` and rebuild |
| `tesseract-ocr`, `tesseract-ocr-ita`, `tesseract-ocr-deu` | OCR of scanned lessons; German so that ü and ö survive | installed on request |
| `poppler-utils` | `pdftotext`, `pdftoppm` | was already installed |
| Google Chrome or Chromium | prints the PDFs; step is skipped with a message if absent | was already installed |
| `hunspell-it` | Italian word list (`/usr/share/hunspell/it_IT.dic`) used to tell Italian from dialect; `step2_find_pairs_and_verbs.py` falls back to a copy inside the Firefox or Thunderbird snap, then to no list | installed on request |
| `ghostscript` (`gs`) | the A5 book files: black-and-white PDF/X inside pages, CMYK covers (step 5; skipped if absent) | was already installed |
| `ocrmypdf` | none | installed on request early on, but the pipeline calls tesseract directly and does not use it |

`raw/` may be a private submodule (`michaelmaguire/languages-dialett-raw`). Without it, `build_all.sh`
skips steps 1-2 and builds from the committed `pipeline/data/extracted_*.csv` plus the copies of the
owner's spreadsheet and notes in `pipeline/data/owner_*.csv` (refreshed by every full build), so decisions
in `etc/` still apply and all output is regenerated; `pipeline/data/attested_feminines.csv` (a word list)
stands in for the text when telling found feminines from predicted ones. Tested 2026-10-28: a build of a copy
without `raw/` gave the same `cldf/` and pages. Steps 1-2 refuse to run on an empty `raw/`.

**The material's text is never published in this repository** (owner, 2026-10-28: no permission to publish
it). The extracted text (`raw/extracted/lesson_text/`, cached by file hash; OCR of all scans takes over ten
minutes from cold, so keep it in git there), the full extraction and `unparsed_lines.csv` live in the
private submodule. Do not move them back, and do not add other files that quote the documents at length.
The texts were in this repository's history before that date; removing them from the history (git
filter-repo and a force push) is a separate step the owner has not yet taken.

**Tests (owner, 2026-10-29).** `build_all.sh` ends by running `tests/` (pytest: every rule agreed for the
dictionary, verb pages, PDFs and the privacy rule, plus ruff with `ruff.toml` and a compile check) and
`test.py` (CLDF validity); the build fails if any fails. Run them alone with
`pipeline/.venv/bin/python -m pytest -q tests test.py`. **Whenever a problem is checked for in a session, the
check becomes a test in `tests/`** (the owner's rule): name the date and the case in its docstring, list every
failure, and put known exceptions in the test with their reason. Lint new code with `pipeline/.venv/bin/ruff check .`.

After a build, check the summary lines it prints (entries, senses, examples, found versus inferred verb
forms, entries without English, decisions that matched nothing) and the `git diff` of `cldf/` and the pages.

## Curation files (in `etc/`; details in etc/README.md)

| File | Purpose |
|---|---|
| `decisions.csv` | Decisions about dictionary entries and expressions: `typo` (fold into the correct form, keep the typo as a variant), `reject`, `accept` (clear ⚠), `variant`, `correct` (fix dialect/Italian/English), `expression` (an idiom or sentence that had landed in the dictionary: it becomes an expression). Columns `Decision,Language_ID,Form,Sense,Target_Form,Target_Language_ID,Italian,English,Reason,Date`. **This is where the owner's corrections go.** Rows whose Reason starts "Claude inferred:" came from Claude's full review on 2026-10-14 (about 260 rows, plus 93 `expression` rows); the owner's have no prefix. |
| `pair_corrections.csv` | Delete / replace / add an extracted pair, by `source,line` from `raw/extracted/extracted_pairs.csv` (or the public `pipeline/data/` copy). |
| `lesson_sources.csv` | One row per document: variety, canonical yes/no, layout (`auto`, `skip`, `text_only`, `gerund`, `imperative`, `bullets`, `subjunctive`, `parallel`), include, genre of its expressions (`phrase`, `saying`, `exercise`, `text`). New files arrive with `?`. |
| `topics.csv` | The expression topics (ID, dialect name, Italian name, English name), in page order. Dialect names composed by Claude from course words; † on a word not found in any course document (listed in `TO-CHECK.md`). |
| `expression_topics.csv` | One row per expression (`Language_ID,Form,Topic,Genre`, Form = dialect text): its topic, and a genre when it differs from its document's. Written by Claude on 2026-10-14; new expressions via `tool_expression_topics.py`. |
| `spelling_variants.csv` | Spellings of one word that all occur in the lessons (`giò;giô;giõ`); all accepted as `spelling` variants and shown together in the dictionary. The Dialett look-up (Markdown and PDF) also lists every alternate spelling in its own place, pointing to the full entry (*scultà → scoltà o scultà*), so a word is found however it is written; a spelling that differs only by accents or a doubled letter (*pé*, *pee* for *pè*) gets no pointer, since it sorts next to the entry anyway (owner saw them as duplicates, 2026-10-15). **One entry per word, however spelled (owner, 2026-12-21):** *efet* and *efett* are one entry (`fold_spellings()` in `lexicon.py`), the other spelling right after the headword; another region's is folded into the Rögn row by `fold_spellings()` in `dictionary_model.py` (*corp / còrp*, *col / coll (Basso Ceresio)*). Only spellings written in a document are listed, never one inferred from a plural or feminine (owner: *ciar* from *ciara* was wrong); check the documents for it first; tests check both. When adding words, look first for an entry spelled almost the same. `TO-CHECK.md` asks Guido which spelling he prefers; the answer only changes which comes first. |
| `open_questions.csv` | Open questions for the teacher (Area, About, Question, Current_Handling, Date), shown at the top of `TO-CHECK.md`. Only real uncertainties (owner: do not be pedantic with the teacher); never spellings, which the lessons settle by using them (see `spelling_variants.csv`). Delete a row once answered and recorded. |
| `english_translations.csv` | Italian → English, keyed by the Italian text. |
| `notes.csv` | Notes for learners on a word (origin, usage), Italian and English (`Language_ID,Headword,Part_Of_Speech,Note,Note_English,Basis,Source,Date`; Basis `inferred` adds †; `Part_Of_Speech` optional, for homographs). Into `Note`/`Note_English` on `cldf/entries.csv` (added columns; `Comment` keeps provenance), the dictionary Note column and the verb pages/sheets (owner, 2026-10-26). |
| `parts_of_speech.csv` | Part of speech of the entries that are not nouns-by-article or table verbs, and an adjective's feminine (blank = predicted by `pipeline/feminine.py`, `-` = none). Dictionary shows `n.`/`s.`, `adj.`/`agg.` … (list in grammar chapter 00) and adjectives as *bagnaa/bagnada*; verb pages show the participle as *rubaa/rubada* (owner, 2026-10-26). |
| `verb_details.csv` | Per verb: dialect infinitive (attested/inferred/confirmed + evidence), merges, class, stems, participle, auxiliary, tenses to ignore, a particle to drop (`drop_particle`: the *gh’* of *avere* in conditional and subjunctive, owner 2026-10-19). |
| `verb_forms_from_texts.csv` | Verb forms found in running text (attested, with `source,line`), supplied by hand (inferred) or confirmed by the owner (`confirmed`). With a `verb_details.csv` row, enough to give an untabled verb a page (*töö*, *duprà*). |
| `words_from_texts.csv` | Dictionary words found inside the course's translated sentences, which the parser never takes as pairs (*tardi*, *quand*, *indua*): `Language_ID,Form,Part_Of_Speech,Gender,Plural,Feminine,Italian,English,Source,Line,Reason,Date`, each citing a line where the word occurs (a teacher's sheet where possible). Aligned by Claude with the teacher's Italian, 2026-10-28 (owner's request): the words used 3+ times, 293 then; on 2026-12-21 every word used at least once (2,492, plus 83 hidden inside multi-word headwords such as *bel temp*, *machina da lavà*) was reviewed with a confidence test, giving 1,780 rows. New columns `Headword_Basis` (`inferred` = headword predicted, †) and `Confidence`; words that failed the test are in `words_to_check.csv` (311), the rest, with reasons, in `words_left_out.csv` (659). Place names have Part_Of_Speech `proper noun`, *prop. n.*/*n. pr.*, and keep their capital; their other spellings are in `spelling_variants.csv`. People's names are left out (classmates; same as Italian). Made with `pipeline/tool_words_from_texts.py list` (candidates, with their sentences, to the private `raw/extracted/words_todo.csv`) and `merge FILE`. Conjugated verb forms found the same way go to `verb_forms_from_texts.csv` (69 forms, 2026-10-28, the class translations of Dante included), and a verb without a page gets a `verb_details.csv` row (48 verbs: *rivà*, *sumeà*, *piasé* …; infinitive `inferred` unless a document has it). *bütà* is filed as *gettare* (also *buttare*, *versare*), since *buttare* names *trà*'s page. |
| `verb_forms_without_page.csv` | Forms found in a document of verbs that have no page (*possi* of *pusà*; owner, 2026-11-30: not every new verb needs a page): an attested row in `cldf/paradigms.csv`, shown in the dictionary instead of the predicted form. A verb without a `Conjugation_Class` gets no page. `Language_ID,Headword,Tense,Person,Form,Source,Line,Reason,Date`. |
| `verb_forms_reassigned.csv` | Moves extracted forms to another verb when two dialect verbs share an Italian infinitive (*töö* vs *ciapà* for *prendere*). |
| `parallel_texts.csv` | Class translations and their Italian originals in other documents, aligned by step 2 (*I düü magnan*, Inferno I–VI against `raw/2025-12-02-1358-Divina Commedia Inferno I-VI (Dante, Project Gutenberg).txt`). |
| `nouns.csv` | Nouns whose source gives no article (gender), and corrections of gender or plural: `Language_ID,Form,Gender,Plural,Reason`, Form as written in the source. About 400 rows written by Claude on 2026-10-15 (every noun gets m./f.): gender from an article in the lesson texts where one is found (cited), else a best guess from the Italian. A Plural written in the headword (`curtel/curtei`, `sedèla (sedèl)`) is removed from it. |
| `dialect_lists_italian_supplied.csv` | Dialect-only list words (lessons 1–2, 5, 6) with Italian/English supplied by Claude; Italian shown with †. |
| `grammar/NN-slug.md` | The grammar's chapters (CLDF Markdown; format in the docstring of `pipeline/grammar.py`): `IT:`/`EN:` paragraph pairs printed side by side, `[](ExampleTable#cldf:ID)` and `[](EntryTable#cldf:ciapa?tenses=presente)` lines for examples and verb tables, dialect tables. The number in the file name is the chapter number (`00` = introduction, unnumbered). Text drafted by Claude, 2026-10-19. |
| `grammar_examples.csv` | The grammar's examples: `ID,Primary_Text,Analyzed_Word,Gloss,Italian,English,Source,Line,Comment`. Every one is quoted from a canonical document; the build warns if `Primary_Text` is not on the cited line, if a chapter uses an unknown ID, or if words and glosses differ in number. Glosses are Leipzig-style, Claude's (abbreviations in chapter 00). |

Templates (not data) are in `pipeline/templates/`: `readme_intro.md`, `cldf_readme_intro.md`,
`cover_verbs.html`, `cover_dictionary.html`, `cover_expressions.html`, `cover_grammar.html`, `title_page.html`, `cover_back.html`, `pdfx_gray.ps`, `pdfx_cmyk.ps` (A5 books) (`{{…}}` placeholders filled at build time).

## Decisions already made (do not relitigate)

- **CLDF via cldfbench (decided 2026-10-14).** `cldf/` follows CLDF exactly (Dictionary module, extended
  conformance) and is regenerated from `raw/` + `etc/`; decisions live in `etc/`, never in `cldf/`.
  Senses: `Description` is Italian, English in the added `Description_English`. One `languages.csv` row
  per variety, all Glottocode `lomb1257` / ISO `lmo`. IDs `[a-zA-Z0-9_-]+` derived from the headword.
  Homographs are separate entries (verb `vert` vs colour `vert`). **Nouns (owner, 2026-10-15):** the
  headword is the bare word without its article (`purcel`, not `ul/un purcel`); Part_Of_Speech `noun`;
  custom columns `Gender` (m/f, from the article, else the Italian, else `etc/nouns.csv`) and `Plural`
  (from the source, else predicted by `pipeline/noun_plurals.py`), stored as plain values with no
  attested/inferred flag (owner: wrong values get corrected in `etc/nouns.csv`). Dictionary pages and PDF
  print *m., pl. purcei* after every noun. A leading `al/la/l’` is only an article when it is a pair or the
  Italian has one too: `al piöf` (piove) and `l’è …` keep their clitic. Done by `noun_forms()` after the
  decisions; it also merges entries that become the same word (`piöcc` / `ul/un piöcc`), keeps the source
  form as a variant of Kind `article`, and strips the article from the senses' Italian and English. Nothing is deleted: typos and wrong
  rows get status `typo`/`rejected`. Sources cited as `key[l.N]` (line in `raw/extracted/lesson_text`).
- **Canonical variety:** the Rögn course lessons and the teacher's own exercise sheets. Other varieties
  stay in the same dictionary pages with a **Region** column.
- **Output is Markdown** in folders at the repository root, plus four PDFs. No spreadsheet output.
- **Teacher's spelling is kept** as written, variants included. Exceptions: Word's automatic capitals
  are lowered on words and non-sentence phrases, "idem" is replaced by the text it refers to, the
  conditional sheets' hyphens (`ciapa-ria/ress`) are written out (`ciaparia/ciaparess`), quotation marks around a whole expression are dropped (`«Dài, ta spéci l’ann che vegn!»`; owner, 2026-10-15), and the third
  person is always `la/al` (feminine first, as the teacher mostly writes it; the few `al/la` are normalized)
  under the label *le / lü* (owner, 2026-10-14). `l'a` in compound tenses is the auxiliary (*lü l'a
  credüü*), not the feminine clitic.
  Where the lessons write that auxiliary *la* (*la fai*, *la ciapaa na piumba*), it is a typo for *l'a* and is
  corrected in what we generate (`shown_form()` for the verb tables, `correct` decisions for expressions;
  owner, 2026-11-30); `raw/` is not touched.
- **Markers:** ⚠ = `pending` (the extraction was unsure: direction, split or pairing). † = inferred, not
  found in a document (verb forms, verb infinitives, Italian supplied for dialect-only lists). On verb
  pages a fully inferred column carries † in its heading only. Marker explanations live only in the
  READMEs and on the PDF covers.
- **Look-ups give the Rögn word:** from Italian or English, an entry from another region is hidden when a
  Rögn entry has the same Italian or English (owner, 2026-10-14). English pages: English, Dialett, Italiano.
  One row per headword: senses and regional forms share it, and a form contained in another form of the
  same region is dropped (`merge_same_head()`, used by pages and PDF).
  **Every word of a translation is a headword (owner, 2026-10-29):** *viagg* (journey, trip) is under both
  *journey* and *trip* in the English look-up, *pür* under each of its Italian words. `split_translation()` and
  `lookup_rows()` in `step4_build_pages.py` do this for the pages and the PDF (split on `, ; /`, brackets dropped,
  *doppio/a* is one word, *himself/herself* swaps one word). Until then the whole string was the headword, so
  only the first word could be found. The regional filter compares accents and *to* (*però* is not *pero*, *to
  hit* is not *hit*).
- **Dictionary:** three look-ups named for their language, a page per letter (Dialett lists every entry), verbs included
  (English as `to …`). The owner's spreadsheet and notes are ordinary sources. No mention of "Oxford 3000".
- **Expressions (decided 2026-10-14):** grouped by **topic** (`etc/topics.csv`), not by lesson. Topics are named
  Dialett · Italiano · English; page files follow the verb pages, dialect then Italian:
  `mangia-e-bef-cibo.md` (slug of the dialect name, then the topic ID). Each topic page
  (columns Dialett, Italiano, English, sorted by the dialect, as in the PDF) lists sayings and idioms (genre `saying`), then phrases (`phrase`, `exercise`); the same dialect text from
  several documents is one row with every source. **Source texts are not reprinted** (owner, 2026-10-14):
  lines of genre `text` documents (poems, stories, articles, dialogues, `varie situazioni`) appear on no page,
  in no PDF and, since 2026-10-28, not in `cldf/` or `pipeline/data/` either (they stay in the private
  `raw/extracted/`; owner: no permission to publish them). Sayings and self-contained everyday
  phrases found in them are kept as expressions: their row in `etc/expression_topics.csv` overrides the
  genre (`saying`/`phrase`) and gives a topic (about 80 so far, mostly from the teacher's two sheets; from
  published texts only short idioms). In `cldf/` this follows
  the TextCorpus pattern: `contributions.csv` (one row per document) with `Contribution_ID` and `Position` on
  each example, plus `Genre` and `Topic_ID` (FK to `topics.csv`). `senses.csv` has `Example_IDs`, linked
  automatically (dialect word and its Italian stem must both appear). Idioms, similes and sentences do not
  belong in the dictionary: move them with an `expression` decision. PDF `arogno-expressions.pdf`: topics in two
  columns (dialect first, sorted by dialect); no texts.
- **Grammar (decided 2026-10-19):** a short learner's grammar, `Grammar/` and `Grammar/arogno-grammar.pdf`,
  from `etc/grammar/` + `etc/grammar_examples.csv`. Explanations in Italian and English in two columns
  throughout (owner); examples and tables in dialect. Examples only from canonical documents, cited by line
  (not from *Chi che l'è un vero ticinés*, whose variety is unverified). In `cldf/` the chapters are copied
  to `cldf/grammar/` and listed in `media.csv` (MediaTable); the examples are rows of `examples.csv` with
  `Analyzed_Word`/`Gloss`, Genre `grammar`, Contribution `grammar` (shown only in the grammar, not on the
  expression pages). † marks a rule Claude worked out rather than one the course states. Outline after the
  Wikibooks Lombard grammar (topics only; its text is CC BY-SA and was not copied). Chapter 10, pronouns
  attached to the verb (*dimm*, *purtam*, *setevas*), was the owner's request. Questions it raises are in
  `etc/open_questions.csv` (Area `Grammatica`).
- **Verb pages:** Infinitive section (Dialett, Italiano, English), then gerund, participle and class,
  then Indicativo as two three-tense tables (A4), Condizionale, Imperativo; same sections for every verb.
  Classes follow the four Western Lombard conjugations (not from the course).
  In the PDFs (A4 and A5) the first three lines of a verb sheet (verb, Italian/English, gerund/participle/class)
  are set to the right on an odd page, by the outer edge, to be read while flipping (owner, 2026-10-31):
  `{{side:ID}}` in the two-pass print gives the sheet the class `recto` from its real page number.
  **Verbs with a particle (owner, 2026-11-10)** have no page of their own: *na giò*, *tacà sü* are listed under
  "Also" on the page of the base verb (*na*, *tacà*), whose page also shows their forms found in a document,
  without the particle. Reflexives with a particle (*setas giò*, *vöras ben*) keep their own pages. A row of
  `etc/verb_details.csv` with a particle in `dialect` and `merge_into` = the base verb's Italian does it
  (`phrasal_verbs()` in step 4); in `cldf/` the phrasal verb keeps its entry and paradigm, with `Base_Verb` = the
  base verb's entry. Base verbs made for this: *tacà* (attaccare), *tirà* (tirare), *mandà* (mandare), *catà*
  (cogliere; *catà* alone = to seize, *catà fö* = to pick, owner), *bürlà* (cascare; also *bürlà giò*, *bürlà denta*, owner).
  A verb with a particle that no lesson conjugates (*bürlà denta*) gets its entry from its `verb_details.csv` row
  with basis `attested`, plus a form found in a document in `verb_forms_from_texts.csv` so the entry has a source.
- **Verb forms:** a form found in a document always wins; gaps predicted by `verb_conjugator.py` from
  lessons 8, 17, 18. Auxiliary *ves* for reflexives, compounds of `na`, and `aux=essere` in
  `etc/verb_details.csv`; otherwise *vegh*.
- **English** is produced by Claude translating the Italian in a session, not by an API script. Never
  guess a translation for an entry whose "Italian" side is really dialect.
- **PDFs** open with cover, contents (page numbers from a two-pass print), attributions. The edition
  stamp is at the top right of both covers. The joke publisher on the covers is MAGUIRE’S. In the
  dictionary PDF a headword's senses share one line. **Each language section of the dictionary PDF starts on an
  odd (right-hand) page** (owner, 2026-10-19: the sections are filed separately in a binder): `{{recto:ID}}` before
  a section makes `print_with_contents()` add a blank page when needed (Chrome ignores `page-break-before: right`);
  the ID must be linked from the contents page. **PDF names** start with `arogno-`. Every PDF cover shows an edition `YYYYMMDDhhmm` (24-hour local
  time) filled into `{{edition}}`; `step5_build_pdfs.py` adds it even if a cover lacks the placeholder.

## Adding new material

1. Put documents in `raw/` (commit and push there: it is a submodule) and run `build_all.sh`. Documents
   the teacher e-mails are fetched with `raw/fetch_mail_attachments.py` (scans the owner's mail archive,
   `/home/michael/SyncthingMail`, for attachments from the teacher's two addresses; `--dry-run` lists
   only). It saves every attachment whose content (SHA-256) is not yet in `raw/`, earlier and later
   versions of a document included, as `YYYY-MM-DD-HHMM-<name as sent>` (date and time of the e-mail),
   and renames files already in `raw/` to that form; renames are logged in `raw/renamed_files.csv` and
   must then be carried into this repository with `pipeline/.venv/bin/python pipeline/tool_rename_sources.py`
   (owner, 2026-10-25). Files not found in any e-mail (older lessons, Italian coursework, Dante) keep
   their names. Vocabulary from the owner's handwritten notes
   (same course, so canonical Rögn) goes in `raw/notes_added_by_hand.csv` exactly as written. For scans
   of those notes, transcribe by reading the images in the session, not with tesseract (handwriting).
2. Classify the new rows in `etc/lesson_sources.csv` (variety, canonical, layout) and rebuild.
3. From `pipeline/`, run `.venv/bin/python tool_missing_english.py list`, translate, save as
   `id<TAB>english` lines and feed back with `tool_missing_english.py merge FILE`. Then give new expressions a
   topic: `tool_expression_topics.py list`, choose a topic ID for each, `tool_expression_topics.py merge FILE`
   (`n<TAB>topic` lines). Set the document's `genre` in `etc/lesson_sources.csv` first. Lines of a `text` are not
   listed; to keep a saying or phrase from one, add its row to `etc/expression_topics.csv` with a Genre.
   An idiom or sentence that lands in the dictionary gets an `expression` row in `etc/decisions.csv`.
4. Words that occur only inside translated sentences: `pipeline/.venv/bin/python pipeline/tool_words_from_texts.py list`
   (candidates with their sentences, in the private `raw/extracted/words_todo.csv`), review them in the session
   and `merge` the kept ones into `etc/words_from_texts.csv`.
5. Check for silently dropped lines: list every line of each canonical document that produced no pair,
   verb form or unparsed row. This is how `Grembiule: scusaa` (lesson 4) and the bulleted pairs in
   `brevi frasi` were found. Also look at `raw/extracted/unparsed_lines.csv`.
6. For new verbs, add the infinitive and evidence to `etc/verb_details.csv`.
7. Owner's corrections ("X is a typo for Y") go in `etc/decisions.csv`, never in `raw/` or `cldf/`.
8. Before finishing, rebuild and compare the pages and `cldf/` with the previous version (`git diff`).

## Known gaps

- Every expression on the pages has English (2026-10-25; the quotations at the end of `frasi fai 1` were
  translated from the teacher's Italian in Claude's own words, not from the well-known English originals).
  About 40 dictionary entries still have none: nickname pairs, entries with dialect on the Italian side,
  and leftover fragments.
- About 50 rows are still `pending` (⚠) after the 2026-10-14 review. Poems and prose produce fragments rather than clean pairs. Some
  headwords still hold several forms in one (`sacocia / scarsèla`): candidates for `variant` decisions.
- Roughly three quarters of verb forms are inferred. The weakest are `savé` and `duvé`, reflexive
  compound tenses, and futures and conditionals of -ì verbs with -is-. `TO-CHECK.md` lists them all.
- `Paul e Ghita`, `Topolino` and other dialect-only or multi-column texts are OCR'd but not used for the
  dictionary.
- Dialect lines on the dictionary and verb PDF covers were written by Claude, not the teacher (the two sayings on
  the expressions cover are from the course).
- Expression topics are Claude's judgement (`etc/expression_topics.csv`); *La vita e la saggezza* and
  *Carattere* are large catch-alls. A few single words are still among the expressions (13a: *falce per
  l'erba*, *gerla*, *carro*; 14a *ciliegio*; ): no decision moves an expression into the dictionary yet (a wrongly joined pair can be split with
  `etc/pair_corrections.csv`, as Gaggini's *cröcc / cumãa* was).
- The grammar has not been checked by the teacher. Its weakest parts: the past subjunctive (the present is now from the teacher's sheet *Al congiuntif*, 2026-10-26),
  the object pronouns for "us" and "them", and the doubled consonants (*lavass*, *dimm*).
- `Example_IDs` links only about 90 senses: the dialect word must appear in the expression exactly as
  written (inflected adjectives and nouns are missed), and words under four letters are skipped.
- `raw/` contains third-party material (published texts, the teacher's handouts, classmates' names).
  The owner has been told; do not add more of it to generated pages than is already there without asking.

## Working preferences for this repo

- Do not commit or push unless asked; the owner does that.
- When a better tool or package is missing, stop and suggest it with the install command rather than
  working around it. The owner runs `sudo` commands in their own terminal.
- Report counts and known weaknesses plainly after each change; say what was and was not verified.
- Prefer fixing the parser or an input file over patching generated output.
- **Never drop a word from the dictionary because a document shows only its plural or its feminine**
  (owner, 2026-12-21: dropping them was unacceptable). On 2026-12-21, adding the words of *in giro per
  l'Europa*, Claude left out every word seen only as a plural (*sctradin*, *butegh*, *ciaciar* …) or a
  feminine (*gigantesca*, *immensa*, *magica* …), reasoning that the headword would have to be guessed. The
  review of 2026-10-28 had done the same (*brava*, *ünica*, *tragica*, *oman*, *lüganig* …). The project's
  answer to a missing form is to predict it and mark it †, as for verb infinitives and adjectives' masculines
  (*seca* → *sec †*): add the word with its predicted singular or masculine as the headword (†) and the form
  found as its plural or feminine. Never leave a word out silently: whatever is left out is listed, with the
  reason, for the owner to decide.
