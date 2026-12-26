# Contributing

## Reporting issues

Use the [issue templates](https://github.com/Matzaptor/ha-linked-entities/issues/new/choose). Report
vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).
Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

Python 3.14 is needed for the checks that run in CI.

```bash
git clone https://github.com/Matzaptor/ha-linked-entities.git
cd ha-linked-entities
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
```

## Checks

```bash
ruff check . && ruff format --check .
mypy custom_components/linked_entities tests
pytest --cov=custom_components.linked_entities
```

All of them must pass. Add or update tests whenever you change behavior. No test needs a running
Home Assistant instance or database server.

## Branches and commits

- `main` is the only long-lived branch. It is always releasable and protected.
- Work on a short-lived branch named `<type>/<short-description>`, for example `fix/restart-state`,
  and open a pull request against `main`.
- Types: `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `ci`, `chore`.
- Commits and pull request titles follow [Conventional Commits](https://www.conventionalcommits.org/):
  `<type>(<optional scope>): <description>`. Mark a breaking change with `!` or a
  `BREAKING CHANGE:` footer.
- Pull requests are squash merged, so the title becomes the commit on `main`. The branch is deleted
  after the merge.

## Scope and design

The code follows the Home Assistant core guidelines, and the layout mirrors core
(`custom_components/linked_entities` and `tests/components/linked_entities`). Read
[docs/design.md](docs/design.md) before changing the synchronization.

Test coverage must stay at 100 %. `hacs.json` holds the oldest supported Home Assistant version:
raise it only when the code needs a newer API. `requirements_test.txt` pins the version the tests
run against; CI also runs them on the version in `hacs.json`.
The weekly **Beta** workflow runs them on the newest Home Assistant, betas included.

## Releases (maintainers)

Versions follow [Semantic Versioning](https://semver.org/). Published releases are immutable.

1. In a pull request, set `version` in `manifest.json` and move the `[Unreleased]` entries of
   `CHANGELOG.md` under the new version.
2. After the merge, wait for the **Tests** and **Validate** workflows to pass on `main`.
3. Save a **draft** GitHub release tagged `v<version>` that lists what changes for users. Do not
   publish it by hand.
4. Run the **Release** workflow on `main` with that tag: it attaches `linked_entities.zip`, publishes the
   release and announces it in Discussions.
