#!/usr/bin/env python3
"""
KLEOS-CLI — Command-line interface for KLEOS.

Query the KLEOS Klebsiella pneumoniae genomic surveillance database from
the terminal. The full dataset ships bundled with the package.

KLEOS is part of the ARGUS initiative for ESKAPE pathogen surveillance.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import signal
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional

import pandas as pd

if sys.platform != "win32" and hasattr(signal, "SIGPIPE"):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)

__version__ = "0.1.0"
__author__ = "Brown Beckley"
__affiliation__ = "University of Ghana Medical School, Accra, Ghana"
__license__ = "MIT"

DATA_REPO = "bbeckley-hub/argus-data"
DATA_ASSET_NAME = "kleos-data.zip"
DATA_TAG_PREFIX = "kleos-data-"

WEB_URL = "https://argus-db.org/kleos/"
GITHUB_URL = "https://github.com/bbeckley-hub/kleos-cli"
GITHUB_ISSUES = GITHUB_URL + "/issues"


# ---------------------------------------------------------------------------
# Color
# ---------------------------------------------------------------------------

def _supports_color(stream):
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class _Palette:
    CODES = {
        "RESET": "\033[0m", "BOLD": "\033[1m", "DIM": "\033[2m",
        "ITALIC": "\033[3m", "UNDER": "\033[4m",
        "RED": "\033[91m", "GREEN": "\033[92m", "YELLOW": "\033[93m",
        "BLUE": "\033[94m", "MAGENTA": "\033[95m", "CYAN": "\033[96m",
        "WHITE": "\033[97m", "GOLD": "\033[33m", "GRAY": "\033[90m",
    }

    def __init__(self, enabled):
        self._on = enabled

    def __getattr__(self, name):
        return self.CODES.get(name, "") if self._on else ""


C = _Palette(_supports_color(sys.stderr))
CO = _Palette(_supports_color(sys.stdout))


# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------

KLEOS_ASCII = r"""
 _  __ _      _____   ___  ____  
