# Continuous integration (P0.8)

The minimal pilot CI baseline is defined in `.github/workflows/ci.yml`. It runs on every push and pull request, uses one `ubuntu-latest` job, grants only `contents: read`, and cancels an obsolete run for the same workflow and Git reference.

## Environment and dependency installation

CI installs Python 3.12 with the official `actions/setup-python` action and enables its pip cache using `pyproject.toml` as the dependency input. It installs the exact project-declared requirements needed by the current suite:

```text
ortools==9.14.6206
fastapi>=0.139,<0.140
pydantic-settings>=2.14,<3
psycopg[binary]>=3.3,<4
sqlalchemy>=2.0.51,<2.1
uvicorn>=0.52,<0.53
pytest>=8,<9
httpx>=0.28,<1
```

The repository cannot currently be installed with `pip install ".[test]"`: setuptools rejects the flat layout because `data`, `backend`, and `frontend` are discovered as multiple top-level packages. P0.8 does not restructure the repository solely to enable editable or wheel installation. CI therefore uses the supported fallback of installing the requirement specifications directly from `pyproject.toml`.

## Verification performed

The workflow shows the installed Python and OR-Tools versions, then runs:

```bash
python -m compileall -q app scripts
python -m pytest scripts/tests/test_postgresql_foundation.py -m postgresql -rs
python -m pytest
python scripts/audit_parsed_ingredients.py
python scripts/audit_canonical_ingredient_coverage.py
python scripts/audit_maxi_pilot_prices.py
python scripts/audit_super_c_pilot_prices.py
python scripts/audit_ingredient_product_mappings.py
python scripts/audit_pilot_recipe_costs.py
python scripts/audit_pilot_shopping_lists.py
python scripts/audit_pilot_meal_plans.py
git diff --check
git diff --exit-code
git status --porcelain
```

The final shell check fails on tracked differences or unexpected untracked files. Python bytecode and pytest caches are explicitly ignored by `.gitignore`, so they do not cause false failures. Several existing audit entry points rewrite their committed audit artifacts as part of deterministic verification; the integrity check proves those bytes remain unchanged.

`audit_pilot_units.py` is not included because it is a historical P0.10 unit-inspection report rather than one of the current end-to-end pilot audit gates. Epic 0 validation is represented by the reviewed `data/pilots/epic_0_validation_report.json` and its documentation; there is no dedicated executable Epic 0 validation audit script to add to CI.

## Network and generator policy

Tests and audits use committed local inputs. CI does not run recipe importers, retailer requests, or any live recipe or retail data collection. It also does not run standalone generators: although current generated outputs are documented as deterministic, the required audits already exercise the relevant committed outputs and the final worktree check guards byte stability. Adding all generators would duplicate work and could broaden CI beyond offline verification.

Dependency and action downloads plus the job-local PostgreSQL integration connection are the only network activity expected. CI uses only official GitHub actions, a PostgreSQL 18 service container with test-only credentials, and requires no secrets, write permissions, artifact publishing, or deployment access.

## Local equivalent

From the repository root on the current Windows development machine:

```powershell
$python = "$env:LocalAppData\Programs\Python\Python312\python.exe"
$git = "C:\Program Files\Git\cmd\git.exe"

& $python -m pip install "fastapi>=0.139,<0.140" "httpx>=0.28,<1" "ortools==9.14.6206" "pydantic-settings>=2.14,<3" "psycopg[binary]>=3.3,<4" "pytest>=8,<9" "sqlalchemy>=2.0.51,<2.1" "uvicorn>=0.52,<0.53"
& $python --version
& $python -c "import ortools; print(""OR-Tools "" + ortools.__version__)"
& $python -m compileall -q app scripts
& $python -m pytest
& $python scripts/audit_parsed_ingredients.py
& $python scripts/audit_canonical_ingredient_coverage.py
& $python scripts/audit_maxi_pilot_prices.py
& $python scripts/audit_super_c_pilot_prices.py
& $python scripts/audit_ingredient_product_mappings.py
& $python scripts/audit_pilot_recipe_costs.py
& $python scripts/audit_pilot_shopping_lists.py
& $python scripts/audit_pilot_meal_plans.py
& $git diff --check
& $git diff --exit-code
& $git status --porcelain
```

The current limitation is that this baseline verifies the Python pilot and P1.1 FastAPI foundation on one Linux runner and one Python version. It does not validate future services or production packaging.

P0.8 provides minimal repository verification for the pilot foundation. Future P1.10 GitHub Actions work remains TODO and may expand production workflows for the infrastructure and application stack; this baseline does not start or complete P1.10.
