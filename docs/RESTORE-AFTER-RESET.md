# Restoring SERAPH after a laptop reset

Audited 2026-11-27, against `seraph/engineering-completion` at the point where
all four branches were pushed to `AryaP7/seraph`.

**What this file answers:** cloning the repo does *not* give you a working
SERAPH. About **11 GB of this project is deliberately not in git**, and some of
it cannot be regenerated without re-fetching rate-limited vendor data. Back up
the Tier 1 and Tier 2 items below *before* wiping the machine.

Nothing was rejected by GitHub for size — the push completed in full. Everything
below is excluded on purpose by `.gitignore`, not lost in transit.

---

## Tier 1 — irreplaceable, and tiny. No excuse not to copy these.

Total: **under 100 KB.** Put them on a USB stick or in a password manager.

| Path | Size | What it is |
|---|---|---|
| `.env` | 1 KB | `KITE_API_KEY` and `KITE_API_SECRET` — the Zerodha Kite Connect app credentials |
| `kite_credentials.tokens.json` | 1 KB | Kite access tokens. These expire daily and are re-obtainable by logging in, so this is convenience, not survival |
| `Arya_Prashanth_Resume.pdf` | 96 KB | Personal file in the repo root. Held out of git deliberately — this is a **public** repo and a resume carries a phone number and address |

`.env` is only recoverable from the Zerodha developer console (regenerating the
secret invalidates the old one). Treat it as the single most important file here.

---

## Tier 2 — expensive or slow to rebuild. Decide deliberately.

| Path | Size | Rebuild cost |
|---|---|---|
| Docker volume `seraph_research_pgdata` | inside a 29 GB `docker_data.vhdx` | **The intraday backfill.** Census shows 41,106 bars per symbol spanning 2024-08-01 → 2026-10-22. Re-fetching means going back to the Kite historical API, which is rate-limited and slow. This is the "redo a bunch of computations" risk you asked about |
| `prototype_runs/` | 9.0 GB | Run artefacts — logs, checkpoints, sqlite stores. **138 tracked files cite this path**, including `PROTOTYPE.md`, amendments 05/08/09/10, the decision register and the development handoff. Losing it does not break code, but it breaks the evidence trail those documents point at |
| `docs/evidence/**/*.sqlite` | 7.97 GB, 208 files | Isolated store copies that browser and closeout verification runs executed against. `.gitignore` classes these as derived and regenerable; the reports, logs and Markdown beside them *are* tracked and already safe |
| `vendor/eod2` | 443 MB | The EOD2 checkout. Re-clonable, but it is a point-in-time data snapshot, so a fresh clone will not be byte-identical |

### Backing up the database

The compose image is pinned (`timescale/timescaledb:2.17.2-pg16`), so a raw
volume tarball is the safest route — it sidesteps the TimescaleDB
dump/restore dance entirely. Service name is `timescaledb`.

```powershell
docker compose up -d
docker run --rm -v seraph_research_pgdata:/data -v ${PWD}:/backup alpine tar czf /backup/pgdata.tar.gz -C /data .
```

Restoring onto the fresh machine, *before* the first `docker compose up`:

```powershell
docker volume create seraph_research_pgdata
docker run --rm -v seraph_research_pgdata:/data -v ${PWD}:/backup alpine tar xzf /backup/pgdata.tar.gz -C /data
```

If you would rather have a logical dump (portable across engine versions, but
TimescaleDB needs `timescaledb_pre_restore()` / `timescaledb_post_restore()`
around the load), dump inside the container and copy the file out — do **not**
pipe it through PowerShell's `>`, which corrupts binary streams:

```powershell
docker compose exec timescaledb pg_dump -U seraph -d seraph_research -Fc -f /tmp/seraph_research.dump
docker compose cp timescaledb:/tmp/seraph_research.dump .\seraph_research.dump
```

---

## Tier 3 — regenerable. Do not waste time or disk on these.

| Path | Size | How it comes back |
|---|---|---|
| `.venv/` | 808 MB | `python3.12 -m venv .venv` then `pip install -e ".[dev]"` |
| `artefacts/bhavcopy_raw/` | 9.4 MB | Fetch cache. Row provenance is the sha256 in the acquisition report, not the archive |
| `research_data/current/` | 6.2 MB | Rebuilt from the corpus on every acquisition |
| `.claude/worktrees/` | 7.0 MB | **Superseded.** Both worktrees hold uncommitted edits, but every file in them already exists in the pushed tree, and they branch from the initial commit — so the copies are older, not newer |
| `__pycache__/`, `.pytest_cache/`, `.hypothesis/`, `build/`, `test-results/` | — | Byproducts |

---

## Already safe in git — verified, no action needed

- All source, tests and docs, including the 44 captioned report figures.
- `research_data/*.parquet` — the **frozen, hashed** research inputs (6 files)
  plus `manifest.json`. These are the inputs `research_results/v1` was produced
  from, so reproducibility survives.
- `research_results/` — 21 files.
- `outputs/` — 1.1 GB of rendered showcase, cinematic, presentation,
  observatory, refined and narrated-walkthrough media, with audio stems.
- `docs/evidence/` Markdown, JSON, PNG, JPG, log and XML — only the `.sqlite`
  files there are excluded.

## Also on this machine, outside the repo

- `seraph-pre-rewrite-backup.bundle` (19 MB) in `Downloads\SERAPH VARYA\` — the
  pre-identity-rewrite git history. The rewrite was verified correct (tree hash
  unchanged), so this is belt-and-braces only.
- A **WSL `Ubuntu` distro** exists and is separate from the Docker one. A reset
  wipes it. Check it for anything of yours before you go.

---

## Rebuild order on the new machine

1. Install Python 3.12, Docker Desktop, Git, GitHub CLI.
2. `gh auth login` as **AryaP7**, then `gh auth setup-git`.
3. Set identity — this is what went wrong before:
   `git config --global user.name "Arya Prashanth"` and
   `git config --global user.email "66486081+AryaP7@users.noreply.github.com"`.
4. `git clone https://github.com/AryaP7/seraph.git`
5. Restore Tier 1 files into the repo root.
6. Restore the `seraph_research_pgdata` volume, then `docker compose up -d`.
7. `python3.12 -m venv .venv` and `pip install -e ".[dev]"`.
8. Restore any Tier 2 directories you chose to keep.
9. Verify: `pytest tests/contract -v` and `python scripts/check_invariants.py`.
