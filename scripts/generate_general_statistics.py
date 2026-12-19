#!/usr/bin/env python3
"""
Counts are descriptive inventory metrics, not quality scores. A missing JaCoCo
XML report is generated with Maven unless automatic Maven execution is disabled.
No estimated complexity, hard-coded distributions, or synthetic one-category
charts are generated.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evidence_requests import _safe_output_dir, _write_json  # noqa: E402
from scripts.metrics_evidence import (  # noqa: E402
    COVERAGE_PATH, STATISTICS_PATH, jacoco_coverage as read_jacoco_coverage,
    architecture_metrics, jacoco_cyclomatic_complexity, provenance, validate_statistics,
)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PRODUCTION = ROOT / "src/main/java/compiler"
TESTS = ROOT / "src/test/java"
OUTPUT = ROOT / "output/charts/general_statistics.png"
JSON_OUTPUT = ROOT / STATISTICS_PATH
MODULES = ("lexer", "parser", "ast", "generator", "repository")


def java_sources(path):
    return [p for p in path.rglob("*.java") if p.name != "package-info.java"]


def count_source_lines(path):
    """Count non-blank, non-comment-only Java lines (a lightweight LOC proxy)."""
    count = 0
    in_block_comment = False
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        if in_block_comment:
            if "*/" in s:
                in_block_comment = False
            continue
        if s.startswith("//"):
            continue
        if s.startswith("/*"):
            if "*/" not in s[2:]:
                in_block_comment = True
            continue
        if s.startswith("*") or s.startswith("*/"):
            continue
        count += 1
    return count


def module_inventory():
    inventory = {}
    for module in MODULES:
        files = java_sources(PRODUCTION / module)
        inventory[module] = {
            "java_files": len(files),
            "non_comment_lines": sum(count_source_lines(p) for p in files),
        }
    return inventory


def test_inventory():
    paths = [p for p in TESTS.rglob("*.java") if p.name != "package-info.java"]
    return {
        "java_files": len(paths),
        "unit_test_classes": sum(p.name.endswith("Test.java") for p in paths),
        "integration_test_classes": sum(p.name.endswith("IT.java") for p in paths),
    }


def ensure_jacoco_report():
    """Generate missing coverage before collecting or fingerprinting sources."""
    report = ROOT / COVERAGE_PATH
    if report.is_file() or os.environ.get("FLC_HARNESS_SKIP_MAVEN") == "1":
        return
    print("JaCoCo report missing; running mvn test...", flush=True)
    subprocess.run(["mvn", "test"], cwd=ROOT, stdin=subprocess.DEVNULL, check=True)
    if not report.is_file():
        raise RuntimeError(f"mvn test completed without generating {COVERAGE_PATH}")


def jacoco_coverage():
    return read_jacoco_coverage(ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-only", action="store_true",
                        help="Write JSON without rendering the PNG.")
    args = parser.parse_args()

    ensure_jacoco_report()
    modules = module_inventory()
    tests = test_inventory()
    coverage = jacoco_coverage()
    data = {
        **provenance(ROOT),
        "production_root": "src/main/java/compiler",
        "modules": modules,
        "tests": tests,
        "jacoco_line_coverage": coverage,
        "architecture": architecture_metrics(ROOT),
        "jacoco_cyclomatic_complexity": jacoco_cyclomatic_complexity(ROOT),
        "notes": [
            "Lowering is included in compiler.generator.lowers, not a separate module.",
            "Simulation helpers under src/test are test support, not production code.",
            "LOC is a simple source-line inventory, not a standardized complexity metric.",
            "Coverage and JaCoCo complexity are unavailable without their XML counters.",
            "Coupling is package-level explicit-import coupling; use actual package names, not an aggregate utils.",
        ],
    }

    validate_statistics(data, ROOT)
    _write_json(ROOT, JSON_OUTPUT.relative_to(ROOT), data)
    print(f"Wrote {JSON_OUTPUT.relative_to(ROOT)}")

    if args.json_only:
        return

    _safe_output_dir(ROOT, OUTPUT.parent.relative_to(ROOT))
    if OUTPUT.is_symlink():
        raise ValueError("Unsafe chart output symlink")
    names = list(MODULES)
    file_counts = [modules[m]["java_files"] for m in names]
    loc_counts = [modules[m]["non_comment_lines"] for m in names]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    fig.suptitle("FLC compiler — general statistics", fontsize=15, fontweight="bold")

    axes[0].barh(names, file_counts)
    axes[0].invert_yaxis()
    axes[0].set_title("Production Java files")
    axes[0].set_xlabel("Files")
    for i, value in enumerate(file_counts):
        axes[0].text(value, i, f" {value}", va="center")

    axes[1].barh(names, loc_counts)
    axes[1].invert_yaxis()
    axes[1].set_title("Non-comment source lines")
    axes[1].set_xlabel("Lines")
    for i, value in enumerate(loc_counts):
        axes[1].text(value, i, f" {value:,}", va="center")

    coverage = data["jacoco_line_coverage"]
    if coverage and coverage["by_module_percent"]:
        labels = list(coverage["by_module_percent"])
        values = [coverage["by_module_percent"][m] for m in labels]
        axes[2].bar(labels, values)
        axes[2].set_ylim(0, 100)
        axes[2].set_ylabel("Line coverage (%)")
        overall = coverage["overall_percent"]
        if overall is not None:
            axes[2].axhline(overall, linestyle="--",
                            label=f"Overall: {overall:.1f}%")
            axes[2].legend()
        axes[2].set_title("JaCoCo line coverage")
        axes[2].tick_params(axis="x", rotation=20)
    else:
        axes[2].text(0.5, 0.5, "JaCoCo report unavailable\n(run mvn test first)",
                     ha="center", va="center", transform=axes[2].transAxes)
        axes[2].set_title("Test coverage")
        axes[2].set_axis_off()

    tests = data["tests"]
    footer = (f"{tests['java_files']} test-support/source files · "
              f"{tests['unit_test_classes']} unit test classes · "
              f"{tests['integration_test_classes']} integration test classes")
    fig.text(0.5, 0.02, footer, ha="center", fontsize=9)
    fig.tight_layout(rect=(0, 0.07, 1, 0.92))
    fig.savefig(OUTPUT, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()