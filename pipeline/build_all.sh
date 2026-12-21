#!/bin/sh
# Rebuild everything. Run this after adding files to ../raw or editing anything in ../etc.
set -e
cd "$(dirname "$0")"
# every run is logged to logs/build_all-YYYYmmdd-HHMMSS.log (git-ignored) as well as printed: the script
# runs itself again with its output through tee, and keeps that run's exit status
if [ -z "$BUILD_ALL_LOG" ]; then
  mkdir -p ../logs
  BUILD_ALL_LOG="$(cd .. && pwd)/logs/build_all-$(date +%Y%m%d-%H%M%S).log"
  export BUILD_ALL_LOG
  echo "log: $BUILD_ALL_LOG"
  status_file=$(mktemp)
  { "$(pwd)/build_all.sh" "$@" 2>&1 && echo 0 > "$status_file" || echo $? > "$status_file"; } | tee "$BUILD_ALL_LOG"
  status=$(cat "$status_file"); rm -f "$status_file"
  [ "$status" = 0 ] || echo "build failed (exit $status): see $BUILD_ALL_LOG"
  exit "$status"
fi
[ -x .venv/bin/python ] || python3 -m venv .venv
# install the packages in requirements.txt if any is missing (e.g. one added since the venv was made)
.venv/bin/python -c "import openpyxl, pycldf, cldfbench, pypdf, ruff, jinja2" 2>/dev/null || .venv/bin/pip install -q -r requirements.txt
# Steps 1-2 need the source documents in raw/ (a submodule that may be private). Without them the
# build continues from what steps 1-2 last saved in data/, so decisions in etc/ can still be applied.
if .venv/bin/python -c "import sys, paths; sys.exit(0 if paths.raw_available() else 1)"; then
  .venv/bin/python step1_extract_text.py                      # raw/ -> cache/lesson_text
  .venv/bin/python step2_find_pairs_and_verbs.py | tail -1     # cache -> data/extracted_*.csv
else
  echo "raw/ has no source documents (submodule not checked out): skipping steps 1-2, using pipeline/data/"
fi
.venv/bin/python step3_make_cldf.py                          # data + etc/ -> cldf/ (cldfbench)
.venv/bin/cldf validate ../cldf/Dictionary-metadata.json || { echo "cldf/ is not valid CLDF"; exit 1; }
echo "cldf: valid"
.venv/bin/python step4_build_pages.py                        # cldf/ -> Markdown pages
.venv/bin/python step5_build_pdfs.py                         # cldf/ -> PDFs
.venv/bin/python step6_build_app_data.py                     # models -> cache/app_data.json (the phone app)
{ cat templates/cldf_readme_intro.md; echo; .venv/bin/cldf markdown ../cldf/Dictionary-metadata.json 2>/dev/null; } \
    > ../cldf/README.md
# the tests of the generated material and the lint (tests/, owner 2026-10-29): the build fails if one fails
(cd .. && pipeline/.venv/bin/python -m pytest -q -p no:cacheprovider tests test.py) || { echo "tests failed: see above"; exit 1; }
echo "Pages are in $(cd .. && pwd): README.md, Dictionary/, Expressions/, Verbs/, Grammar/"
