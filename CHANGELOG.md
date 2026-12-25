# Changelog

All notable changes to KLEOS-CLI are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Planned

- **Kaptive capsule locus expansion** — additional KL/OL catalogue entries when Kaptive releases new references
- **AMR schema unification** — deduplicate CARD + MEGARES entries that describe the same gene
- **`kleos upgrade`** — self-update for the CLI and bundled data
- **`kleos uninstall`** — clean removal
- **Cross-species query** — delegated to `argus-db-cli` (the ARGUS orchestrator)
- **Bioconda publication** — submit `kleos-cli` recipe
- **Docker image** — `bbeckleyhub/kleos-cli:0.1.0` published to Docker Hub

---

## [0.1.0] — 2026-12-25

*Initial public release.*

### Added

#### Master table

- Unified **136,069-row × 49-column** master table combining three sources:
  - **Oxford MLST** (7-gene scheme: gapA-infB-mdh-pgi-phoE-rpoB-tonB) — 30,072 accessions
  - **Kaptive KL + OL typing** — 30,072 accessions across 162 K loci and 18 O loci
  - **NCBI Assembly metadata** — 136,063 accessions with country, region, source, host, year, assembly stats, CheckM, BUSCO
- Verified 0 duplicate accessions after the outer merge
- GCF_ → GCA_ accession normalization so RefSeq metadata joins against GenBank-keyed typing files

#### Commands

- `kleos --st ST` — Oxford MLST sequence type (e.g. `--st 258`)
- `kleos --kl KL` — Kaptive K locus (e.g. `--kl KL64`, `--kl 64`)
- `kleos --kt KT` — Kaptive K type (e.g. `--kt K64`, `--kt "Capsule null"`)
- `kleos --ol OL` — Kaptive O locus (e.g. `--ol OL2α.1`, `--ol 2α.1`)
- `kleos --ot OT` — Kaptive O type (e.g. `--ot "O1α,2α"`)
- `kleos --country`, `--region`, `--source`, `--host`, `--year` — metadata filters
- `kleos --amr`, `--vir`, `--plasmid` — gene filters joined at query time from `gene_annotations/`
- `kleos --crab` — acquired-carbapenemase filter (KPC, NDM, VIM, IMP, OXA-48-like)
- `kleos --any` — match ANY of the given genes (default: ALL)
- `kleos --complete-only`, `--min-completeness`, `--max-contamination`, `--min-busco` — quality filters
- `kleos --has-st`, `--has-kaptive` — presence filters for typing results
- `kleos --not-<field>` — boolean exclusion twin for every filter field
- `kleos --count` — print count only and exit
- `kleos --format FORMAT` — 6 output formats: accession, tsv, csv, json, biosample, bioproject
- `kleos -o PATH` — output base path (extension added per format)
- `kleos --quiet`, `-q` — suppress banner and footer
- `kleos --debug` — show row counts after each filter
- `kleos --examples` — full example gallery
- `kleos --about` — author, affiliation, links
- `kleos --list FIELD` — list unique values for a field and exit
- `kleos --version` — CLI version and data version
- `kleos --config FILE` — reproducible JSON query config
- `kleos init` — install or refresh the data bundle (SHA-256 verified)

#### Lineage shortcuts (13)

- `--lineage ST258` — pandemic KPC clone
- `--lineage ST11` — Asian KPC / OXA-232
- `--lineage ST147` — NDM / OXA-48, high virulence
- `--lineage ST307` — globally emerging MDR
- `--lineage ST512` — KPC Italy
- `--lineage ST101` — NDM / OXA-48
- `--lineage ST383` — emerging
- `--lineage ST17`, `ST23`, `ST86`, `ST65` — hypermucoviscous
- `--lineage ST15` — global ESBL
- `--lineage ST395` — emerging

#### Kaptive-specific handling

- **`--kt "Capsule null"`** — first-class filter for Kaptive's non-expressed K-locus state (KL typed, K antigen not produced). 1,627 genomes in data v1.0.0.
- **Greek-letter O-types** — `--ol OL2α.1`, `--ot "O1α,2α"` accepted with or without the `OL`/`O` prefix. Shell-quote values containing commas.
- **KL ↔ K normalisation** — `--kl 64` resolves to `KL64`; `--kt 64` resolves to `K64`. The prefix is added automatically if missing.

#### Gene annotation join

- Gene tables (`gene_annotations/amr_all.tsv.gz`, `vfdb_all.tsv.gz`, `plasmid_all.tsv.gz`) are **not merged into the master**. They are joined by accession at query time so the master stays lean and gene tables can be updated independently.
- Anchored gene matching — exact, allele-suffix (`_`, `-`), bracket-normalized, or parenthetical (e.g. `IncFIB(AP001918)` matches `--plasmid IncFIB`). Substring matching deliberately excluded.
- Unknown gene → fatal exit 1 with the valid-name catalogue printed (no silent empty results)

#### Data bundle

