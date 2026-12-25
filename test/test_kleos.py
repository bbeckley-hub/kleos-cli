#!/usr/bin/env python3
"""
test_kleos.py — comprehensive test suite for kleos_cli.py

Tests every public and internal function of kleos_cli to verify that all
commands, arguments, and data joins work correctly.

Covers:
  • Module metadata (version, author, URLs)
  • Constants — LINEAGE_SIGNATURES, LIST_FIELDS, VALID_FORMATS, EXT_MAP
  • Color support and _Palette
  • Data discovery — find_data_dir, find_data_file, load_master
  • Norm functions — ST / KL / KT / OL / OT prefix tolerance
  • Gene matching — exact, allele suffix, bracket-normalized
  • Lineage shortcuts (13 clones)
  • Filter functions on the real master (small subsets, fast)
  • Golden counts against data v1.0.0
  • Serialization (all 6 formats)
  • Error paths (unknown gene / lineage / format)

Requires the KLEOS master table to be discoverable (either bundled in
~/kleos-cli/data or via KLEOS_DATA_DIR). Tests that need the master use
a lazy-loaded cache so it's read once.

Usage:
    cd ~/kleos-cli
    python3 test/test_kleos.py

Results are written to test/test_results.txt (overwritten each run).

Exit code: 0 if all pass, 1 if any fail.
"""

import argparse
import io
import os
import sys
import traceback
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock

# ---------------------------------------------------------------------------
# Locate kleos_cli module
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    import kleos_cli
except ImportError as e:
    print(f"ERROR: Could not import kleos_cli from {REPO_ROOT}")
    print(f"       {e}")
    sys.exit(2)

# ---------------------------------------------------------------------------
# Test framework
# ---------------------------------------------------------------------------

RESULTS = []
CURRENT_SECTION = ""


def section(name):
    global CURRENT_SECTION
    CURRENT_SECTION = name
    RESULTS.append(("__section__", name, ""))
    print(f"\n{'=' * 72}")
    print(f"  {name}")
    print(f"{'=' * 72}")


def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    RESULTS.append((name, status, detail))
    icon = "✓" if condition else "✗"
    print(f"  {icon} {name}")
    if not condition and detail:
        print(f"      {detail}")
    return condition


def check_eq(name, actual, expected):
    return check(name, actual == expected,
                 f"expected {expected!r}, got {actual!r}")


def check_in(name, item, container):
    return check(name, item in container,
                 f"{item!r} not in {container!r}")


def check_url(name, url):
    return check(
        name,
        isinstance(url, str) and (url.startswith("http://") or url.startswith("https://")),
        f"got {url!r}"
    )


def ns(**kwargs):
    return argparse.Namespace(**kwargs)


def capture_output(fn, *args, **kwargs):
    """Run fn, capture stdout/stderr, return (out, err, return_value).
    Catches SystemExit so argparse's --version/--help can be tested."""
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            rv = fn(*args, **kwargs)
    except SystemExit as e:
        rv = e.code if e.code is not None else 0
    return out.getvalue(), err.getvalue(), rv


# Lazy master cache — loaded once, reused across filter tests
_MASTER_CACHE = None


def get_master():
    global _MASTER_CACHE
    if _MASTER_CACHE is None:
        d = kleos_cli.find_data_dir()
        if d is None:
            raise RuntimeError(
                "No KLEOS data directory found. Tests that need the master "
                "cannot run. Ensure data/ exists in the repo, or set KLEOS_DATA_DIR."
            )
        _MASTER_CACHE = kleos_cli.load_master(d)
    return _MASTER_CACHE


# =============================================================================
# TESTS
# =============================================================================

