# Contributing

## Checks

```sh
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check .
mypy custom_components/linked_entities tests
pytest --cov=custom_components.linked_entities
```

Test coverage must stay at 100 %. A change in behavior comes with a test and, if a user can notice it, an update of the README.

## Conventions

The code follows the Home Assistant core guidelines, and the layout mirrors core (`custom_components/linked_entities` and `tests/components/linked_entities`). Read [docs/design.md](docs/design.md) before changing the synchronization.

## Home Assistant releases

`requirements_test.txt` pins the Home Assistant version the tests run against; Dependabot proposes the newer one. `hacs.json` holds the oldest supported version: raise it only when the code needs a newer API.

## Releases

1. Set `version` in `manifest.json` and merge to `main`.
2. Wait for both workflows to pass.
3. Save a **draft** GitHub release tagged `v<version>` that lists what changes for users. Do not publish it by hand.
4. Run the **Release** workflow on `main` with that tag: it attaches `linked_entities.zip` and publishes the release.