| |/ /| |    | ____| / _ \/ ___| 
| ' / | |    |  _|  | | | \___ \ 
| . \ | |___ | |___ | |_| | ___)|
|_|\_\|_____||_____| \___/|____/ 
"""


def print_banner(quiet=False):
    if quiet or not _supports_color(sys.stderr):
        return
    print(f"{C.GOLD}{C.BOLD}{KLEOS_ASCII}{C.RESET}", file=sys.stderr)
    print(
        f"{C.CYAN}  Klebsiella pneumoniae genomic surveillance  ·  v{__version__}{C.RESET}",
        file=sys.stderr,
    )
    print(
        f"{C.DIM}  ARGUS initiative  ·  {__affiliation__}  ·  MIT License{C.RESET}",
        file=sys.stderr,
    )
    print("", file=sys.stderr)


# ---------------------------------------------------------------------------
# Data discovery
# ---------------------------------------------------------------------------

def _xdg_data_home() -> Optional[Path]:
    if sys.platform == "win32":
        ad = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(ad) / "kleos" if ad else None
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "kleos"
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "kleos"
    return Path.home() / ".local" / "share" / "kleos"


def _get_candidates(explicit: Optional[str] = None) -> list[Path]:
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser().resolve())
    env = os.environ.get("KLEOS_DATA_DIR")
    if env:
        candidates.append(Path(env).expanduser().resolve())
    xdg = _xdg_data_home()
    if xdg:
        candidates.append(xdg)
    candidates.extend([
        Path.home() / ".kleos" / "data",
        Path.cwd() / "data",
        Path(sys.prefix) / "share" / "kleos" / "data",
    ])
    return candidates


def find_data_dir(explicit: Optional[str] = None) -> Optional[Path]:
    for c in _get_candidates(explicit):
        try:
            if (c / "master" / "kleos_master.tsv.gz").exists() or \
               (c / "master" / "kleos_master.tsv").exists():
                return c
        except (OSError, PermissionError):
            continue
    return None


def find_data_file(data_dir: Path, *rel_paths: str) -> Optional[Path]:
    for rel in rel_paths:
        p = data_dir / rel
        if p.exists():
            return p
        gz = p.with_suffix(p.suffix + ".gz")
        if gz.exists():
            return gz
    return None


def read_tsv(path, **kwargs) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        gz = path.with_suffix(path.suffix + ".gz")
        if gz.exists():
            path = gz
        else:
            raise FileNotFoundError(
                f"Data file not found: {path}\n"
                f"  Hint: run `kleos init`, or reinstall kleos-cli"
            )
    compression = "gzip" if path.suffix == ".gz" else None
    try:
        return pd.read_csv(path, sep="\t", dtype=str,
                           compression=compression, **kwargs)
    except pd.errors.ParserError as e:
        print(f"⚠️   ParserError in {path.name}: {e}", file=sys.stderr)
        print("    Falling back to Python engine.", file=sys.stderr)
        return pd.read_csv(path, sep="\t", dtype=str,
                           compression=compression,
                           engine="python", on_bad_lines="warn", **kwargs)


def load_master(data_dir: Path) -> pd.DataFrame:
    p = find_data_file(data_dir, "master/kleos_master.tsv")
    if p is None:
        raise FileNotFoundError(
            f"Master table not found under {data_dir}/master/\n"
            f"  Run: kleos init"
        )
    return read_tsv(p)


# ---------------------------------------------------------------------------
# Logging helpers
# ---------------------------------------------------------------------------

def log_loading(msg):   print(f"{C.CYAN}🔍  {msg}{C.RESET}", file=sys.stderr)
def log_found(n):       print(f"{C.GREEN}{C.BOLD}✨  Found {n:,} matching genomes{C.RESET}", file=sys.stderr)
def log_debug(msg):     print(f"{C.GRAY}    [debug] {msg}{C.RESET}", file=sys.stderr)
def log_error(msg):     print(f"{C.RED}{C.BOLD}❌  {msg}{C.RESET}", file=sys.stderr)
def log_warn(msg):      print(f"{C.YELLOW}⚠️   {msg}{C.RESET}", file=sys.stderr)
def log_info(msg):      print(f"{C.CYAN}ℹ️   {msg}{C.RESET}", file=sys.stderr)
def log_write(path, rows, fmt):
    print(f"{C.GREEN}💾{C.RESET}  {C.CYAN}{path}{C.RESET}  "
          f"{C.DIM}({rows:,} rows · {fmt.upper()}){C.RESET}", file=sys.stderr)


def debug_step(label, df, enabled):
    if enabled:
        log_debug(f"{label}: {len(df):,} rows")


def log_zero():
    print(f"{C.YELLOW}{C.BOLD}⚠️   Found 0 matching genomes{C.RESET}", file=sys.stderr)
    print(f"{C.GRAY}    💡  Try removing a filter, or run with "
          f"{C.BOLD}--debug{C.RESET}{C.GRAY} to see where the count drops.{C.RESET}",
          file=sys.stderr)


# ---------------------------------------------------------------------------
# Filter functions
# ---------------------------------------------------------------------------

def _norm_st(value):
    v = str(value).strip()
    if v.upper().startswith("ST"):
        v = v[2:]
    return v


def filter_st(df, value, debug=False):
    t = _norm_st(value)
    col = df["mlst_st"].fillna("").astype(str).str.strip()
    col = col.str.replace(r"^[Ss][Tt]", "", regex=True)
    result = df[col == t]
    debug_step(f"--st {t}", result, debug)
    return result


def _norm_kl(value):
    """Normalise a K-locus value: accept 'KL64', 'kl64', '64'."""
    v = str(value).strip()
    if not v.upper().startswith("KL"):
        v = "KL" + v
    return v


def _norm_kt(value):
    """Normalise a K-type value: 'K64' or 'Capsule null'."""
    v = str(value).strip()
    if v.lower() == "capsule null":
        return "Capsule null"
    if not v.upper().startswith("K"):
        v = "K" + v
    return v


def _norm_ol(value):
    """Normalise an O-locus value: 'OL2α.1', 'ol2α.1', '2α.1'."""
    v = str(value).strip()
    if not v.upper().startswith("OL"):
        v = "OL" + v
    return v


def _norm_ot(value):
    """Normalise an O-type value: 'O1α,2α' or '1α,2α'."""
    v = str(value).strip()
    if not v.upper().startswith("O"):
        v = "O" + v
    return v


def filter_kl(df, value, debug=False):
    """Filter by K locus (KL64, KL2, ...)."""
    t = _norm_kl(value).upper()
    result = df[df["kl_locus"].fillna("").str.upper().str.strip() == t]
    debug_step(f"--kl {_norm_kl(value)}", result, debug)
    return result


def filter_kt(df, value, debug=False):
    """Filter by K type (K64, K2, or 'Capsule null')."""
    t = _norm_kt(value)
    col = df["kl_type"].fillna("").str.strip()
    result = df[col.str.lower() == t.lower()]
    debug_step(f"--kt {t}", result, debug)
    return result


def filter_ol(df, value, debug=False):
    """Filter by O locus (OL2α.1, OL13, ...)."""
    t = _norm_ol(value).upper()
    result = df[df["ol_locus"].fillna("").str.upper().str.strip() == t]
    debug_step(f"--ol {_norm_ol(value)}", result, debug)
    return result


def filter_ot(df, value, debug=False):
    """Filter by O type (O1α,2α, O13, ...)."""
    t = _norm_ot(value)
    result = df[df["ol_type"].fillna("").str.strip() == t]
    debug_step(f"--ot {t}", result, debug)
    return result


def filter_country(df, value, debug=False):
    c = str(value).strip().lower()
    col_a = df["country"].fillna("").str.lower()
    col_b = df["country_raw"].fillna("").str.lower() if "country_raw" in df.columns else col_a
    result = df[
        col_a.str.contains(c, na=False, regex=False)
        | col_b.str.contains(c, na=False, regex=False)
    ]
    debug_step(f"--country '{value}'", result, debug)
    return result


def filter_region(df, value, debug=False):
    c = str(value).strip().lower()
    result = df[df["region"].fillna("").str.lower().str.contains(c, na=False, regex=False)]
    debug_step(f"--region '{value}'", result, debug)
    return result


def filter_source(df, value, debug=False):
    s = str(value).strip().lower()
    col_a = df["source"].fillna("").str.lower()
    col_b = df["source_raw"].fillna("").str.lower() if "source_raw" in df.columns else col_a
    result = df[
        col_a.str.contains(s, na=False, regex=False)
        | col_b.str.contains(s, na=False, regex=False)
    ]
    debug_step(f"--source '{value}'", result, debug)
    return result


def filter_host(df, value, debug=False):
    h = str(value).strip()
    result = df[df["host"].fillna("").str.contains(h, case=False, na=False, regex=False)]
    debug_step(f"--host '{value}'", result, debug)
    return result


def filter_year(df, value, debug=False):
    yc = df["year"].fillna("").astype(str).str[:4]
    if "-" in str(value):
        a, b = str(value).split("-", 1)
        result = df[(yc >= a.strip()) & (yc <= b.strip())]
        debug_step(f"--year {a}-{b}", result, debug)
    else:
        result = df[yc == str(value).strip()]
        debug_step(f"--year {value}", result, debug)
    return result


def filter_complete(df, debug=False):
    result = df[df["assembly_level"].fillna("") == "Complete Genome"]
    debug_step("--complete-only", result, debug)
    return result


def filter_min_completeness(df, value, debug=False):
    comp = pd.to_numeric(df["checkm_completeness"], errors="coerce")
    result = df[comp >= float(value)]
    debug_step(f"--min-completeness {value}", result, debug)
    return result


def filter_max_contamination(df, value, debug=False):
    cont = pd.to_numeric(df["checkm_contamination"], errors="coerce")
    result = df[cont <= float(value)]
    debug_step(f"--max-contamination {value}", result, debug)
    return result


def filter_min_busco(df, value, debug=False):
    comp = pd.to_numeric(df["busco_complete"], errors="coerce")
    result = df[comp >= float(value)]
    debug_step(f"--min-busco {value}", result, debug)
    return result


def filter_has_st(df, debug=False):
    mask = df["mlst_status"].fillna("").str.strip().eq("Assigned") & \
           df["mlst_st"].fillna("").str.strip().ne("")
    result = df[mask]
    debug_step("--has-st", result, debug)
    return result


def filter_has_kaptive(df, debug=False):
    mask = df["kaptive_status"].fillna("").str.strip().str.lower().eq("success") & \
           df["kl_locus"].fillna("").str.strip().ne("")
    result = df[mask]
    debug_step("--has-kaptive", result, debug)
    return result


# ---------------------------------------------------------------------------
# Gene filters (joined by accession at query time)
# ---------------------------------------------------------------------------

def _gene_col(df_gene):
    for c in ["gene", "Gene", "gene_name", "Gene_Name",
              "replicon", "Replicon"]:
        if c in df_gene.columns:
            return c
    return None


def _norm_gene(name):
    s = str(name).strip().lower()
    s = re.sub(r"[()\[\]\s]", "", s)
    return s


def _gene_matches(value, request):
    """Anchored match — exact, allele suffix, bracket-normalized, or
    family prefix with reference-allele parenthetical."""
    v = str(value).strip().lower()
    g = str(request).strip().lower()
    if v == g:
        return True
    if v.startswith(g + "_") or v.startswith(g + "-") or v.startswith(g + "("):
        return True
    nv = _norm_gene(v)
    ng = _norm_gene(g)
    return nv == ng or nv.startswith(ng + "_") or nv.startswith(ng + "-")


def _split_genes(value):
    return [g.strip() for g in str(value).split(",") if g.strip()]


def _gene_filter(df, gene_path, genes, match_all, label, debug=False):
    if gene_path is None or not Path(gene_path).exists():
        log_error(f"Gene table not found for {label}: {gene_path}")
        log_info("Reinstall the package or run: kleos init")
        sys.exit(1)

    df_gene = read_tsv(gene_path)
    if "accession" not in df_gene.columns:
        log_error(f"Gene table {Path(gene_path).name} has no accession column")
        sys.exit(1)

    df_gene["accession"] = (
        df_gene["accession"].astype(str)
        .str.replace(r"\.(fna|fasta|fa)$", "", regex=True)
    )

    gene_col = _gene_col(df_gene)
    if not gene_col:
        log_warn(f"No gene column found in {Path(gene_path).name}")
        return df

    vocab = df_gene[gene_col].fillna("").astype(str)

    unknown = []
    for g in genes:
        if not vocab.map(lambda v, _g=g: _gene_matches(v, _g)).any():
            unknown.append(g)

    if unknown:
        log_error(f"Unknown gene(s) in {Path(gene_path).name}: {', '.join(unknown)}")
        examples = sorted(set(vocab.head(50).tolist()))
        print(f"    Example valid names: {', '.join(examples[:15])}",
              file=sys.stderr)
        sys.exit(1)

    hit_sets = []
    for g in genes:
        mask = vocab.map(lambda v, _g=g: _gene_matches(v, _g))
        hit_sets.append(set(df_gene.loc[mask, "accession"]))

    if match_all:
        valid = hit_sets[0] if hit_sets else set()
        for s in hit_sets[1:]:
            valid = valid.intersection(s)
    else:
        valid = set()
        for s in hit_sets:
            valid = valid.union(s)

    result = df[df["accession"].isin(valid)]
    debug_step(f"{label} {','.join(genes)}", result, debug)
    return result


def _amr_path(data_dir):
    return find_data_file(
        data_dir,
        "gene_annotations/amr_all.tsv",
        "gene_annotation/amr_all.tsv",
    )


def _vir_path(data_dir):
    return find_data_file(
        data_dir,
        "gene_annotations/vfdb_all.tsv",
        "gene_annotation/vfdb_all.tsv",
        "gene_annotations/vir_all.tsv",
    )


def _plasmid_path(data_dir):
    return find_data_file(
        data_dir,
        "gene_annotations/plasmid_all.tsv",
        "gene_annotation/plasmid_all.tsv",
    )


def filter_amr(df, data_dir, genes, match_all, debug=False):
    return _gene_filter(
        df, _amr_path(data_dir), _split_genes(genes), match_all,
        "--amr", debug,
    )


def filter_vir(df, data_dir, genes, match_all, debug=False):
    return _gene_filter(
        df, _vir_path(data_dir), _split_genes(genes), match_all,
        "--vir", debug,
    )


def filter_plasmid(df, data_dir, genes, match_all, debug=False):
    return _gene_filter(
        df, _plasmid_path(data_dir), _split_genes(genes), match_all,
        "--plasmid", debug,
    )


# Acquired carbapenemases in Klebsiella
CARBAPENEMASE_RE = re.compile(
    r"bla(?:KPC|NDM|VIM|IMP|OXA-48|OXA-181|OXA-232|OXA-244|OXA-436|OXA-439)",
    re.IGNORECASE,
)


def filter_crab(df, data_dir, debug=False):
    amr_path = _amr_path(data_dir)
    if amr_path is None:
        log_warn("AMR table not found; cannot apply --crab")
        return df

    amr = read_tsv(amr_path)
    amr["accession"] = amr["accession"].astype(str).str.replace(
        r"\.(fna|fasta|fa)$", "", regex=True
    )
    gene_col = _gene_col(amr)
    if not gene_col:
        log_warn("No gene column in AMR table")
        return df

    hits = amr[amr[gene_col].fillna("").str.contains(CARBAPENEMASE_RE, na=False)]
    accs = set(hits["accession"])
    result = df[df["accession"].isin(accs)]
    debug_step(
        f"--crab ({len(accs):,} accessions with acquired carbapenemase)",
        result, debug,
    )
    return result


# ---------------------------------------------------------------------------
# Boolean OR / NOT
# ---------------------------------------------------------------------------

OR_FN = {
    "st": filter_st,
    "kl": filter_kl,
    "kt": filter_kt,
    "ol": filter_ol,
    "ot": filter_ot,
    "country": filter_country,
    "region": filter_region,
    "source": filter_source,
    "host": filter_host,
    "year": filter_year,
}

GENE_FN = {
    "amr": filter_amr,
    "vir": filter_vir,
    "plasmid": filter_plasmid,
}


def apply_or(df, fname, value, debug=False):
    parts = [p.strip() for p in str(value).split(",") if p.strip()]
    if len(parts) <= 1:
        return OR_FN[fname](df, value, debug=debug)
    mask = pd.Series(False, index=df.index)
    for p in parts:
        sub = OR_FN[fname](df, p, debug=debug)
        mask |= df.index.isin(sub.index)
    result = df[mask]
    debug_step(
        "--" + fname.replace("_", "-") + " " + " | ".join(parts),
        result, debug,
    )
    return result


def apply_not(df, fname, value, data_dir, debug=False):
    if fname == "crab":
        sub = filter_crab(df, data_dir, debug=debug)
    elif fname in GENE_FN:
        sub = GENE_FN[fname](
            df, data_dir, str(value), match_all=False, debug=debug
        )
    else:
        parts = [p.strip() for p in str(value).split(",") if p.strip()]
        mask = pd.Series(False, index=df.index)
        for p in parts:
            s = OR_FN[fname](df, p, debug=debug)
            mask |= df.index.isin(s.index)
        sub = df[mask]

    result = df[~df.index.isin(sub.index)]
    debug_step("--not-" + fname.replace("_", "-") + " " + str(value),
               result, debug)
    return result


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

EXT_MAP = {
    "accession": ".txt",
    "biosample": "_biosamples.txt",
    "bioproject": "_bioprojects.txt",
    "tsv": ".tsv",
    "csv": ".csv",
    "json": ".json",
}
VALID_FORMATS = set(EXT_MAP.keys())


def serialize(df, fmt):
    if fmt == "accession":
        return "\n".join(df["accession"].tolist()) + ("\n" if len(df) else "")
    if fmt == "tsv":
        return df.to_csv(sep="\t", index=False)
    if fmt == "csv":
        return df.to_csv(index=False)
    if fmt == "json":
        return df.to_json(orient="records", indent=2, force_ascii=False)
    if fmt in ("biosample", "bioproject"):
        col = "biosample" if fmt == "biosample" else "bioproject"
        if col not in df.columns:
            return ""
        seen = set()
        for val in df[col].dropna():
            for piece in str(val).split(","):
                piece = piece.strip()
                if piece and piece != "NA":
                    seen.add(piece)
        return "\n".join(sorted(seen)) + "\n" if seen else ""
    raise ValueError(f"Unknown format: {fmt}")


def resolve_output_paths(base_output, formats):
    p = Path(base_output)
    for ext in EXT_MAP.values():
        if p.suffix == ext:
            p = p.with_suffix("")
            break
    return {fmt: Path(str(p) + EXT_MAP[fmt]) for fmt in formats}


def print_footer(quiet=False, count_mode=False):
    if quiet:
        return
    line = f"{C.GRAY}{'─' * 76}{C.RESET}"
    print("", file=sys.stderr)
    print(line, file=sys.stderr)
    if count_mode:
        print(
            f"{C.CYAN}  🧬  {WEB_URL}  ·  kleos --about  ·  kleos --help{C.RESET}",
            file=sys.stderr,
        )
    else:
        print(
            f"{C.GOLD}{C.BOLD}  🧬  KLEOS-CLI{C.RESET}  "
            f"{C.DIM}·  {__affiliation__}{C.RESET}",
            file=sys.stderr,
        )
        print(f"{C.CYAN}  🌐  Web     {C.RESET}{WEB_URL}",
              file=sys.stderr)
        print(f"{C.GOLD}  ⭐  Star    {C.RESET}{GITHUB_URL}",
              file=sys.stderr)
        print(f"{C.RED}  🐛  Bugs    {C.RESET}{GITHUB_ISSUES}",
              file=sys.stderr)
        print(
            f"{C.CYAN}  📚  Docs    {C.RESET}kleos --examples  ·  "
            f"kleos --about  ·  kleos --list <field>",
            file=sys.stderr,
        )
    print(line, file=sys.stderr)


# ---------------------------------------------------------------------------
# Help / examples / about
# ---------------------------------------------------------------------------

HELP_EPILOG = f"""
{CO.GOLD}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}
{CO.GOLD}{CO.BOLD}  ⚡  QUICK EXAMPLES{CO.RESET}
{CO.GOLD}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}

