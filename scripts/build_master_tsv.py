#!/usr/bin/env python3
"""
build_master_tsv.py — Generate a unified master TSV for the KLEOS CLI.

Merges Oxford MLST, Kaptive (KL + OL typing), and NCBI Assembly metadata
into a single per-accession master table.

Gene annotations (data/gene_annotations/: AMR, VFDB, plasmid) are
INTENTIONALLY EXCLUDED. They stay in their own per-module files and are
joined onto the master at query time by accession, exactly like the
ECLIPSE builder does.

Inputs (all under data/):
  mlst/mlst_all.tsv             Oxford MLST: st, mlst_status, identity,
                                coverage, allele_profile
  capsule/kaptive_all.tsv       Kaptive KL/OL typing: locus, type,
                                confidence, identity, coverage
  metadata/kleos_metadata.tsv   NCBI Assembly metadata

Output:
  master/kleos_master.tsv.gz    per-accession unified view

Author: Brown Beckley <brownbeckley94@gmail.com>
"""

import pandas as pd
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUT_FILE = DATA_DIR / "master" / "kleos_master.tsv.gz"


def resolve(p):
    """Return p if it exists, else p + '.gz'. Prefer uncompressed when both exist."""
    p = Path(p)
    if p.exists():
        return p
    gz = p.with_suffix(p.suffix + ".gz")
    if gz.exists():
        return gz
    raise FileNotFoundError(
        f"Data file not found: {p}\n"
        f"  Also tried: {gz}\n"
        f"  Expected bundled data in: {DATA_DIR}"
    )


def read_tsv(path, **kwargs):
    """Read a TSV, transparently handling .tsv and .tsv.gz."""
    path = resolve(path)
    if path.suffix == ".gz":
        return pd.read_csv(path, sep="\t", dtype=str, compression="gzip", **kwargs)
    return pd.read_csv(path, sep="\t", dtype=str, **kwargs)


def clean_acc(df, col="accession"):
    """Normalize accession identifiers so all sources join cleanly.

    1. Strip FASTA-like extensions (.fna, .fasta, .fa).
    2. Convert RefSeq GCF_* -> GenBank GCA_* so the metadata table
       (GCF_*) joins against the typing tools (GCA_*). The numeric part
       is shared between the two databases for the same assembly.
    """
    if col in df.columns:
        df[col] = (
            df[col]
            .astype(str)
            .str.strip()
            .str.replace(r"\.(fna|fasta|fa)$", "", regex=True)
            .str.replace(r"^GCF_", "GCA_", regex=True)
        )
    return df


def dedup_source(df, name):
    """Deduplicate a typing source on accession, reporting dropped rows."""
    n_before = len(df)
    df = df.drop_duplicates(subset="accession", keep="first")
    n_dropped = n_before - len(df)
    if n_dropped:
        print(f"   {name} dedup: {n_before:,} -> {len(df):,} rows "
              f"({n_dropped:,} duplicate accessions dropped)")
    else:
        print(f"   {name} dedup: {n_before:,} rows (no duplicates)")
    return df