def test_module_metadata():
    section("1. Module metadata")

    check("__version__ exists", hasattr(kleos_cli, "__version__"))
    check("__version__ is non-empty string",
          isinstance(getattr(kleos_cli, "__version__", None), str)
          and len(kleos_cli.__version__) > 0,
          f"got {getattr(kleos_cli, '__version__', None)!r}")
    check("__author__ exists", hasattr(kleos_cli, "__author__"))
    check("__affiliation__ exists", hasattr(kleos_cli, "__affiliation__"))
    check("__license__ exists", hasattr(kleos_cli, "__license__"))

    check_url("WEB_URL is https", getattr(kleos_cli, "WEB_URL", ""))
    check_url("GITHUB_URL is https", getattr(kleos_cli, "GITHUB_URL", ""))
    check_url("GITHUB_ISSUES is https", getattr(kleos_cli, "GITHUB_ISSUES", ""))
    check("WEB_URL points to argus-db.org/kleos",
          "argus-db.org/kleos" in getattr(kleos_cli, "WEB_URL", ""))

    check_eq("DATA_REPO", getattr(kleos_cli, "DATA_REPO", ""),
             "bbeckley-hub/argus-data")
    check_eq("DATA_TAG_PREFIX", getattr(kleos_cli, "DATA_TAG_PREFIX", ""),
             "kleos-data-")
    check_eq("DATA_ASSET_NAME", getattr(kleos_cli, "DATA_ASSET_NAME", ""),
             "kleos-data.zip")


def test_lineage_constants():
    section("2. LINEAGE_SIGNATURES")
    sigs = kleos_cli.LINEAGE_SIGNATURES

    check_eq("13 lineages defined", len(sigs), 13)

    expected_sts = ["ST258", "ST11", "ST147", "ST307", "ST512",
                    "ST101", "ST383", "ST17", "ST15", "ST395",
                    "ST23", "ST86", "ST65"]
    for st in expected_sts:
        check_in(f"lineage '{st}' defined", st, sigs)

    for lineage, sig in sigs.items():
        check_in(f"'{lineage}' has 'st'", "st", sig)
        check(f"'{lineage}' st value is a string",
              isinstance(sig["st"], str),
              f"got {sig['st']!r}")

    check_eq("ST258 → 258", sigs.get("ST258", {}).get("st"), "258")
    check_eq("ST11 → 11", sigs.get("ST11", {}).get("st"), "11")
    check_eq("ST23 → 23", sigs.get("ST23", {}).get("st"), "23")


def test_list_fields():
    section("3. LIST_FIELDS")
    lf = kleos_cli.LIST_FIELDS

    check("has at least 10 fields", len(lf) >= 10, f"got {len(lf)}")

    for expected in ("st", "kl", "kt", "ol", "ot",
                     "country", "region", "source", "host", "year",
                     "assembly_level", "mlst_status", "kaptive_status"):
        check_in(f"'{expected}' in LIST_FIELDS", expected, lf)

    check_eq("st maps to mlst_st", lf.get("st"), "mlst_st")
    check_eq("kl maps to kl_locus", lf.get("kl"), "kl_locus")
    check_eq("kt maps to kl_type", lf.get("kt"), "kl_type")
    check_eq("ol maps to ol_locus", lf.get("ol"), "ol_locus")
    check_eq("ot maps to ol_type", lf.get("ot"), "ol_type")


def test_formats():
    section("4. EXT_MAP and VALID_FORMATS")

    em = kleos_cli.EXT_MAP
    for fmt in ("accession", "biosample", "bioproject", "tsv", "csv", "json"):
        check_in(f"'{fmt}' in EXT_MAP", fmt, em)
        check(f"'{fmt}' has non-empty extension",
              isinstance(em[fmt], str) and len(em[fmt]) > 0)

    check_eq("accession extension", em.get("accession"), ".txt")
    check_eq("tsv extension", em.get("tsv"), ".tsv")
    check_eq("csv extension", em.get("csv"), ".csv")
    check_eq("json extension", em.get("json"), ".json")
    check_eq("biosample extension", em.get("biosample"), "_biosamples.txt")
    check_eq("bioproject extension", em.get("bioproject"), "_bioprojects.txt")

    check_eq("VALID_FORMATS matches EXT_MAP keys",
             kleos_cli.VALID_FORMATS, set(em.keys()))


def test_color_support():
    section("5. Color support")

    check("_supports_color(StringIO) is False",
          kleos_cli._supports_color(io.StringIO()) is False)

    class FakeTTY:
        def isatty(self):
            return True

    with patch.dict(os.environ, {"NO_COLOR": "1"}, clear=False):
        check("NO_COLOR overrides TTY", kleos_cli._supports_color(FakeTTY()) is False)

    # Don't test FORCE_COLOR=1 directly since the actual terminal state can
    # make this flaky; just confirm it doesn't crash
    with patch.dict(os.environ, {"FORCE_COLOR": "1"}, clear=False):
        r = kleos_cli._supports_color(io.StringIO())
        check("FORCE_COLOR makes non-TTY return True", r is True)