{CO.CYAN}  Count ST258 genomes:{CO.RESET}
    $ kleos --st 258 --count

{CO.CYAN}  Carbapenemase-producing K. pneumoniae in Europe:{CO.RESET}
    $ kleos --crab --region Europe --count

{CO.CYAN}  KPC-2 producers:{CO.RESET}
    $ kleos --amr blaKPC-2 --count

{CO.CYAN}  K-locus KL64 genomes:{CO.RESET}
    $ kleos --kl KL64 --count

{CO.CYAN}  O-locus OL2α.1 genomes:{CO.RESET}
    $ kleos --ol OL2α.1 --count

{CO.CYAN}  Hypermucoviscous clinical clone ST23:{CO.RESET}
    $ kleos --lineage ST23 --count

{CO.CYAN}  Boolean: ST258 or ST11, excluding NDM carriers:{CO.RESET}
    $ kleos --st 258,ST11 --not-amr blaNDM --count

{CO.CYAN}  List available values:{CO.RESET}
    $ kleos --list st
    $ kleos --list kl
    $ kleos --list country

{CO.GOLD}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}
{CO.GOLD}{CO.BOLD}  📚  MORE INFORMATION{CO.RESET}
{CO.GOLD}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}

    kleos --examples      Full gallery of example queries
    kleos --about         Author, affiliation, citations, and links
    kleos --list FIELD    List unique values in a column
    kleos --version       CLI version and data version
