# KLEOS-CLI

**Command-line access to the KLEOS *Klebsiella pneumoniae* genomic surveillance database.**

[![PyPI](https://img.shields.io/pypi/v/kleos-cli.svg)](https://pypi.org/project/kleos-cli/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/kleos-cli.svg)](https://pypi.org/project/kleos-cli/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/kleos-cli?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads)](https://pepy.tech/projects/kleos-cli)
[![Docker Hub](https://img.shields.io/docker/v/bbeckleyhub/kleos-cli?label=Docker%20Hub&logo=docker)](https://hub.docker.com/r/bbeckleyhub/kleos-cli)
[![Docker Pulls](https://img.shields.io/docker/pulls/bbeckleyhub/kleos-cli?label=docker%20pulls&logo=docker)](https://hub.docker.com/r/bbeckleyhub/kleos-cli)
[![Docker Image Size](https://img.shields.io/docker/image-size/bbeckleyhub/kleos-cli/latest?label=image%20size&logo=docker)](https://hub.docker.com/r/bbeckleyhub/kleos-cli)
[![Data release](https://img.shields.io/badge/data%20release-v1.0.0-blue)](https://github.com/bbeckley-hub/argus-data/releases/tag/kleos-data-v1.0.0)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

KLEOS-CLI queries a master table of **136,069 *Klebsiella pneumoniae* assemblies** with **49 fields** per genome: Oxford MLST sequence types, Kaptive K-locus (KL) and O-locus (OL) typing, geographic and epidemiological metadata (country, region, source, host, year), assembly quality (BUSCO, CheckM, contig N50, GC content), plus **AMR, VFDB, and plasmid gene annotations** joined by accession at query time. It exports accession, BioSample, and BioProject identifiers for direct integration with NCBI `datasets`.

KLEOS is part of the **ARGUS** initiative for ESKAPE pathogen surveillance, alongside [SAURUS-CLI](https://github.com/bbeckley-hub/saurus-cli) (*S. aureus*), [ECLIPSE-CLI](https://github.com/bbeckley-hub/eclipse-cli) (*E. coli*), [PSEUDA-CLI](https://github.com/bbeckley-hub/pseuda-cli) (*P. aeruginosa*), and [ABYSS-CLI](https://github.com/bbeckley-hub/abyss-db-cli) (*A. baumannii*).

The dataset ships bundled inside every distribution (**data release v1.0.0; 11 gzipped files, 4.8 MB, no plain TSV**). After installation, queries run locally with no downloads, no API keys, and no network access.

---

## Two ways to access KLEOS

| Resource | Package | When to use |
|---|---|---|
| [argus-db.org/kleos/](https://argus-db.org/kleos/) | Web interface | Interactive exploration, one-off queries, verifying a clone |
| **KLEOS-CLI** (this package) | `pip install kleos-cli` | Repeated queries, scripted pipelines, offline work, pinned data versions |

Both read the same data and return the same numbers. Pick the tool that matches your workflow.

---

## What's in v0.1.0

- **The full KLEOS dataset bundled** — 136,069 assemblies, 49 columns, gz-compressed, shipped in the wheel
- **Oxford MLST** — 27,694 genomes with an assigned Oxford ST across 1,640 unique STs (`gapA-infB-mdh-pgi-phoE-rpoB-tonB`)
- **Kaptive typing** — 162 K loci (KL) and 18 O loci (OL), with K/O type and coverage
- **Gene annotations joined at query time** — AMR (CARD + MEGARES), VFDB, and PlasmidFinder; the master stays lean and gene tables stay independent
- **Boolean query layer** — comma = OR within a flag, AND across flags, plus a `--not-*` exclusion twin for every filter field
- **Lineage shortcuts** — 13 pre-defined *K. pneumoniae* clone signatures (ST258, ST11, ST147, ST307, ST512, ST101, ST383, ST17, ST15, ST395, ST23, ST86, ST65)
- **`--crab` acquired-carbapenemase filter** — KPC, NDM, VIM, IMP, OXA-48-like; searches the AMR table once and matches with a compiled regex
- **`--kt "Capsule null"`** — first-class filter for Kaptive's non-expressed K-locus state
- **`kleos init`** — installs or refreshes the data bundle from [argus-data](https://github.com/bbeckley-hub/argus-data) releases, SHA256-verified, with offline `-f/--from-file` installs
- **All-gzipped release** — 11 gzipped files, deterministic zip, so re-running the packager yields the same sha256

---

## Installation

### pip

```bash
pip install kleos-cli
```

### uv (fastest)

```bash
uv tool install kleos-cli
```

### pipx (isolated environment)

```bash
pipx install kleos-cli
```

### Docker

```bash
docker pull bbeckleyhub/kleos-cli:0.1.0
docker run --rm bbeckleyhub/kleos-cli:0.1.0 --st 258 --count
```

Verify:

```bash
kleos --version
# KLEOS-CLI v0.1.0 — University of Ghana Medical School, Accra, Ghana
#  Data version: 1.0.0  (/home/user/.local/share/kleos)

kleos --st 258 --count
# Expected: 3,697
```

---

## Quick Start

The most common workflow is **filter → export → download**:

```bash
# 1. Filter
kleos --st 258 --crab --country China --count

# 2. Export accessions
kleos --st 258 --crab --country China -o st258_crab_china.txt

# 3. Download assemblies from NCBI
datasets download genome accession --inputfile st258_crab_china.txt --filename st258_crab_china.zip
```

BioSample and BioProject lists for the same selection come out with one flag:

```bash
kleos --st 258 --crab --country China \
      --format biosample,bioproject -o st258_crab_china
# writes st258_crab_china_biosamples.txt and st258_crab_china_bioprojects.txt
```

---

## Core Usage

### Typing flags

| Flag | Description | Example |
|---|---|---|
| `--st` | Oxford MLST sequence type | `--st 258` or `--st ST258` |
| `--kl` | Kaptive K locus | `--kl KL64` or `--kl 64` |
| `--kt` | Kaptive K type | `--kt K64` or `--kt "Capsule null"` |
| `--ol` | Kaptive O locus | `--ol OL2α.1` or `--ol 2α.1` |
| `--ot` | Kaptive O type | `--ot "O1α,2α"` or `--ot O13` |
| `--has-st` | Only genomes with an Oxford ST assigned | `--has-st` |
| `--has-kaptive` | Only genomes with a Kaptive result | `--has-kaptive` |

ST, KL, KT, OL, and OT values accept prefix and case variants. `--kl 64` resolves to `KL64`; `--kt 64` resolves to `K64`; `--ol 2α.1` resolves to `OL2α.1`. Combining typing flags is **AND**: `--st 258 --kl KL64` is the Klebsiella combo query.

### Epidemiological metadata

| Flag | Description | Example |
|---|---|---|
| `--country` | Country of origin (searches `country` and `country_raw`) | `--country China` |
| `--region` | Region or continent | `--region Europe` |
| `--source` | Isolation source | `--source blood` |
| `--host` | Host species | `--host "Homo sapiens"` |
| `--year` | Collection year or range | `--year 2019` or `--year 2015-2023` |

### Gene content

| Flag | Description | Example |
|---|---|---|
| `--amr` | AMR gene(s), comma-separated | `--amr blaKPC-2` |
| `--vir` | VFDB virulence gene(s), comma-separated | `--vir entB` |
| `--plasmid` | Plasmid replicon(s), comma-separated | `--plasmid IncFIB` |
| `--any` | Match ANY of the given genes (default is ALL) | `--amr blaKPC,blaNDM --any` |
| `--crab` | Carbapenemase-producing: carries any acquired carbapenemase (KPC, NDM, VIM, IMP, OXA-48-like) | `--crab` |

Gene names are matched on anchored, punctuation-insensitive base names: `blaKPC-2` matches numbered alleles, `fimA` matches `fimA_1`, `IncFIB` matches `IncFIB(K)`, `IncFIB(pQil)`, etc. An unknown gene is fatal (exit code 1) in both ALL and `--any` modes, with the valid-name catalogue printed for you.

**Scope note on gene annotation coverage:** the gene tables ship alongside the master but cover a **subset** of the collection. On genomes without annotation, a gene is **unknown**, not confirmed absent. Exact per-module denominators are visible in the corresponding `*_gene_freq.tsv.gz` tables.

### Quality filters

| Flag | Description |
|---|---|
| `--complete-only` | Only Complete Genome assemblies |
| `--min-completeness N` | Minimum CheckM completeness (genomes without CheckM are excluded) |
| `--max-contamination N` | Maximum CheckM contamination (genomes without CheckM are excluded) |
| `--min-busco N` | Minimum BUSCO complete percentage |

### Boolean logic

Filters combine with **AND**. A comma inside one flag means **OR**:

```bash
kleos --st 258,ST11 --count      # ST258 or ST11
```

Every filter has a `--not-` twin that drops genomes matching ANY listed value:

```bash
kleos --st 258 --not-amr blaNDM --count
kleos --crab --not-country China --count
kleos --not-st 258 --count
```

### Output formats

| Format | Extension | Feeds into |
|---|---|---|
| `accession` | `.txt` | NCBI `datasets download genome accession` |
| `biosample` | `_biosamples.txt` | Metadata lookups, `fastq-dl --group-by-sample` |
| `bioproject` | `_bioprojects.txt` | Study-level bulk downloads |
| `tsv` | `.tsv` | Excel, R, pandas |
| `csv` | `.csv` | Collaborators, spreadsheets |
| `json` | `.json` | Web apps, `jq`, archival |

Request multiple formats in one command:

```bash
kleos --st 258 --format tsv,accession,biosample -o st258
# writes st258.tsv, st258.txt, st258_biosamples.txt
```

### Output options

| Flag | Description | Default |
|---|---|---|
| `--count` | Print only the number of matching genomes | Off |
| `--format`, `-f` | Output format(s), comma-separated | `accession` |
| `--output`, `-o` | Output base path (extension added per format) | `stdout` |
| `--quiet`, `-q` | Suppress banner and footer (useful for scripts) | Off |
| `--debug` | Show row counts after each filter | Off |

---

### Lineage signatures

Use `--lineage` to apply a curated clone shortcut in one flag.

| Lineage | Signature | Notes |
|---|---|---|
| `ST258` | `--st 258` | Pandemic KPC clone |
| `ST11` | `--st 11` | Asian KPC / OXA-232 |
| `ST147` | `--st 147` | NDM / OXA-48, high virulence |
| `ST307` | `--st 307` | Globally emerging MDR |
| `ST512` | `--st 512` | KPC Italy |
| `ST101` | `--st 101` | NDM / OXA-48 |
| `ST383` | `--st 383` | Emerging |
| `ST17` | `--st 17` | Hypermucoviscous |
| `ST15` | `--st 15` | Global ESBL |
| `ST395` | `--st 395` | Emerging |
| `ST23` | `--st 23` | Hypermucoviscous |
| `ST86` | `--st 86` | Hypermucoviscous |
| `ST65` | `--st 65` | Hypermucoviscous |

A signature is a **convenience shortcut, not a validated assignment**: `--lineage ST258` is equivalent to `--st 258`. Any flag passed alongside `--lineage` overrides the signature, so `--lineage ST258 --country China` returns Chinese ST258 genomes.

---

## Kaptive notes — the two Klebsiella-specific gotchas

KLEOS has two typing layers that its sibling CLIs do not:

### K locus (KL) vs K type (K)

- **`--kl KL64`** filters on the **locus** — the genetic region encoding capsule biosynthesis. This is the primary typing marker.
- **`--kt K64`** filters on the **type** — the capsule polysaccharide serotype predicted from that locus. Usually 1:1 with the locus, but with one important exception below.

### "Capsule null"

Kaptive returns `Capsule null` in `kl_type` when the KL locus is present but the capsule biosynthesis gene is non-functional (frameshift, truncation, etc.). This is a **real biological state** — the locus can be typed, but the bacterium does not express a capsule.

`--kt "Capsule null"` matches exactly. `--kl KL64` matches the locus regardless of K type. Both filters work in the same query:

```bash
# All KL64-locus genomes (includes capsule-expressing and capsule-null)
kleos --kl KL64 --count

# Just the capsule-null subset of KL64
kleos --kl KL64 --kt "Capsule null" --count

# All capsule-null genomes across the entire dataset
kleos --kt "Capsule null" --count    # 1,627
```

### Greek-letter O-types

Klebsiella O antigens use Greek letters in their loci and types:

```bash
kleos --ol OL2α.1 --count
kleos --ol OL3γ --count
kleos --ot "O1α,2α" --count
kleos --ot "O2β" --count
```

The `--ol` / `--ot` normalisers accept values with or without the `OL` / `O` prefix — `--ol 2α.1` and `--ol OL2α.1` are equivalent. Shell-quote any value containing a comma: `--ot "O1α,2α"`.

---

## Updating the data

The CLI and the data are versioned independently. The wheel bundles a snapshot at build time; `kleos init` upgrades the data without touching the code. Data releases live at [argus-data](https://github.com/bbeckley-hub/argus-data) under the tag prefix `kleos-data-` (currently `kleos-data-v1.0.0`).

```bash
# Install the latest data release
kleos init

# Pin a specific data version for reproducibility
kleos init -v 1.0.0

# Install from a local zip (offline, air-gapped HPC) — requires the .sha256 sidecar
kleos init -f kleos-data.zip

# Explicitly install unverified (not recommended); a checksum mismatch is always fatal
kleos init -f kleos-data.zip --allow-unverified

# Install to a custom location / force overwrite
kleos init -o /shared/kleos_data
kleos init --force
```

`kleos init` verifies the SHA256 checksum of every download and writes a `DATA_VERSION.gz` marker; `kleos --version` reports the active data release.

### Where the data lives

The CLI searches the following locations in priority order (highest wins):

| Priority | Location | Use case |
|---|---|---|
| 1 | `--data-dir <path>` | Per-command override |
| 2 | `$KLEOS_DATA_DIR` | Docker volumes, HPC scratch, shared cluster installs |
| 3 | `$XDG_DATA_HOME/kleos` (default `~/.local/share/kleos`) | Standard user install |
| 4 | `~/.kleos/data` | Default user install (created by `kleos init`) |
| 5 | `./data` | Development checkouts |
| 6 | `sys.prefix/share/kleos/data` | Bundled inside pip install |

---

## Reproducible queries with config files

Save your query as a JSON file and share it with collaborators:

```json
{
  "st": "258",
  "crab": true,
  "country": "China",
  "format": "tsv,accession",
  "output": "st258_crab_china"
}
```

Run it with `kleos --config st258_crab_china.json`. Any command-line flag overrides the corresponding config value, so you can reuse a config with a one-off change (`kleos --config st258_crab_china.json --country Japan`). Unknown config keys are fatal rather than silently ignored.

---

## Examples Gallery

### The dominant KPC clone

```bash
kleos --st 258 --count                     # 3,697
kleos --st 258 --crab --count
kleos --lineage ST258 --country China --count
kleos --st 258 -o st258.txt
```

### The Asian KPC / OXA-232 clone

```bash
kleos --st 11 --count                      # 4,387
kleos --st 11 --crab --count
kleos --st 11 --not-amr blaNDM --count
```

### Kaptive typing

```bash
kleos --kl KL64 --count
kleos --kl KL2 --count
kleos --kt K64 --count
kleos --kt "Capsule null" --count          # 1,627
kleos --ol OL2α.1 --count
kleos --ot "O1α,2α" --count
```

### Carbapenem resistance

```bash
kleos --crab --count
kleos --amr blaKPC-2 --count
kleos --amr blaKPC,blaNDM --any --count
kleos --amr blaOXA-48 --count
```

### Geography and source

```bash
kleos --country China --count
kleos --host "Homo sapiens" --count        # 116,589
kleos --region Europe --source blood --count
kleos --list country
```

### Quality filters

```bash
kleos --complete-only --count
kleos --min-completeness 95 --count
kleos --min-busco 95 --count
kleos --complete-only --max-contamination 2 --count
```

### Debugging a query that returns zero

```bash
kleos --st 258 --kl KL999 --debug --count
```

The `--debug` output prints the row count after each filter, so you can see exactly where a query collapsed.

Run `kleos --examples` for the full gallery inside your terminal.

---

## Docker usage

The Docker image bundles the full dataset and the NCBI `datasets` CLI.

```bash
# Pull
docker pull bbeckleyhub/kleos-cli:0.1.0

# Count genomes (zero setup, uses bundled data)
docker run --rm bbeckleyhub/kleos-cli:0.1.0 --st 258 --count
# Expected: 3,697

# Export to host directory
docker run --rm -v "$PWD:/work" bbeckleyhub/kleos-cli:0.1.0 \
    --st 258 --crab -o /work/st258_crab

# Version check
docker run --rm bbeckleyhub/kleos-cli:0.1.0 --version
# Data version: 1.0.0  (/usr/local/share/kleos/data)
```

### Persistent data with a volume

```bash
# First run: entrypoint seeds /data from bundled dataset
docker run --rm -v kleos_data:/data bbeckleyhub/kleos-cli:0.1.0 --st 258 --count

# Update the data in the same volume
docker run --rm -v kleos_data:/data bbeckleyhub/kleos-cli:0.1.0 init --force

# Subsequent runs use the updated data
docker run --rm -v kleos_data:/data bbeckleyhub/kleos-cli:0.1.0 --version
```

The entrypoint automatically sets `KLEOS_DATA_DIR=/data` when a volume is mounted, so all queries and updates use the persistent location.

---

## HPC Deployment

For shared cluster installs:

```bash
# Admin: install to shared scratch (once)
mkdir -p /scratch/kleos
KLEOS_DATA_DIR=/scratch/kleos kleos init
chmod -R a+r /scratch/kleos

# Users: point at the shared copy
export KLEOS_DATA_DIR=/scratch/kleos
kleos --st 258 --count
```

Zero duplication. If the admin updates the shared copy with `kleos init --force`, all users pick up the change on the next query.

---

## Data Requirements (Development)

For development, the CLI reads from `./data/` when present. Distributed packages bundle the data under `share/kleos/data/`. The v1.0.0 data bundle is published in the [argus-data](https://github.com/bbeckley-hub/argus-data) repository and contains **11 gzipped files**; raw TSV inputs are excluded from published distributions.

```
data/
├── DATA_VERSION.gz                     # Release tag (1.0.0)
├── capsule/
│   └── kaptive_all.tsv.gz              # Kaptive KL and OL typing (30,072 accessions)
├── gene_annotations/
│   ├── amr_all.tsv.gz                  # CARD + MEGARES AMR hits
│   ├── amr_gene_freq.tsv.gz
│   ├── plasmid_all.tsv.gz              # PlasmidFinder replicon hits
│   ├── plasmid_gene_freq.tsv.gz
│   ├── vfdb_all.tsv.gz                 # VFDB virulence gene hits
│   └── vfdb_gene_freq.tsv.gz
├── master/
│   └── kleos_master.tsv.gz             # 136,069 assemblies × 49 columns
├── metadata/
│   └── kleos_metadata.tsv.gz           # NCBI Assembly metadata
└── mlst/
    └── mlst_all.tsv.gz                 # Oxford MLST (30,072 accessions)
```

Gene annotation tables are **not merged into the master** — they are joined by accession at query time so the master stays lean and each gene table can be updated independently.

To regenerate the master TSV from individual modules:

```bash
python scripts/build_master_tsv.py
```

---

## Built-in Commands

| Command | Purpose |
|---|---|
| `kleos --examples` | Full gallery of example queries |
| `kleos --about` | Author, affiliation, citations, and links |
| `kleos --version` | CLI version and data version |
| `kleos --help` | Full flag reference |
| `kleos --list FIELD` | List unique values for any filter field |
| `kleos init` | Install or refresh the data bundle |
| `kleos init --help` | Options for data installation |

---

## Data at a glance

| Metric | Value |
|---|---:|
| Total assemblies | 136,069 |
| With Oxford ST assigned | 27,694 |
| MLST-typed in source | 30,072 |
| Kaptive-typed | 30,072 |
| Unique Oxford STs | 1,640 |
| Unique KL loci | 162 |
| Unique OL loci | 18 |
| Capsule null (K-locus typed, K antigen not expressed) | 1,627 |
| Homo sapiens host | 116,589 |
| Top STs (ST11, ST258, ST307, ST147) | 4,387 · 3,697 · 1,450 · 1,436 |

---

## Citation

If you use KLEOS-CLI or the KLEOS dataset in your research, please cite the ARGUS initiative (manuscripts in preparation) and the data release:

> Beckley B. *KLEOS: Klebsiella pneumoniae genomic surveillance data bundle* (v1.0.0) [Data set]. ARGUS initiative, University of Ghana Medical School. https://github.com/bbeckley-hub/argus-data/releases/tag/kleos-data-v1.0.0

Sibling pipelines for the same surveillance programme:

- **ARGUS-CLI** — unified orchestrator: https://github.com/bbeckley-hub/argus-cli
- **SAURUS-CLI** (*S. aureus*): https://github.com/bbeckley-hub/saurus-cli
- **ECLIPSE-CLI** (*E. coli*): https://github.com/bbeckley-hub/eclipse-cli
- **PSEUDA-CLI** (*P. aeruginosa*): https://github.com/bbeckley-hub/pseuda-cli
- **ABYSS-CLI** (*A. baumannii*): https://github.com/bbeckley-hub/abyss-db-cli

---

## Part of ARGUS

KLEOS-CLI is part of the ARGUS initiative, a family of open genomic surveillance tools covering the WHO priority ESKAPE pathogens.

- ARGUS umbrella: https://argus-db.org/
- KLEOS web resource: https://argus-db.org/kleos/
- Data releases: https://github.com/bbeckley-hub/argus-data (tag prefix `kleos-data-`)

---

## Contributing

Bug reports and feature requests: https://github.com/bbeckley-hub/kleos-cli/issues

---

## License

MIT License. See [LICENSE](LICENSE) for details.

---

**Author:** Brown Beckley, University of Ghana Medical School, Accra, Ghana. ORCID [0009-0005-5414-1305](https://orcid.org/0009-0005-5414-1305).