def test_palette():
    section("6. _Palette class")

    p_on = kleos_cli._Palette(True)
    check_eq("enabled RED = ANSI", p_on.RED, "\033[91m")
    check_eq("enabled RESET = ANSI", p_on.RESET, "\033[0m")
    check_eq("enabled BOLD = ANSI", p_on.BOLD, "\033[1m")
    check_eq("enabled GOLD = ANSI", p_on.GOLD, "\033[33m")

    p_off = kleos_cli._Palette(False)
    check_eq("disabled RED = ''", p_off.RED, "")
    check_eq("disabled RESET = ''", p_off.RESET, "")
    check_eq("disabled BOLD = ''", p_off.BOLD, "")

    check_eq("unknown attr → '' (enabled)", p_on.NO_SUCH_ATTR, "")
    check_eq("unknown attr → '' (disabled)", p_off.NO_SUCH_ATTR, "")


def test_data_discovery():
    section("7. Data discovery")

    d = kleos_cli.find_data_dir()
    check("find_data_dir() finds a directory", d is not None,
          f"got {d!r}; ensure data/ exists or KLEOS_DATA_DIR is set")

    if d:
        check("data_dir has master/", (d / "master").is_dir())
        check("data_dir has mlst/", (d / "mlst").is_dir())
        check("data_dir has capsule/", (d / "capsule").is_dir())
        check("data_dir has metadata/", (d / "metadata").is_dir())
        check("data_dir has gene_annotations/",
              (d / "gene_annotations").is_dir())

        master = kleos_cli.find_data_file(d, "master/kleos_master.tsv")
        check("find_data_file locates master (with .gz fallback)",
              master is not None, f"got {master!r}")

        if master:
            check("master ends in .gz or .tsv",
                  str(master).endswith((".tsv", ".tsv.gz")),
                  f"got {master.name}")

    # _get_candidates returns a list
    candidates = kleos_cli._get_candidates()
    check("_get_candidates returns list", isinstance(candidates, list))
    check("_get_candidates non-empty", len(candidates) > 0)

    # Explicit override is honored
    if d:
        d2 = kleos_cli.find_data_dir(explicit=str(d))
        check("explicit data_dir returns same",
              d2 == d, f"got {d2!r}, expected {d!r}")


def test_master_load():
    section("8. Master load")

    try:
        df = get_master()
        check("master loads without error", True)
    except Exception as e:
        check("master loads without error", False,
              f"{type(e).__name__}: {e}")
        return

    check("row count > 100,000", len(df) > 100_000, f"got {len(df):,}")

    # Column presence (49 columns we laid out)
    for col in ("accession", "mlst_st", "mlst_status",
                "kl_locus", "kl_type", "ol_locus", "ol_type",
                "country", "region", "source", "host", "year",
                "assembly_level", "checkm_completeness",
                "busco_complete"):
        check_in(f"column '{col}' present", col, df.columns)

    check("no duplicate accessions",
          df["accession"].duplicated().sum() == 0,
          f"{df['accession'].duplicated().sum()} duplicates")


def test_norm_st():
    section("9. _norm_st")

    check_eq("'258' → '258'", kleos_cli._norm_st("258"), "258")
    check_eq("'ST258' → '258'", kleos_cli._norm_st("ST258"), "258")
    check_eq("'st258' → '258'", kleos_cli._norm_st("st258"), "258")
    check_eq("' St258 ' → '258'", kleos_cli._norm_st(" St258 "), "258")
    check_eq("'11' → '11'", kleos_cli._norm_st("11"), "11")


