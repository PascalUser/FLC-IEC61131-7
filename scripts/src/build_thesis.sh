#!/usr/bin/env bash
# Compile staged copies of doc/thesis/*.md in alphabetical order.
# Resolve local Mermaid links and render legacy inline Mermaid in output/ only.
# Usage: bash scripts/src/build_thesis.sh [--out other.docx]
set -euo pipefail
shopt -s nullglob

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
THESIS_DIR="$ROOT_DIR/doc/thesis"
CONFIG_DIR="$ROOT_DIR/config/pandoc"
OUT="$ROOT_DIR/output/Tesis.docx"

if [[ "${1:-}" == "--out" && $# -eq 2 ]]; then
  OUT="$(realpath -m -- "$2")"
elif [[ $# -ne 0 ]]; then
  echo "Usage: $0 [--out other.docx]" >&2
  exit 2
fi

if ! command -v pandoc >/dev/null 2>&1; then
  echo "ERROR: pandoc not installed." >&2
  exit 1
fi
if [[ ! -f "$CONFIG_DIR/defaults.yaml" ]]; then
  echo "ERROR: $CONFIG_DIR/defaults.yaml not found" >&2
  exit 1
fi
if [[ -L "$ROOT_DIR/output" ]]; then
  echo "ERROR: output/ must not be a symlink" >&2
  exit 1
fi
mkdir -p "$ROOT_DIR/output" "$(dirname "$OUT")"
BUILD_DIR="$(mktemp -d "$ROOT_DIR/output/thesis-build.XXXXXXXX")"
trap 'rm -rf -- "$BUILD_DIR"' EXIT

echo "Generating current source-backed statistics and chart..."
python3 "$ROOT_DIR/scripts/src/generate_general_statistics.py"
python3 "$ROOT_DIR/scripts/src/documentation_style.py" "$THESIS_DIR"
echo "Preparing chapter copies and rendering Mermaid diagrams..."
python3 "$ROOT_DIR/scripts/src/render_mermaid.py" --workspace "$BUILD_DIR"
CHAPTERS=("$BUILD_DIR/chapters"/*.md)
if [[ ${#CHAPTERS[@]} -eq 0 ]]; then
  echo "ERROR: no .md chapters prepared" >&2
  exit 1
fi

echo "Chapters to compile (in this order):"
printf '  - %s\n' "${CHAPTERS[@]##*/}"
echo "Using pandoc template: config/pandoc/defaults.yaml"
echo "Building current DOCX styles from source..."
(cd "$BUILD_DIR" && python3 "$CONFIG_DIR/build_reference.py")
echo "Compiling thesis with pandoc..."
(
  cd "$CONFIG_DIR"
  # Preserve legacy chapter-relative assets, root-relative assets and the
  # generated PNG paths. Nothing in doc/ is rewritten during compilation.
  pandoc "${CHAPTERS[@]}" \
    -d defaults.yaml \
    --reference-doc="$BUILD_DIR/reference.docx" \
    --resource-path="$BUILD_DIR:$THESIS_DIR:$ROOT_DIR:$ROOT_DIR/doc:$ROOT_DIR/doc/assets:$CONFIG_DIR" \
    --bibliography=references.bib \
    -o "$BUILD_DIR/portrait.docx"
)
python3 "$ROOT_DIR/scripts/src/layout_thesis_sheets.py" "$BUILD_DIR/portrait.docx" "$BUILD_DIR/Tesis.docx"
python3 "$ROOT_DIR/scripts/src/verify_thesis_figures.py" "$BUILD_DIR" "$BUILD_DIR/Tesis.docx"
mv -- "$BUILD_DIR/Tesis.docx" "$OUT"
echo "OK -> $(realpath --relative-to="$ROOT_DIR" "$OUT" 2>/dev/null || echo "$OUT")"
