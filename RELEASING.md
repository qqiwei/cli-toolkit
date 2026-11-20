# Releasing `pomo-timer` and `mark-stash`

Both packages live in this repository and publish with PyPI **Trusted
Publishing** (OIDC). No API token or repository secret is needed.

The workflow file is `.github/workflows/publish.yml`; its `name:` is `release`,
but PyPI matches on the **file name** `publish.yml`.

## 1. Configure each PyPI project

Sign in to PyPI as the owner of both projects and update the trusted publisher
for **each distribution** — they are separate projects:

| Distribution | PyPI settings page |
| --- | --- |
| `pomo-timer` | <https://pypi.org/manage/project/pomo-timer/settings/publishing/> |
| `mark-stash` | <https://pypi.org/manage/project/mark-stash/settings/publishing/> |

For each project, either edit the existing publisher (the one that points at
the old `qqiwei/pomo` or `qqiwei/mark` repository) or add a new pending
publisher. Use exactly:

| Field | Value |
| --- | --- |
| Owner | `qqiwei` |
| Repository name | `cli-toolkit` |
| Workflow filename | `publish.yml` |
| Environment name | `pypi` |

Notes:

* The workflow filename is just `publish.yml`, not the full path.
* The environment must match `environment: pypi` in the workflow.
* Do this **before deleting** the old GitHub repositories: a publisher that
  points at the old repository can no longer publish once that repository is
  gone.
* If a project has no trusted publisher yet, choose **Add a new pending
  publisher**; it becomes active after the first successful release.

## 2. GitHub environment (optional)

The workflow references the `pypi` environment. GitHub creates it
automatically on the first run, or you can pre-create it under
**Settings → Environments → New environment → `pypi`**.

If you add protection rules (required reviewers or tag rules), the release jobs
must still be allowed to use that environment.

## 3. Release

Bump the version in the package before tagging:

* `pomo`: `packages/pomo/pyproject.toml` and the fallback in
  `packages/pomo/pomo/__init__.py`.
* `mark`: `packages/mark/pyproject.toml` and the fallback in
  `packages/mark/mark_cli/__init__.py`.

Then push a package-prefixed tag:

```sh
git tag pomo-v0.2.1
git push origin pomo-v0.2.1

git tag mark-v0.1.1
git push origin mark-v0.1.1
```

The `release` workflow selects the package from the tag prefix:

* `pomo-v*` → test, build and publish `pomo-timer`
* `mark-v*` → test, build and publish `mark-stash`

A plain `v*` tag no longer triggers either package.

## 4. Verify

1. Open the repository's **Actions → release** run.
2. Check the `pomo-build` / `pomo-publish` or `mark-build` / `mark-publish`
   jobs.
3. Check the project's **Releases** page on PyPI, then install the new version:

```sh
pipx install --force pomo-timer==0.2.1
pipx install --force mark-stash==0.1.1
```

`skip-existing: true` in the workflow means re-running a tag whose version is
already on PyPI will not fail.

## Fallback: API tokens

If trusted publishing cannot be configured, add project-scoped PyPI API tokens
as repository secrets and change the publish step to pass them explicitly:

```yaml
with:
  password: ${{ secrets.PYPI_POMO_TOKEN }}   # or PYPI_MARK_TOKEN
```

This bypasses OIDC; trusted publishing is preferable because no long-lived
secret is stored.