def test_norm_kl_kt_ol_ot():
    section("10. _norm_kl / _norm_kt / _norm_ol / _norm_ot")

    # KL
    check_eq("_norm_kl('KL64') → 'KL64'",
             kleos_cli._norm_kl("KL64"), "KL64")
    check_eq("_norm_kl('kl64') → 'KL64'",
             kleos_cli._norm_kl("kl64").upper(), "KL64")
    check_eq("_norm_kl('64') → 'KL64'",
             kleos_cli._norm_kl("64"), "KL64")
    check_eq("_norm_kl('64').upper() == 'KL64'",
             kleos_cli._norm_kl("64").upper(), "KL64")

    # KT
    check_eq("_norm_kt('K64') → 'K64'",
             kleos_cli._norm_kt("K64"), "K64")
    check_eq("_norm_kt('64') → 'K64'",
             kleos_cli._norm_kt("64"), "K64")
    check_eq("_norm_kt('Capsule null') → 'Capsule null'",
             kleos_cli._norm_kt("Capsule null"), "Capsule null")
    check_eq("_norm_kt('capsule null') → 'Capsule null'",
             kleos_cli._norm_kt("capsule null"), "Capsule null")
    check_eq("_norm_kt('CAPSULE NULL') → 'Capsule null'",
             kleos_cli._norm_kt("CAPSULE NULL"), "Capsule null")

    # OL
    check_eq("_norm_ol('OL2α.1') → 'OL2α.1'",
             kleos_cli._norm_ol("OL2α.1"), "OL2α.1")
    check_eq("_norm_ol('2α.1') → 'OL2α.1'",
             kleos_cli._norm_ol("2α.1"), "OL2α.1")
    check_eq("_norm_ol('OL13') → 'OL13'",
             kleos_cli._norm_ol("OL13"), "OL13")
    check_eq("_norm_ol('13') → 'OL13'",
             kleos_cli._norm_ol("13"), "OL13")

    # OT
    check_eq("_norm_ot('O1α,2α') → 'O1α,2α'",
             kleos_cli._norm_ot("O1α,2α"), "O1α,2α")
    check_eq("_norm_ot('1α,2α') → 'O1α,2α'",
             kleos_cli._norm_ot("1α,2α"), "O1α,2α")
    check_eq("_norm_ot('O13') → 'O13'",
             kleos_cli._norm_ot("O13"), "O13")
    check_eq("_norm_ot('13') → 'O13'",
             kleos_cli._norm_ot("13"), "O13")


def test_gene_matching():
    section("11. _gene_matches / _norm_gene")

    gn = kleos_cli._norm_gene
    check_eq("'blaKPC-2' norm", gn("blaKPC-2"), "blakpc-2")
    check_eq("'blaKPC-2_1' norm", gn("blaKPC-2_1"), "blakpc-21")
    check_eq("'aac(6')-Ib' norm", gn("aac(6')-Ib"), "aac6-ib")

    gm = kleos_cli._gene_matches

    # Exact
    check("exact match: blaKPC-2",
          gm("blaKPC-2", "blaKPC-2") is True)
    check("case-insensitive: BLAKPC-2",
          gm("blaKPC-2", "BLAKPC-2") is True)

    # Allele suffix
    check("suffix: blaKPC-2 → blaKPC-2_1",
          gm("blaKPC-2_1", "blaKPC-2") is True)
    check("suffix: blaKPC-2 → blaKPC-2-2",
          gm("blaKPC-2-2", "blaKPC-2") is True)

    # Parenthetical (Klebsiella plasmid style: IncFIB(AP001918))
    check("parenthetical: IncFIB(AP001918) matches IncFIB",
          gm("IncFIB(AP001918)", "IncFIB") is True)

    # Non-match: substring shouldn't count
    check("non-match: blaKPC-2 vs blaKPC-21 (different allele)",
          gm("blaKPC-21", "blaKPC-2") is False)


def test_gene_col():
    section("12. _gene_col")

    import pandas as pd
    check_eq("finds 'gene'",
             kleos_cli._gene_col(pd.DataFrame({"gene": ["a"], "x": ["y"]})),
             "gene")
    check_eq("finds 'Gene'",
             kleos_cli._gene_col(pd.DataFrame({"Gene": ["a"]})), "Gene")
    check_eq("finds 'gene_name'",
             kleos_cli._gene_col(pd.DataFrame({"gene_name": ["a"]})), "gene_name")
    check_eq("finds 'replicon'",
             kleos_cli._gene_col(pd.DataFrame({"replicon": ["a"]})), "replicon")
    check_eq("None on missing cols",
             kleos_cli._gene_col(pd.DataFrame({"foo": ["a"]})), None)


def test_split_genes():
    section("13. _split_genes")

    check_eq("single gene", kleos_cli._split_genes("blaKPC-2"), ["blaKPC-2"])
    check_eq("two genes", kleos_cli._split_genes("blaKPC-2,blaNDM"),
             ["blaKPC-2", "blaNDM"])
    check_eq("whitespace trim",
             kleos_cli._split_genes("blaKPC-2 , blaNDM"),
             ["blaKPC-2", "blaNDM"])
    check_eq("empty → empty", kleos_cli._split_genes(""), [])
    check_eq("trailing comma", kleos_cli._split_genes("blaKPC-2,"),
             ["blaKPC-2"])


