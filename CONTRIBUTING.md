# Contributing to KLEOS-CLI

Thanks for helping improve KLEOS-CLI. This is a short guide to the parts contributors actually need. For everything else, ask in an issue.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report unacceptable behaviour to **brownbeckley94@gmail.com**.

---

## What goes where

Before filing, check which repo the problem belongs to.

| Problem | Where |
|---|---|
| `kleos` command, flags, `init`, `--list` | **this repo** |
| Gene-name matching, Kaptive prefix normalisation, lineage shortcuts | **this repo** |
| Serialization, output formats, `--debug` | **this repo** |
| Wrong KL/OL typing for a genome | [`argus-data`](https://github.com/bbeckley-hub/argus-data) or Kaptive upstream |
| Wrong `mlst_st` / `mlst_status` | [`argus-data`](https://github.com/bbeckley-hub/argus-data) or PubMLST |
| Missing AMR/VFDB/plasmid gene, or wrong metadata | [`argus-data`](https://github.com/bbeckley-hub/argus-data) |
| `argus kleos ...` disagrees with `kleos ...` | [`argus-cli`](https://github.com/bbeckley-hub/argus-cli) |
| Sibling species CLI (SAURUS, ECLIPSE, PSEUDA, ABYSS) | respective repo |

**Rule of thumb:** if the bug survives when you grep the master TSV directly, it belongs upstream. If `kleos` behaves differently from what is in the master, it belongs here. When in doubt, file here and we will help route it.

---

## Reporting bugs

Open an issue with:

1. The exact `kleos` command you ran
2. What you expected vs. what happened (paste output, not screenshots)
3. `kleos --version` output
4. `kleos --debug` output for the same command
5. Your OS and Python version

A minimal reproduction in a fresh venv is worth ten bug descriptions:

```bash
python -m venv /tmp/kleos-repro && source /tmp/kleos-repro/bin/activate
pip install kleos-cli
kleos --st 258 --count
```

**Security issues:** email **brownbeckley94@gmail.com**, do not file a public issue.

---

## Development setup

```bash
git clone https://github.com/<your-username>/kleos-cli.git
cd kleos-cli
pip install -e .
kleos --version    # should show "Data version: 1.0.0 (/path/to/data)"
```

Editable install means edits to `kleos_cli.py` take effect immediately.

Most tests need the master table present. The repo's `data/master/kleos_master.tsv.gz` provides it, or set `export KLEOS_DATA_DIR=/path/to/installed/data`.

---

## Making a change

1. Open an issue first for anything beyond a typo fix
2. Fork, branch from `main` (e.g. `fix/kl-prefix`, `feat/st999-lineage`)
3. Make the change, test it, update `CHANGELOG.md` under `[Unreleased]`
4. Open a PR

**No issue needed for:** doc/help typo fixes, adding a lineage shortcut for a well-documented clone, adding an `--examples` entry.

**Issue needed for:** new flags, changes to `LINEAGE_SIGNATURES` keys, `LIST_FIELDS` changes, new output formats, anything touching `_gene_matches` or the master column set.

---

## Adding a lineage shortcut

The most common PR. Add a Klebsiella clone to `LINEAGE_SIGNATURES` when:

- It has a distinct, documented clinical profile (e.g. ST258 = pandemic KPC)
- It is represented by roughly 50+ genomes in the data
- The clone designation is supported by published literature, not just an ST number

Three changes:

**1.** `kleos_cli.py` — add to `LINEAGE_SIGNATURES`:

```python
LINEAGE_SIGNATURES = {
    ...
    "ST999": {"st": "999"},    # comment describing the clone
}
```

**2.** `kleos_cli.py` — add `ST999` to the `--lineage` help string.

**3.** Update `README.md` (lineage table) and `CHANGELOG.md` (`[Unreleased]` → Added).

Verify:

```bash
kleos --lineage ST999 --count      # must equal --st 999 --count
kleos --lineage NOT_A_LINEAGE      # error must now list ST999 in "Available"
```

If the shortcut duplicates an existing ST already covered by golden tests, no test changes needed. New ST → add a check in `test/test_kleos.py` under `test_lineage_routing`.

---

## Testing

```bash
python3 test/test_kleos.py
```

157 checks across 26 sections. Any new feature needs a test; any bug fix needs a test that would have caught the bug. Follow the pattern in `test/test_kleos.py`:

```python
def test_my_change():
    section("N. My change")
    check("basic assertion", some_condition)
    check_eq("equality check", actual, expected)
```

Add the function to the `test_functions` list at the bottom of the file.

---

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add ST999 lineage shortcut
fix: --kl 64 now resolves to KL64
docs: update README examples
release: v0.1.1
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `release`. Subject line ≤ 72 chars.

---

## PR checklist

- [ ] Rebased on `main`
- [ ] `python3 test/test_kleos.py` passes
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] One PR = one change

**PR title:** same format as commit message. **Description:** what, why, how you tested. Include before/after counts if a count changed.

One maintainer approval required. Address review comments with new commits (do not force-push mid-review). Final squash-merge on approval.

Typical first response: within one week. Ping with a comment if a PR sits unreviewed for two weeks.

---

## Release process (maintainers)

1. Bump `__version__` in `kleos_cli.py` and `version` in `pyproject.toml`
2. Add `[X.Y.Z] — YYYY-MM-DD` to `CHANGELOG.md`; move `[Unreleased]` items in
3. If data changed: `python3 scripts/build_master_tsv.py` then `./scripts/make_release_zip.sh`
4. `rm -rf build dist/*.whl dist/*.tar.gz && python -m build && twine check dist/*`
5. Verify wheel: `unzip -l dist/*.whl | grep -c 'share/kleos/data'` → expect 11
6. Smoke test in fresh venv (`kleos --st 258 --count` → 3,697)
7. `twine upload dist/*`
8. `git tag vX.Y.Z && git push origin vX.Y.Z && gh release create vX.Y.Z dist/* --notes-file release_notes.md`
9. If data changed: `gh release create kleos-data-vX.Y.Z dist/kleos-data.zip dist/kleos-data.zip.sha256 --repo bbeckley-hub/argus-data`
10. If Docker changed: `docker build -t bbeckleyhub/kleos-cli:X.Y.Z -t bbeckleyhub/kleos-cli:latest .` then push both tags
11. If `min_version` changed: bump `argus_cli.py`'s `kleos` entry, rebuild and republish `argus-db-cli`

---

## Questions?

- Bug: [open an issue](https://github.com/bbeckley-hub/kleos-cli/issues)
- Discussion: [GitHub Discussions](https://github.com/bbeckley-hub/kleos-cli/discussions)
- Email: brownbeckley94@gmail.com