"""


EXAMPLES_GALLERY = f"""
{CO.CYAN}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}
{CO.CYAN}{CO.BOLD}  🧬  KLEOS CLI — Example Queries{CO.RESET}
{CO.GRAY}      Copy-paste these into your terminal.{CO.RESET}
{CO.CYAN}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}

{CO.GOLD}{CO.BOLD}  📊  Counting genomes{CO.RESET}
    {CO.CYAN}$ kleos --st 258 --count{CO.RESET}
    {CO.CYAN}$ kleos --kl KL64 --count{CO.RESET}
    {CO.CYAN}$ kleos --crab --count{CO.RESET}
    {CO.CYAN}$ kleos --has-kaptive --count{CO.RESET}

{CO.GOLD}{CO.BOLD}  📤  Exporting accessions{CO.RESET}
    {CO.CYAN}$ kleos --st 258 -o st258.txt{CO.RESET}
    {CO.CYAN}$ kleos --st 258 --format tsv,accession -o st258_results{CO.RESET}
    {CO.CYAN}$ kleos --amr blaKPC-2 --format csv,json,accession -o kpc2{CO.RESET}

{CO.GOLD}{CO.BOLD}  🧬  Typing filters{CO.RESET}
    {CO.CYAN}$ kleos --st 258 --count{CO.RESET}
    {CO.CYAN}$ kleos --kl KL64 --count{CO.RESET}
    {CO.CYAN}$ kleos --kt K64 --count{CO.RESET}
    {CO.CYAN}$ kleos --kt "Capsule null" --count{CO.RESET}
    {CO.CYAN}$ kleos --ol OL2α.1 --count{CO.RESET}
    {CO.CYAN}$ kleos --ot "O1α,2α" --count{CO.RESET}

{CO.GOLD}{CO.BOLD}  🌍  Geography and source{CO.RESET}
    {CO.CYAN}$ kleos --country China --count{CO.RESET}
    {CO.CYAN}$ kleos --region Europe --source blood --count{CO.RESET}
    {CO.CYAN}$ kleos --host "Homo sapiens" --count{CO.RESET}

{CO.GOLD}{CO.BOLD}  💊  Gene content{CO.RESET}
    {CO.CYAN}$ kleos --amr blaKPC-2 --count{CO.RESET}
    {CO.CYAN}$ kleos --amr blaKPC,blaNDM --any --count{CO.RESET}
    {CO.CYAN}$ kleos --vir entB --count{CO.RESET}
    {CO.CYAN}$ kleos --plasmid IncFIB --count{CO.RESET}

{CO.GOLD}{CO.BOLD}  ⚙️  Quality filters{CO.RESET}
    {CO.CYAN}$ kleos --complete-only --count{CO.RESET}
    {CO.CYAN}$ kleos --min-completeness 95 --count{CO.RESET}
    {CO.CYAN}$ kleos --min-busco 95 --count{CO.RESET}