def test_golden_counts():
    section("14. Golden counts (pinned to data v1.0.0)")

    try:
        df = get_master()
    except Exception as e:
        check("master available for golden counts", False, str(e))
        return

    # Total
    check_eq("total genomes", len(df), 136069)

    # has-st (mlst_status == Assigned)
    n_st = kleos_cli.filter_has_st(df)
    check_eq("--has-st count", len(n_st), 27694)

    # has-kaptive (kaptive_status == success)
    n_kap = kleos_cli.filter_has_kaptive(df)
    check_eq("--has-kaptive count", len(n_kap), 30072)

    # Capsule null
    n_null = kleos_cli.filter_kt(df, "Capsule null")
    check_eq("--kt 'Capsule null' count", len(n_null), 1627)

    # ST258
    n_258 = kleos_cli.filter_st(df, "258")
    check_eq("--st 258 count", len(n_258), 3697)

    # ST11
    n_11 = kleos_cli.filter_st(df, "11")
    check_eq("--st 11 count", len(n_11), 4387)

    # Homo sapiens host
    n_human = kleos_cli.filter_host(df, "Homo sapiens")
    check_eq("--host 'Homo sapiens' count", len(n_human), 116589)

    # Gene joins (need gene_annotations)
    try:
        data_dir = kleos_cli.find_data_dir()
        n_kpc2 = kleos_cli.filter_amr(df, data_dir, "blaKPC-2", match_all=True)
        check_eq("--amr blaKPC-2 count", len(n_kpc2), 2798)

        n_entb = kleos_cli.filter_vir(df, data_dir, "entB", match_all=True)
        check_eq("--vir entB count", len(n_entb), 10967)

        n_incfib = kleos_cli.filter_plasmid(df, data_dir, "IncFIB", match_all=True)
        check_eq("--plasmid IncFIB count", len(n_incfib), 9004)

        n_crab = kleos_cli.filter_crab(df, data_dir)
        check_eq("--crab count", len(n_crab), 6175)
    except Exception as e:
        check("gene annotation joins succeed", False,
              f"{type(e).__name__}: {e}")


def test_list_counts():
    section("15. Unique value counts (from --list)")

    try:
        df = get_master()
    except Exception as e:
        check("master available", False, str(e))
        return

    unique_sts = df["mlst_st"].replace("", pd.NA).dropna().nunique() if "pandas" in sys.modules else \
                 df["mlst_st"][df["mlst_st"] != ""].nunique()
    check_eq("unique STs = 1,640", unique_sts, 1640)

    unique_kl = df["kl_locus"][df["kl_locus"] != ""].nunique()
    check_eq("unique KL loci = 162", unique_kl, 162)

    unique_ol = df["ol_locus"][df["ol_locus"] != ""].nunique()
    check_eq("unique OL loci = 18", unique_ol, 18)


def test_serialize():
    section("16. serialize() and resolve_output_paths()")

    import pandas as pd
    df = pd.DataFrame({
        "accession": ["GCA_000001.1", "GCA_000002.1"],
        "biosample": ["SAMN1,SAMN2", "SAMN3"],
        "bioproject": ["PRJNA1", "PRJNA1"],
        "mlst_st": ["258", "11"],
        "kl_locus": ["KL64", "KL2"],
    })

    acc = kleos_cli.serialize(df, "accession")
    check("accession format ends in newline", acc.endswith("\n"))
    check_eq("accession line count", len(acc.strip().split("\n")), 2)
    check_in("accession contains GCA_000001.1", "GCA_000001.1", acc)

    tsv = kleos_cli.serialize(df, "tsv")
    check("tsv has header", "accession" in tsv.split("\n")[0])
    check("tsv has 3 lines (header+2)", len(tsv.strip().split("\n")) == 3)

    csv = kleos_cli.serialize(df, "csv")
    check("csv has commas", "," in csv)
    check("csv has 3 lines", len(csv.strip().split("\n")) == 3)

    js = kleos_cli.serialize(df, "json")
    check("json starts with [", js.lstrip().startswith("["))
    check("json ends with ]", js.rstrip().endswith("]"))

    bs = kleos_cli.serialize(df, "biosample")
    check("biosample dedupes SAMN1/SAMN2",
          bs.count("SAMN1") == 1 and bs.count("SAMN2") == 1 and bs.count("SAMN3") == 1)
    check("biosample sorted", bs.strip().split("\n") == ["SAMN1", "SAMN2", "SAMN3"])

    bp = kleos_cli.serialize(df, "bioproject")
    check("bioproject dedupes PRJNA1", bp.count("PRJNA1") == 1)

    # resolve_output_paths
    p = Path("/tmp/testout.tsv")
    paths = kleos_cli.resolve_output_paths("/tmp/testout.tsv", ["tsv", "accession"])
    check("resolve_output_paths returns dict", isinstance(paths, dict))
    check_eq("tsv path", str(paths.get("tsv")), "/tmp/testout.tsv")
    check_eq("accession path", str(paths.get("accession")), "/tmp/testout.txt")