def main():
    print("=" * 72)
    print("KLEOS MASTER BUILDER — Oxford MLST + Kaptive KL/OL + metadata")
    print("=" * 72)

    # ------------------------------------------------------------------
    # 1. MLST (Oxford scheme — gapA-infB-mdh-pgi-phoE-rpoB-tonB)
    # ------------------------------------------------------------------
    df_mlst = read_tsv(DATA_DIR / "mlst" / "mlst_all.tsv")
    df_mlst = clean_acc(df_mlst)
    df_mlst = dedup_source(df_mlst, "MLST")

    mlst_keep = ["accession", "st", "mlst_status", "identity", "coverage",
                 "allele_profile"]
    df_mlst = df_mlst[[c for c in mlst_keep if c in df_mlst.columns]]
    df_mlst = df_mlst.rename(columns={
        "st":             "mlst_st",
        "mlst_status":    "mlst_status",
        "identity":       "mlst_identity",
        "coverage":       "mlst_coverage",
        "allele_profile": "mlst_allele_profile",
    })

    # ------------------------------------------------------------------
    # 2. Kaptive (KL + OL typing)
    # ------------------------------------------------------------------
    df_kap = read_tsv(DATA_DIR / "capsule" / "kaptive_all.tsv")
    df_kap = clean_acc(df_kap)
    df_kap = dedup_source(df_kap, "Kaptive")

    kap_keep = [
        "accession",
        "status",
        "k_locus", "k_type", "k_confidence", "k_identity", "k_coverage",
        "o_locus", "o_type", "o_confidence", "o_identity", "o_coverage",
    ]
    df_kap = df_kap[[c for c in kap_keep if c in df_kap.columns]]
    df_kap = df_kap.rename(columns={
        "status":       "kaptive_status",
        "k_locus":      "kl_locus",
        "k_type":       "kl_type",
        "k_confidence": "kl_confidence",
        "k_identity":   "kl_identity",
        "k_coverage":   "kl_coverage",
        "o_locus":      "ol_locus",
        "o_type":       "ol_type",
        "o_confidence": "ol_confidence",
        "o_identity":   "ol_identity",
        "o_coverage":   "ol_coverage",
    })

    # ------------------------------------------------------------------
    # 3. Metadata (NCBI Assembly)
    # ------------------------------------------------------------------
    df_meta = read_tsv(DATA_DIR / "metadata" / "kleos_metadata.tsv")
    df_meta = clean_acc(df_meta)
    df_meta = dedup_source(df_meta, "Metadata")

    meta_cols = [
        "accession",
        # geographic + epidemiological
        "country", "country_raw", "region",
        "source", "source_raw", "host", "year",
        # sample / study IDs
        "strain", "biosample", "bioproject",
        # assembly attributes
        "assembly_level", "seq_rel_date",
        "organism_name", "organism_taxid",
        # assembly metrics
        "genome_length", "chromosomes", "contigs", "scaffolds",
        "contig_n50", "scaffold_n50", "gc_percent",
        # sequencing
        "sequencing_tech",
        # quality (BUSCO + CheckM)
        "busco_complete", "busco_fragmented", "busco_missing",
        "busco_lineage",
        "checkm_completeness", "checkm_contamination",
        # provenance
        "refseq_category", "wgs_accession",
        "paired_accession", "manifest_source",
    ]
    df_meta = df_meta[[c for c in meta_cols if c in df_meta.columns]]

    # ------------------------------------------------------------------
    # Merge (outer — every source accessions survives)
    # ------------------------------------------------------------------
    print("\nMerging datasets...")
    df = df_mlst
    df = df.merge(df_kap,  on="accession", how="outer")
    df = df.merge(df_meta, on="accession", how="outer")
    df = df.fillna("")

    # Sort accessions for stable output
    df = df.sort_values("accession").reset_index(drop=True)

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------
    print("\nRow coverage per source:")
    for name, sub in [
        ("MLST",     df_mlst),
        ("Kaptive",  df_kap),
        ("Metadata", df_meta),
    ]:
        print(f"  {name:<10s}: {len(sub):>7,} accessions")

    print(f"\nMerged master: {len(df):,} rows, {len(df.columns)} columns")

    # ---- Sanity checks ----
    print("\nSanity checks:")
    n_dupes = df["accession"].duplicated().sum()
    if n_dupes:
        print(f"  ⚠  {n_dupes:,} duplicate accession rows — a source "
              f"still has duplicates!")
    else:
        print(f"  ✓ Master has 0 duplicate accessions ({len(df):,} unique rows)")

    total_mlst = len(df_mlst)
    rows_with_mlst = (df["mlst_st"] != "").sum()
    if total_mlst != rows_with_mlst:
        print(f"  ⚠  MLST row mismatch: master has {rows_with_mlst:,} rows with "
              f"mlst_st but MLST source has {total_mlst:,} accessions")
    else:
        print(f"  ✓ MLST rows match source ({total_mlst:,})")

    total_kap = len(df_kap)
    rows_with_kl = (df["kl_locus"] != "").sum()
    if total_kap != rows_with_kl:
        print(f"  ⚠  Kaptive row mismatch: master has {rows_with_kl:,} rows with "
              f"kl_locus but Kaptive source has {total_kap:,} accessions")
    else:
        print(f"  ✓ Kaptive rows match source ({total_kap:,})")

    if "country" in df.columns:
        mlst_with_meta = ((df["mlst_st"] != "") & (df["country"] != "")).sum()
        print(f"  MLST ∩ metadata: {mlst_with_meta:,} / {total_mlst:,} "
              f"({100 * mlst_with_meta / max(total_mlst, 1):.1f}%)")

    # ---- Kaptive-specific diagnostics ----
    if "kl_type" in df.columns:
        capsule_null = (df["kl_type"].str.lower() == "capsule null").sum()
        unknown_kt = (df["kl_type"].str.lower().isin(["", "unknown", "untypeable"])).sum()
        print(f"  Kaptive: {capsule_null:,} 'Capsule null' (KL assigned but K "
              f"antigen not expressed)")
        print(f"  Kaptive: {unknown_kt:,} untypeable or empty k_type")

    if "kl_locus" in df.columns:
        n_kl_loci = df["kl_locus"].replace("", pd.NA).dropna().nunique()
        print(f"  Kaptive: {n_kl_loci:,} unique KL loci")

    if "ol_locus" in df.columns:
        n_ol_loci = df["ol_locus"].replace("", pd.NA).dropna().nunique()
        print(f"  Kaptive: {n_ol_loci:,} unique OL loci")

    if "mlst_st" in df.columns:
        n_sts = df["mlst_st"].replace("", pd.NA).dropna().nunique()
        print(f"  MLST: {n_sts:,} unique Oxford STs")

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    print(f"\nSaving to {OUT_FILE}...")
    df.to_csv(OUT_FILE, sep="\t", index=False, compression="gzip")

    size_mb = OUT_FILE.stat().st_size / 1_048_576
    print(f"✅ Master TSV created: {len(df):,} rows, {len(df.columns)} columns, "
          f"{size_mb:.1f} MB")
    print("\nColumn preview:")
    print(f"  {', '.join(df.columns)}")


if __name__ == "__main__":
    main()