{CO.GOLD}{CO.BOLD}  🔍  Exploring the data{CO.RESET}
    {CO.CYAN}$ kleos --list st{CO.RESET}
    {CO.CYAN}$ kleos --list kl{CO.RESET}
    {CO.CYAN}$ kleos --list kt{CO.RESET}
    {CO.CYAN}$ kleos --list ol{CO.RESET}
    {CO.CYAN}$ kleos --list country{CO.RESET}
"""


ABOUT_TEXT = f"""
{CO.CYAN}{CO.BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{CO.RESET}

  {CO.CYAN}Author:{CO.RESET}       {__author__}
  {CO.CYAN}Affiliation:{CO.RESET}  {__affiliation__}
  {CO.CYAN}License:{CO.RESET}      {__license__}
  {CO.CYAN}Version:{CO.RESET}      v{__version__}

{CO.GOLD}{CO.BOLD}  📖  About KLEOS{CO.RESET}
{CO.GRAY}  ─────────────────────────────────────────────────────────────{CO.RESET}

  KLEOS is a Klebsiella pneumoniae genomic surveillance database and CLI
  within the ARGUS initiative for ESKAPE pathogen surveillance.

  The master table bundles Oxford MLST, Kaptive KL and OL typing, and
  epidemiological metadata. Gene annotations (AMR, VFDB, plasmid) are
  stored separately and joined by accession at query time.

{CO.GOLD}{CO.BOLD}  🔗  Links{CO.RESET}
{CO.GRAY}  ─────────────────────────────────────────────────────────────{CO.RESET}

    {CO.CYAN}🌐  Web platform:{CO.RESET}    {WEB_URL}
    {CO.CYAN}📦  PyPI:{CO.RESET}            https://pypi.org/project/kleos-cli/
    {CO.CYAN}📚  CLI repo:{CO.RESET}        {GITHUB_URL}
    {CO.CYAN}🧬  ARGUS umbrella:{CO.RESET}  https://argus-db.org/
    {CO.CYAN}🐛  Report bugs:{CO.RESET}     {GITHUB_ISSUES}
"""


# ---------------------------------------------------------------------------
# --version
# ---------------------------------------------------------------------------

def _installed_data_version(target: Path) -> str:
    for name in ("DATA_VERSION.gz", "DATA_VERSION"):
        vf = target / name
        if vf.exists():
            try:
                if name.endswith(".gz"):
                    with gzip.open(vf, "rt") as f:
                        return f.read().strip() or "unknown"
                return vf.read_text().strip() or "unknown"
            except OSError:
                return "unknown"
    return "unknown"


def _version_str():
    base = f"KLEOS-CLI v{__version__} — {__affiliation__}"
    try:
        d = find_data_dir()
        if d:
            version = _installed_data_version(d)
            base += f"\n Data version: {version}  ({d})"
    except Exception:
        pass
    return base


# ---------------------------------------------------------------------------
# --list
# ---------------------------------------------------------------------------

LIST_FIELDS = {
    "st": "mlst_st",
    "kl": "kl_locus",
    "kt": "kl_type",
    "ol": "ol_locus",
    "ot": "ol_type",
    "country": "country",
    "region": "region",
    "source": "source",
    "host": "host",
    "year": "year",
    "assembly_level": "assembly_level",
    "mlst_status": "mlst_status",
    "kaptive_status": "kaptive_status",
}


def cmd_list(field: str, data_dir: Path, top: int = 50) -> int:
    col = LIST_FIELDS.get(field.lower())
    if not col:
        log_error(f"Unknown field '{field}'.")
        print(f"    Available: {', '.join(sorted(LIST_FIELDS))}", file=sys.stderr)
        return 1

    df = load_master(data_dir)
    if col not in df.columns:
        log_error(f"Column '{col}' not found in master table.")
        return 1

    values = df[col].fillna("").astype(str).str.strip()
    values = values[values != ""]
    counts = values.value_counts()

    print(f"{field}: {len(counts):,} unique values")
    print("─" * 60)
    for value, count in counts.head(top).items():
        print(f"  {value:<40} {count:>10,}")
    if len(counts) > top:
        print(f"  ... and {len(counts) - top:,} more")
    return 0


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------

def _download_with_progress(url: str, dest: Path) -> None:
    print(f"{C.CYAN}📥{C.RESET}  Downloading...", file=sys.stderr)
    last_pct = -1

    def _hook(blocks, block_size, total_size):
        nonlocal last_pct
        if total_size <= 0:
            return
        downloaded = blocks * block_size
        pct = int(100 * downloaded / total_size)
        if pct != last_pct and pct % 5 == 0:
            mb_done = downloaded / 1_048_576
            mb_total = total_size / 1_048_576
            bar_len = 30
            filled = int(bar_len * pct / 100)
            bar = "█" * filled + "░" * (bar_len - filled)
            print(
                f"    {C.CYAN}{bar}{C.RESET}  {pct:3d}%  "
                f"({mb_done:.1f}/{mb_total:.1f} MB)",
                file=sys.stderr, end="\r",
            )
            last_pct = pct

    urllib.request.urlretrieve(url, str(dest), reporthook=_hook)
    print("", file=sys.stderr)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _latest_data_tag() -> Optional[str]:
    url = f"https://api.github.com/repos/{DATA_REPO}/releases?per_page=100"
    try:
        req = urllib.request.Request(
            url, headers={"Accept": "application/vnd.github+json"}
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            releases = json.load(r)
    except Exception:
        return None
    for rel in releases:
        tag = rel.get("tag_name", "")
        if tag.startswith(DATA_TAG_PREFIX):
            return tag
    return None


def _resolve_data_url(version: Optional[str]) -> tuple[str, str]:
    if version and version.lower() not in ("latest", "main"):
        tag = version.strip()
        if not tag.startswith("v") and not tag.startswith(DATA_TAG_PREFIX):
            tag = "v" + tag
        if not tag.startswith(DATA_TAG_PREFIX):
            tag = DATA_TAG_PREFIX + tag
        base = (
            f"https://github.com/{DATA_REPO}/releases/download/"
            f"{tag}/{DATA_ASSET_NAME}"
        )
        return base, f"{base}.sha256"

    tag = _latest_data_tag()
    if tag:
        base = (
            f"https://github.com/{DATA_REPO}/releases/download/"
            f"{tag}/{DATA_ASSET_NAME}"
        )
        return base, f"{base}.sha256"

    base = (
        f"https://github.com/{DATA_REPO}/releases/latest/download/"
        f"{DATA_ASSET_NAME}"
    )
    return base, f"{base}.sha256"


def _resolve_init_target(output: Optional[str]) -> Path:
    if output:
        return Path(output).expanduser().resolve()

    env = os.environ.get("KLEOS_DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()

    for candidate in _get_candidates():
        try:
            has_data = (
                (candidate / "master" / "kleos_master.tsv.gz").exists()
                or (candidate / "master" / "kleos_master.tsv").exists()
            )
            if has_data and os.access(candidate, os.W_OK):
                return candidate
        except (OSError, PermissionError):
            continue

    return Path.home() / ".kleos" / "data"


def cmd_init(argv):
    output: Optional[str] = None
    version: Optional[str] = None
    force = False
    from_file: Optional[Path] = None
    quiet = False
    allow_unverified = "--allow-unverified" in argv

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-o", "--output", "--path", "--data-dir"):
            output = argv[i + 1]
            i += 2
        elif a in ("-v", "--version"):
            version = argv[i + 1]
            i += 2
        elif a in ("-f", "--from-file"):
            from_file = Path(argv[i + 1]).expanduser()
            i += 2
        elif a in ("--force", "--allow-unverified"):
            if a == "--force":
                force = True
            i += 1
        elif a in ("-q", "--quiet"):
            quiet = True
            i += 1
        elif a in ("-h", "--help"):
            print("""Usage: kleos init [OPTIONS]

Download or refresh the KLEOS data bundle.

Where does it write?
  1. --output <path>
  2. $KLEOS_DATA_DIR
  3. Existing writable data location
  4. ~/.kleos/data (default for new installs)

Options:
  -o, --output PATH       Install to PATH (default: auto)
  -v, --version VERSION   Specific data version (default: latest)
  -f, --from-file ZIP     Install from a local zip with .sha256 sidecar
  --force                 Overwrite without asking
  --allow-unverified      Skip checksum when the checksum file is missing
  -q, --quiet             Suppress banner
""")
            return 0
        else:
            i += 1

    target = _resolve_init_target(output)

    if not quiet:
        print_banner(quiet=False)

    master_tsv = target / "master" / "kleos_master.tsv"
    master_gz = target / "master" / "kleos_master.tsv.gz"
    has_data = master_tsv.exists() or master_gz.exists()

    if has_data and not force and from_file is None and version is None:
        print(f"{C.GREEN}✓{C.RESET}  Data already installed at {target}",
              file=sys.stderr)
        print(f"    Installed version: {_installed_data_version(target)}",
              file=sys.stderr)
        print(
            f"    Use {C.CYAN}--force{C.RESET} to reinstall, "
            f"or {C.CYAN}-v <version>{C.RESET} to install a specific version.",
            file=sys.stderr,
        )
        print_footer(quiet, count_mode=True)
        return 0

    target.mkdir(parents=True, exist_ok=True)
    tmp_zip: Optional[Path] = None

    try:
        if from_file is not None:
            if not from_file.exists():
                log_error(f"Local zip not found: {from_file}")
                return 1
            zip_path = from_file
            print(
                f"{C.CYAN}📦{C.RESET}  Installing from local file: {zip_path}",
                file=sys.stderr,
            )
            sidecar = Path(str(from_file) + ".sha256")
            if sidecar.exists():
                expected = sidecar.read_text().split()[0].strip()
                actual = _sha256(zip_path)
                if expected.lower() != actual.lower():
                    log_error("Checksum mismatch — file may be corrupted")
                    return 1
                print(f"{C.GREEN}✓{C.RESET}  Checksum verified",
                      file=sys.stderr)
            elif allow_unverified:
                log_warn(
                    f"No checksum sidecar ({sidecar.name}) — proceeding "
                    "without verification (--allow-unverified)"
                )
            else:
                log_error(
                    f"No checksum sidecar ({sidecar.name}) — refusing to install"
                )
                print(
                    f"    Create it with: {C.CYAN}sha256sum {zip_path} > "
                    f"{sidecar}{C.RESET}",
                    file=sys.stderr,
                )
                return 1
        else:
            zip_url, sha_url = _resolve_data_url(version)
            print(f"{C.CYAN}📥{C.RESET}  Downloading KLEOS data",
                  file=sys.stderr)
            print(f"    {C.DIM}URL:    {zip_url}{C.RESET}", file=sys.stderr)
            print(f"    {C.DIM}Target: {target}{C.RESET}", file=sys.stderr)
            print("", file=sys.stderr)

            tmp_dir = Path(tempfile.mkdtemp(prefix="kleos-init-"))
            zip_path = tmp_dir / DATA_ASSET_NAME

            try:
                _download_with_progress(zip_url, zip_path)
            except urllib.error.HTTPError as e:
                log_error(f"Download failed: HTTP {e.code}")
                if e.code == 404:
                    print("    The release or asset does not exist.",
                          file=sys.stderr)
                    print(
                        f"    Check: https://github.com/{DATA_REPO}/releases",
                        file=sys.stderr,
                    )
                return 1
            except Exception as e:
                log_error(f"Download failed: {e}")
                return 1

            try:
                with urllib.request.urlopen(sha_url, timeout=30) as r:
                    expected = r.read().decode().split()[0].strip()
                actual = _sha256(zip_path)
                if expected.lower() != actual.lower():
                    log_error("Checksum mismatch — download may be corrupted")
                    return 1
                print(f"{C.GREEN}✓{C.RESET}  Checksum verified",
                      file=sys.stderr)
            except Exception:
                if allow_unverified:
                    log_warn("Checksum not available — proceeding "
                             "(--allow-unverified)")
                else:
                    log_error("Checksum file could not be downloaded — aborting")
                    print(
                        f"    Re-run with {C.CYAN}--allow-unverified{C.RESET} "
                        "to skip checksum verification.",
                        file=sys.stderr,
                    )
                    return 1

            tmp_zip = zip_path

        print(f"{C.CYAN}📂{C.RESET}  Extracting...", file=sys.stderr)
        with zipfile.ZipFile(zip_path, "r") as z:
            names = z.namelist()
            z.extractall(target)

        installed_version = _installed_data_version(target)

        if not master_tsv.exists() and not master_gz.exists():
            log_error("Zip extracted, but master/kleos_master.tsv is missing")
            return 1

        n_files = len([n for n in names if not n.endswith("/")])
        total_bytes = sum(
            (target / n).stat().st_size for n in names if (target / n).is_file()
        )
        total_mb = total_bytes / 1_048_576

        print(
            f"{C.GREEN}✓{C.RESET}  Data installed → {target}\n"
            f"    Version: {installed_version}\n"
            f"    Files:   {n_files}\n"
            f"    Size:    {total_mb:.1f} MB",
            file=sys.stderr,
        )
        print_footer(quiet, count_mode=True)
        return 0

    except zipfile.BadZipFile:
        log_error("Downloaded file is not a valid zip")
        return 1
    except Exception as e:
        log_error(f"Unexpected error: {e}")
        return 1
    finally:
        if tmp_zip and tmp_zip.exists():
            try:
                tmp_zip.unlink()
                tmp_zip.parent.rmdir()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Lineage shortcuts
# ---------------------------------------------------------------------------

LINEAGE_SIGNATURES = {
    "ST258": {"st": "258"},    # Pandemic KPC clone
    "ST11":  {"st": "11"},     # Asian KPC / OXA-232
    "ST147": {"st": "147"},    # NDM / OXA-48, high virulence
    "ST307": {"st": "307"},    # Globally emerging MDR
    "ST512": {"st": "512"},    # KPC Italy
    "ST101": {"st": "101"},    # NDM / OXA-48
    "ST383": {"st": "383"},    # Emerging
    "ST17":  {"st": "17"},     # Hypermucoviscous
    "ST15":  {"st": "15"},     # Global ESBL
    "ST395": {"st": "395"},    # Emerging
    "ST23":  {"st": "23"},     # Hypermucoviscous
    "ST86":  {"st": "86"},     # Hypermucoviscous
    "ST65":  {"st": "65"},     # Hypermucoviscous
}


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

STRING_FILTER_KEYS = {
    "st", "kl", "kt", "ol", "ot",
    "country", "region", "source", "host", "year",
    "amr", "vir", "plasmid", "lineage", "format",
}


def _apply_config(cfg, args):
    for k, v in cfg.items():
        key = k.replace("-", "_")
        if not hasattr(args, key):
            log_error(f"Unknown config key '{k}'")
            sys.exit(1)
        if key in ("any", "crab", "complete_only", "has_st", "has_kaptive"):
            setattr(args, key, bool(v))
        elif key in STRING_FILTER_KEYS:
            if isinstance(v, list):
                v = ",".join(str(x) for x in v)
            setattr(args, key, str(v))
        else:
            setattr(args, key, v)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    if argv and argv[0] in ("init", "setup"):
        sys.exit(cmd_init(argv[1:]))

    parser = argparse.ArgumentParser(
        description="🧬 KLEOS CLI — query Klebsiella pneumoniae genomes from your terminal.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument("--config", "-c", help="JSON config file with query parameters.")
    parser.add_argument(
        "--data-dir", default=None,
        help="Path to KLEOS data directory (default: auto-detect)",
    )
    parser.add_argument("--debug", action="store_true",
                        help="Show row counts after each filter.")
    parser.add_argument(
        "--lineage",
        help="Pre-defined Klebsiella lineage shortcut (ST258, ST11, ST147, "
             "ST307, ST512, ST101, ST383, ST17, ST15, ST395, ST23, ST86, ST65)",
    )
    parser.add_argument("--quiet", "-q", action="store_true",
                        help="Suppress banner and footer.")
    parser.add_argument("--examples", action="store_true",
                        help="Print example gallery and exit.")
    parser.add_argument("--about", action="store_true",
                        help="Print author and citation info and exit.")
    parser.add_argument("--list", metavar="FIELD",
                        help="List unique values for a field and exit.")
    parser.add_argument("--version", action="version", version=_version_str())

    grp_type = parser.add_argument_group("Typing filters")
    grp_type.add_argument("--st", help="Oxford MLST sequence type (e.g., 258)")
    grp_type.add_argument("--kl", help="Kaptive K locus (e.g., KL64, KL2)")
    grp_type.add_argument("--kt", help='Kaptive K type (e.g., K64, or "Capsule null")')
    grp_type.add_argument("--ol", help="Kaptive O locus (e.g., OL2α.1, OL13)")
    grp_type.add_argument("--ot", help="Kaptive O type (e.g., O1α,2α, O13)")

    grp_meta = parser.add_argument_group("Epidemiological metadata")
    grp_meta.add_argument("--country", help="Country of origin")
    grp_meta.add_argument("--region", help="Region or continent")
    grp_meta.add_argument("--source", help="Isolation source (e.g., blood, urine)")
    grp_meta.add_argument("--host", help="Host species")
    grp_meta.add_argument("--year", help="Collection year or range (e.g., 2019, 2015-2023)")

    grp_gene = parser.add_argument_group("Gene content")
    grp_gene.add_argument("--amr", help="AMR gene(s), comma-separated (e.g., blaKPC-2)")
    grp_gene.add_argument("--vir", help="VFDB virulence gene(s), comma-separated")
    grp_gene.add_argument("--plasmid", help="Plasmid replicon(s), comma-separated")
    grp_gene.add_argument("--any", action="store_true",
                          help="Match ANY of the given genes (default: ALL)")
    grp_gene.add_argument("--crab", action="store_true",
                          help="Carbapenemase-producing: blaKPC/NDM/VIM/IMP/OXA-48-like")

    grp_qc = parser.add_argument_group("Quality filters")
    grp_qc.add_argument("--complete-only", action="store_true",
                        help="Only Complete Genome assemblies")
    grp_qc.add_argument("--min-completeness", type=float,
                        help="Minimum CheckM completeness")
    grp_qc.add_argument("--max-contamination", type=float,
                        help="Maximum CheckM contamination")
    grp_qc.add_argument("--min-busco", type=float,
                        help="Minimum BUSCO complete percentage")
    grp_qc.add_argument("--has-st", action="store_true",
                        help="Only genomes with an Oxford ST assigned")
    grp_qc.add_argument("--has-kaptive", action="store_true",
                        help="Only genomes with a Kaptive result")

    grp_bool = parser.add_argument_group(
        "Boolean logic",
        "Comma means OR within a flag. --not-<field> excludes any listed value."
    )
    for _bf in (
        "st", "kl", "kt", "ol", "ot",
        "country", "region", "source", "host", "year",
        "amr", "vir", "plasmid",
    ):
        grp_bool.add_argument(
            "--not-" + _bf.replace("_", "-"),
            dest="not_" + _bf, default=None,
            help=f"Exclude genomes whose --{_bf.replace('_', '-')} matches",
        )
    grp_bool.add_argument("--not-crab", dest="not_crab", action="store_true",
                          help="Exclude carbapenemase-producing genomes")

    grp_out = parser.add_argument_group("Output options")
    grp_out.add_argument(
        "--format", "-f", default="accession",
        help="Output format(s), comma-separated: accession, tsv, csv, json, "
             "biosample, bioproject. Default: accession.",
    )
    grp_out.add_argument("--output", "-o", default="stdout",
                         help="Output base path (extension added per format)")
    grp_out.add_argument("--count", action="store_true",
                         help="Only print the number of matching genomes")

    args = parser.parse_args(argv)

    if args.examples:
        print_banner(quiet=args.quiet)
        print(EXAMPLES_GALLERY)
        print_footer(args.quiet, count_mode=True)
        sys.exit(0)

    if args.about:
        print_banner(quiet=args.quiet)
        print(ABOUT_TEXT)
        print_footer(args.quiet, count_mode=True)
        sys.exit(0)

    if args.config:
        cp = Path(args.config)
        if not cp.exists():
            log_error(f"Config file {cp} not found.")
            sys.exit(1)
        with open(cp) as f:
            cfg = json.load(f)
        log_info(f"Loaded config from {cp}")
        _apply_config(cfg, args)

    formats = [f.strip().lower() for f in str(args.format).split(",") if f.strip()]
    for f in formats:
        if f not in VALID_FORMATS:
            log_error(f"Unknown format '{f}'. Valid: {', '.join(sorted(VALID_FORMATS))}")
            sys.exit(1)
    if not formats:
        formats = ["accession"]

    data_dir = find_data_dir(args.data_dir)
    if data_dir is None:
        log_error("KLEOS data not found.")
        print("    Searched:", file=sys.stderr)
        for c in _get_candidates(args.data_dir):
            print(f"      • {c}", file=sys.stderr)
        print("", file=sys.stderr)
        print("    Fix one of these ways:", file=sys.stderr)
        print(f"      {C.CYAN}export KLEOS_DATA_DIR=/path/to/data{C.RESET}",
              file=sys.stderr)
        print(f"      {C.CYAN}kleos init{C.RESET}", file=sys.stderr)
        print(f"      {C.CYAN}pip install --force-reinstall kleos-cli{C.RESET}",
              file=sys.stderr)
        sys.exit(1)

    if args.list:
        sys.exit(cmd_list(args.list, data_dir))

    if args.lineage:
        key = args.lineage.upper().replace("-", " ").strip()
        sig = None
        for k, v in LINEAGE_SIGNATURES.items():
            if k.upper().replace("-", " ") == key:
                sig = v
                break
        if sig is None:
            log_error(f"Unknown lineage '{args.lineage}'.")
            print(f"    Available: {', '.join(LINEAGE_SIGNATURES)}",
                  file=sys.stderr)
            sys.exit(1)
        log_info(f"Applying lineage signature: {args.lineage}")
        if not args.st and "st" in sig:
            args.st = sig["st"]
        if not args.kl and "kl" in sig:
            args.kl = sig["kl"]
        if not args.kt and "kt" in sig:
            args.kt = sig["kt"]

    has_filter = any([
        args.st, args.kl, args.kt, args.ol, args.ot,
        args.country, args.region, args.source, args.host, args.year,
        args.amr, args.vir, args.plasmid, args.crab,
        args.complete_only, args.min_completeness, args.max_contamination,
        args.min_busco, args.has_st, args.has_kaptive,
        any(getattr(args, "not_" + f) for f in (
            "st", "kl", "kt", "ol", "ot",
            "country", "region", "source", "host", "year",
            "amr", "vir", "plasmid",
        )),
        args.not_crab,
    ])

    if not has_filter and not args.count and args.output == "stdout":
        print_banner(quiet=args.quiet)
        print(parser.format_help())
        print(f"\n{C.YELLOW}💡  Add a filter, e.g.:{C.RESET}", file=sys.stderr)
        print(f"      {C.CYAN}kleos --st 258 --count{C.RESET}", file=sys.stderr)
        print(f"      {C.CYAN}kleos --kl KL64 --count{C.RESET}", file=sys.stderr)
        print(f"\n   {C.CYAN}kleos --examples{C.RESET} for a full gallery.\n",
              file=sys.stderr)
        sys.exit(0)

    if not args.quiet and _supports_color(sys.stderr):
        print_banner(quiet=False)

    log_loading("Loading KLEOS master table...")
    df = load_master(data_dir)
    debug_step("Initial load", df, args.debug)

    # Typing + metadata positive filters
    for _f in ("st", "kl", "kt", "ol", "ot",
               "country", "region", "source", "host", "year"):
        _val = getattr(args, _f)
        if _val:
            df = apply_or(df, _f, _val, debug=args.debug)

    # Gene filters
    if args.crab:
        df = filter_crab(df, data_dir, debug=args.debug)
    if args.amr:
        df = filter_amr(df, data_dir, args.amr, match_all=not args.any,
                        debug=args.debug)
    if args.vir:
        df = filter_vir(df, data_dir, args.vir, match_all=not args.any,
                        debug=args.debug)
    if args.plasmid:
        df = filter_plasmid(df, data_dir, args.plasmid,
                            match_all=not args.any, debug=args.debug)

    # Quality filters
    if args.complete_only:
        df = filter_complete(df, args.debug)
    if args.min_completeness:
        df = filter_min_completeness(df, args.min_completeness, args.debug)
    if args.max_contamination:
        df = filter_max_contamination(df, args.max_contamination, args.debug)
    if args.min_busco:
        df = filter_min_busco(df, args.min_busco, args.debug)
    if args.has_st:
        df = filter_has_st(df, args.debug)
    if args.has_kaptive:
        df = filter_has_kaptive(df, args.debug)

    # NOT filters
    for _f in ("st", "kl", "kt", "ol", "ot",
               "country", "region", "source", "host", "year",
               "amr", "vir", "plasmid"):
        _val = getattr(args, "not_" + _f, None)
        if _val:
            df = apply_not(df, _f, _val, data_dir, debug=args.debug)
    if args.not_crab:
        df = apply_not(df, "crab", "", data_dir, debug=args.debug)

    if args.count:
        print(f"{len(df):,}", flush=True)
        print_footer(args.quiet, count_mode=True)
        sys.exit(0)

    if len(df) == 0:
        log_zero()
        print_footer(args.quiet, count_mode=True)
        sys.exit(0)

    log_found(len(df))

    if args.output == "stdout" and len(formats) > 1:
        log_error("Please specify --output (-o) when requesting multiple formats.")
        sys.exit(1)

    if args.output == "stdout":
        print(serialize(df, formats[0]))
        if not args.quiet:
            print(
                f"{C.GRAY}    (streamed {len(df):,} rows to stdout · "
                f"{formats[0]}){C.RESET}",
                file=sys.stderr,
            )
    else:
        paths = resolve_output_paths(args.output, formats)
        for fmt, path in paths.items():
            content = serialize(df, fmt)
            if fmt in ("biosample", "bioproject") and not content.strip():
                log_warn(f"Skipping '{path}' — 0 {fmt} accessions")
                continue
            count = len(df) if fmt not in ("biosample", "bioproject") else len(
                content.strip().split("\n")
            )
            path.write_text(content)
            log_write(path, count, fmt)

    print_footer(args.quiet, count_mode=False)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)
    except KeyboardInterrupt:
        print(f"\n{C.YELLOW}⚠️   Interrupted.{C.RESET}", file=sys.stderr)
        sys.exit(130)