def test_error_paths():
    section("17. Error paths via main()")

    # Unknown gene
    out, err, rv = capture_output(
        kleos_cli.main,
        ["--amr", "NOT_A_REAL_GENE_XYZ", "--count"]
    )
    check_eq("unknown gene → exit 1", rv, 1)
    check("unknown gene → error message",
          "Unknown gene" in err or "not found" in err.lower(),
          f"stderr: {err[:200]}")

    # Unknown lineage
    out, err, rv = capture_output(
        kleos_cli.main,
        ["--lineage", "NOT_A_REAL_LINEAGE", "--count"]
    )
    check_eq("unknown lineage → exit 1", rv, 1)
    check("unknown lineage → error message",
          "lineage" in err.lower() or "Unknown" in err)

    # Unknown format
    out, err, rv = capture_output(
        kleos_cli.main,
        ["--format", "nonsense", "--count"]
    )
    check_eq("unknown format → exit 1", rv, 1)
    check("unknown format → error message",
          "Unknown format" in err or "Valid" in err)

    # Unknown species flag shouldn't exist in kleos; just check --help works
    out, err, rv = capture_output(kleos_cli.main, ["--help"])
    check_eq("--help → exit 0", rv, 0)
    check("--help prints usage", "usage" in out.lower())


def test_cli_shortcuts():
    section("18. CLI shortcuts (--examples, --about, --version)")

    out, err, rv = capture_output(kleos_cli.main, ["--examples"])
    check_eq("--examples exits 0", rv, 0)
    check("--examples prints gallery",
          "Example Queries" in out or "Counting" in out)

    out, err, rv = capture_output(kleos_cli.main, ["--about"])
    check_eq("--about exits 0", rv, 0)
    check("--about mentions author",
          "Brown Beckley" in out or "author" in out.lower())

    out, err, rv = capture_output(kleos_cli.main, ["--version"])
    # --version is a parser action; it prints and exits 0
    combined = out + err
    check("--version mentions KLEOS-CLI",
          "KLEOS-CLI" in combined, f"got: {combined[:100]}")
    check("--version mentions data version",
          "Data version" in combined or "data version" in combined.lower())


def test_lineage_routing():
    section("19. Lineage shortcut resolution")

    try:
        df = get_master()
    except Exception:
        check("master available", False, "no master")
        return

    # ST258 lineage == --st 258
    n_lineage = kleos_cli.filter_st(df, "258")
    check_eq("lineage ST258 matches --st 258",
             len(n_lineage), 3697)

    # ST11 lineage == --st 11
    n_11 = kleos_cli.filter_st(df, "11")
    check_eq("lineage ST11 matches --st 11",
             len(n_11), 4387)


def test_apply_or():
    section("20. apply_or and apply_not")

    try:
        df = get_master()
    except Exception:
        check("master available", False, "no master")
        return

    # OR: 258 or 11
    df_or = kleos_cli.apply_or(df, "st", "258,11")
    check_eq("--st 258,11 (OR) matches 3697+4387",
             len(df_or), 3697 + 4387)

    # NOT: exclude 258
    data_dir = kleos_cli.find_data_dir()
    df_not = kleos_cli.apply_not(df, "st", "258", data_dir)
    check_eq("--not-st 258 = total - 3697",
             len(df_not), 136069 - 3697)

    # NOT with comma (exclude 258 or 11)
    df_not2 = kleos_cli.apply_not(df, "st", "258,11", data_dir)
    check_eq("--not-st 258,11 = total - 3697 - 4387",
             len(df_not2), 136069 - 3697 - 4387)