- **11 gzipped files** — 4.8 MB compressed
- **Deterministic release zip** — fixed entry mtimes + sorted order, so re-running the packager yields the same sha256
- **`DATA_VERSION.gz`** — data release marker (1.0.0)
- **`kleos init`** — SHA-256 verified download from `argus-data` releases tagged `kleos-data-*`
- **Offline install** — `kleos init -f kleos-data.zip` with `.sha256` sidecar
- **Persistent data** — `kleos init --force` / `-v <VERSION>` / `-o <PATH>`

#### Presentation

- ANSI-coloured banner, quotes, and help text (auto-disabled via `NO_COLOR`, auto-enabled via `FORCE_COLOR`, on-TTY detection)
- KLEOS ASCII art banner (`KLEOS_ASCII`)
- Comprehensive example gallery (`--examples`), about page (`--about`), full help (`--help`)
- Rotating footer messages per count mode

#### Testing

- **`test/test_kleos.py`** — 157 checks across 26 sections, all passing
- Golden counts pinned to data v1.0.0:
  - total = 136,069
  - `--has-st` = 27,694
  - `--has-kaptive` = 30,072
  - `--kt "Capsule null"` = 1,627
  - `--st 258` = 3,697
  - `--st 11` = 4,387
  - `--host "Homo sapiens"` = 116,589
  - `--amr blaKPC-2` = 2,798
  - `--vir entB` = 10,967
  - `--plasmid IncFIB` = 9,004
  - `--crab` = 6,175
- `test/test_results.txt` — archived report from each test run

#### Packaging

- `pyproject.toml` with `[tool.setuptools.data-files]` — 11 gz files in the wheel
- `MANIFEST.in` for sdist data inclusion
- `Dockerfile` — multi-stage, smoke-tested with 4 golden counts
- `entrypoint.sh` — persistent `/data` volume support
- `scripts/make_release_zip.sh` — builds `kleos-data.zip` + `.sha256`
- `scripts/build_master_tsv.py` — regenerates the master from individual modules

### Notes

- **Published to PyPI as `kleos-cli`** — name was available at release time.
- **Data version v1.0.0** — first stable KLEOS data release, bundled inside the wheel and also published at `argus-data` under the tag `kleos-data-v1.0.0`.
- **Part of ARGUS** — KLEOS is the fifth released species CLI (SAURUS, ECLIPSE, PSEUDA, ABYSS, KLEOS), with two planned (EMPIRE, ENTROPY).

### Known limitations

- **Bioconda recipe not yet submitted** — planned for v0.1.1
- **CARD + MEGARES AMR entries can overlap** — gene names may appear from both databases. Filtering on `--amr blaKPC-2` unions the two; gene-frequency tables may count the gene once or twice depending on the underlying hits.
- **Kaptive KL catalogue coverage** — 162 unique loci in the current data; new Kaptive references add loci that won't be recognised until the data is rebuilt.
- **No `uninstall` or `upgrade` command** — use `pip uninstall kleos-cli` to remove
- **No cross-species query** — `argus-db-cli` provides that via `argus kleos --st 258 --count` when installed

---

## Versioning

KLEOS-CLI follows [Semantic Versioning](https://semver.org/):

- **MAJOR** — breaking changes to the command surface or output contract
- **MINOR** — new flags, new filters, new lineage shortcuts
- **PATCH** — bug fixes and internal improvements that don't change the CLI surface

**Data independence:** The CLI and the data are versioned separately. CLI versions advertise the minimum data version in their `kleos --version` output. `kleos init` can refresh to any compatible data release independently of the CLI.

---

## Data releases

KLEOS data bundles live at [`bbeckley-hub/argus-data`](https://github.com/bbeckley-hub/argus-data) under the tag prefix `kleos-data-`.

| Version | Released | Files | Size | Genomes |
|---|---|---:|---:|---:|
| `v1.0.0` | 2026-12-25 | 11 | 4.8 MB | 136,069 |

Each release ships:
- `kleos-data.zip` — full bundle
- `kleos-data.zip.sha256` — checksum

---

## Links

- **Source:** https://github.com/bbeckley-hub/kleos-cli
- **Issues:** https://github.com/bbeckley-hub/kleos-cli/issues
- **PyPI:** https://pypi.org/project/kleos-cli/
- **KLEOS web:** https://argus-db.org/kleos/
- **ARGUS umbrella:** https://argus-db.org/
- **Data releases:** https://github.com/bbeckley-hub/argus-data
- **Sibling CLIs:**
  - SAURUS (*S. aureus*): https://github.com/bbeckley-hub/saurus-cli
  - ECLIPSE (*E. coli*): https://github.com/bbeckley-hub/eclipse-cli
  - PSEUDA (*P. aeruginosa*): https://github.com/bbeckley-hub/pseuda-cli
  - ABYSS (*A. baumannii*): https://github.com/bbeckley-hub/abyss-db-cli
  - ARGUS-CLI (orchestrator): https://github.com/bbeckley-hub/argus-cli

---

## Contributing

Bug reports, feature requests, and pull requests: https://github.com/bbeckley-hub/kleos-cli/issues

---

*Changelog format: [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/).*
*Versioning: [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).*