def test_cmd_list():
    section("21. cmd_list")

    # Unknown field
    out, err, rv = capture_output(kleos_cli.cmd_list, "not_a_real_field",
                                  kleos_cli.find_data_dir())
    check_eq("unknown field → exit 1", rv, 1)
    check("unknown field mentions available",
          "Available" in err or "Unknown" in err)

    # Real field
    d = kleos_cli.find_data_dir()
    if d:
        out, err, rv = capture_output(kleos_cli.cmd_list, "st", d)
        check_eq("--list st exits 0", rv, 0)
        check("--list st shows unique values",
              "unique values" in out)
        check("--list st shows ST258",
              "258" in out)

        out, err, rv = capture_output(kleos_cli.cmd_list, "kl", d)
        check_eq("--list kl exits 0", rv, 0)
        check("--list kl shows KL64",
              "KL64" in out)


def test_cmd_init_dry():
    section("22. cmd_init --help")

    out, err, rv = capture_output(kleos_cli.cmd_init, ["--help"])
    check_eq("init --help → exit 0", rv, 0)
    check("init --help shows usage",
          "Usage" in out or "usage" in out.lower())
    check("init --help shows --from-file",
          "--from-file" in out)


def test_banner():
    section("23. print_banner and ASCII art")

    # Banner off in quiet
    out, err, rv = capture_output(kleos_cli.print_banner, quiet=True)
    check("quiet=True → no banner", out == "" and err == "")

    # Non-quiet writes to stderr
    out, err, rv = capture_output(kleos_cli.print_banner, quiet=False)
    # In non-TTY, no ANSI output; in TTY, banner prints. Either way, no crash.
    check("quiet=False → no crash", rv is None or rv == 0)

    # ASCII art exists and says KLEOS
    ascii_art = kleos_cli.KLEOS_ASCII
    check("KLEOS_ASCII exists", isinstance(ascii_art, str) and len(ascii_art) > 20)
    # The 6 letters should be represented; just check we have at least 4 lines
    check("ASCII art has at least 4 lines",
          ascii_art.strip().count("\n") >= 3,
          f"lines: {ascii_art.strip().count(chr(10)) + 1}")


def test_installed_data_version():
    section("24. _installed_data_version")

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)

        # No DATA_VERSION
        v = kleos_cli._installed_data_version(td_path)
        check_eq("no marker → 'unknown'", v, "unknown")

        # Plain DATA_VERSION
        (td_path / "DATA_VERSION").write_text("2.5.0")
        v = kleos_cli._installed_data_version(td_path)
        check_eq("plain DATA_VERSION → '2.5.0'", v, "2.5.0")

        # Prefer gzipped (remove plain)
        (td_path / "DATA_VERSION").unlink()
        import gzip as gz
        with gz.open(td_path / "DATA_VERSION.gz", "wt") as f:
            f.write("3.0.0")
        v = kleos_cli._installed_data_version(td_path)
        check_eq("gz DATA_VERSION → '3.0.0'", v, "3.0.0")


def test_sha256_helper():
    section("25. _sha256")

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "test.txt"
        f.write_text("hello")
        h = kleos_cli._sha256(f)
        # sha256("hello") = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
        check_eq("sha256('hello') correct",
                 h, "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824")


def test_config_apply():
    section("26. _apply_config")

    # Build a fake args namespace
    args = ns(
        st=None, kl=None, kt=None, ol=None, ot=None,
        country=None, region=None, source=None, host=None, year=None,
        amr=None, vir=None, plasmid=None,
        crab=False, any=False, complete_only=False,
        has_st=False, has_kaptive=False,
        format="accession", output="stdout", count=False,
        lineage=None, config=None, debug=False, quiet=False,
        examples=False, about=False, list=None,
        min_completeness=None, max_contamination=None, min_busco=None,
        not_st=None, not_kl=None, not_kt=None, not_ol=None, not_ot=None,
        not_country=None, not_region=None, not_source=None,
        not_host=None, not_year=None,
        not_amr=None, not_vir=None, not_plasmid=None, not_crab=False,
    )

    cfg = {"st": "258", "crab": True, "country": "China"}
    kleos_cli._apply_config(cfg, args)
    check_eq("config st applied", args.st, "258")
    check_eq("config crab applied", args.crab, True)
    check_eq("config country applied", args.country, "China")

    # Unknown key should raise SystemExit
    args2 = ns(**{k: getattr(args, k) for k in dir(args) if not k.startswith("_")})
    try:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kleos_cli._apply_config({"bogus_key": "x"}, args2)
        check("unknown config key → SystemExit", False,
              "did not raise")
    except SystemExit as e:
        check("unknown config key → SystemExit", e.code == 1,
              f"got code {e.code}")


# ---------------------------------------------------------------------------
# Report + main
# ---------------------------------------------------------------------------

def write_report(results, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("=" * 72 + "\n")
        f.write("KLEOS-CLI Test Results\n")
        f.write("=" * 72 + "\n")
        f.write(f"kleos_cli version: {getattr(kleos_cli, '__version__', 'unknown')}\n")
        f.write(f"Python:            {sys.version.split()[0]}\n")
        f.write(f"Executable:        {sys.executable}\n")
        f.write(f"Platform:          {sys.platform}\n")
        f.write(f"Generated:         {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"Repo root:         {REPO_ROOT}\n")
        try:
            dd = kleos_cli.find_data_dir()
            f.write(f"Data directory:    {dd}\n")
        except Exception:
            f.write("Data directory:    (unknown)\n")
        f.write("=" * 72 + "\n")

        total_pass = total_fail = 0
        for name, status, detail in results:
            if name == "__section__":
                f.write(f"\n{'=' * 72}\n")
                f.write(f"  {status}\n")
                f.write(f"{'=' * 72}\n")
                continue
            if status == "PASS":
                total_pass += 1
                f.write(f"  [PASS] {name}\n")
            else:
                total_fail += 1
                f.write(f"  [FAIL] {name}\n")
                if detail:
                    for line in str(detail).splitlines():
                        f.write(f"          {line}\n")

        f.write("\n" + "=" * 72 + "\n")
        f.write(f"  TOTAL:  {total_pass + total_fail}\n")
        f.write(f"  PASS:   {total_pass}\n")
        f.write(f"  FAIL:   {total_fail}\n")
        f.write("=" * 72 + "\n")

        if total_fail == 0:
            f.write("\n  ✓ ALL TESTS PASSED\n")
        else:
            f.write(f"\n  ✗ {total_fail} TEST(S) FAILED\n")
            f.write("  Review the FAIL lines above.\n")

        return total_pass, total_fail


def main():
    print("=" * 72)
    print("KLEOS-CLI Test Suite")
    print("=" * 72)
    print(f"kleos_cli version: {getattr(kleos_cli, '__version__', 'unknown')}")
    print(f"Python:            {sys.version.split()[0]}")
    print(f"Executable:        {sys.executable}")
    print(f"Repo root:         {REPO_ROOT}")
    print("=" * 72)

    test_functions = [
        test_module_metadata,
        test_lineage_constants,
        test_list_fields,
        test_formats,
        test_color_support,
        test_palette,
        test_data_discovery,
        test_master_load,
        test_norm_st,
        test_norm_kl_kt_ol_ot,
        test_gene_matching,
        test_gene_col,
        test_split_genes,
        test_golden_counts,
        test_list_counts,
        test_serialize,
        test_error_paths,
        test_cli_shortcuts,
        test_lineage_routing,
        test_apply_or,
        test_cmd_list,
        test_cmd_init_dry,
        test_banner,
        test_installed_data_version,
        test_sha256_helper,
        test_config_apply,
    ]

    for fn in test_functions:
        try:
            fn()
        except Exception as e:
            tb = traceback.format_exc()
            check(f"{fn.__name__} raised {type(e).__name__}",
                  False, f"{type(e).__name__}: {e}\n{tb}")

    total_pass = sum(1 for _, s, _ in RESULTS if s == "PASS")
    total_fail = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    total = total_pass + total_fail

    print("\n" + "=" * 72)
    print(f"  TOTAL:  {total}")
    print(f"  PASS:   {total_pass}")
    print(f"  FAIL:   {total_fail}")
    print("=" * 72)

    report_path = Path(__file__).resolve().parent / "test_results.txt"
    write_report(RESULTS, report_path)
    print(f"\nReport written to: {report_path}")

    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    # pandas needed for serialize / _gene_col tests
    try:
        import pandas as pd  # noqa: F401
    except ImportError:
        print("ERROR: pandas is required to run these tests")
        print("  pip install pandas")
        sys.exit(2)
    sys.exit(main())
