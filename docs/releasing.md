# Releasing to PyPI

Coursewright is published to PyPI by `.github/workflows/publish.yml`
whenever a tag named `v<version>` is pushed.  No password or API token
is stored anywhere: the workflow uses PyPI **trusted publishing**, in
which GitHub vouches for the workflow run and PyPI hands it an upload
token that expires within minutes.

## One-time setup

Both halves must name the same four things: owner `d-r-0-0`,
repository `coursewright`, workflow `publish.yml`, environment `pypi`.

### On PyPI: a pending trusted publisher

The project does not exist on PyPI yet, so register a *pending*
publisher; the first successful upload creates the project.

1. Sign in at <https://pypi.org> (turn on two-factor authentication).
2. Open **Your account → Publishing**
   (<https://pypi.org/manage/account/publishing/>).
3. Under **Add a new pending publisher**, choose **GitHub** and enter:

   | Field | Value |
   | --- | --- |
   | PyPI Project Name | `coursewright` |
   | Owner | `d-r-0-0` |
   | Repository name | `coursewright` |
   | Workflow name | `publish.yml` |
   | Environment name | `pypi` |

4. Click **Add**.  A pending publisher does not reserve the name, so
   publish soon after adding it.

### On GitHub: the `pypi` environment

1. Open **Settings → Environments → New environment** and name it `pypi`.
2. Under **Deployment protection rules**, tick **Required reviewers**
   and add yourself.  Every upload then waits for your approval in the
   Actions tab, so a stray tag cannot publish on its own.
3. Under **Deployment branches and tags**, choose **Selected branches
   and tags** and add a *tag* rule `v*`.

No secrets go in the environment; trusted publishing needs none.

## Cutting a release

1. Bump the version in **both** `pyproject.toml` and
   `src/coursewright/__init__.py`, and date the `CHANGELOG.md` section.
   The gate's `version` stage fails if the two files disagree.
2. Merge the release pull request into `main` and wait for CI on the
   merge commit to pass.  CI's install matrix is what proves the wheel
   installs on every platform; the publish job does not repeat it.
3. Rehearse locally (optional, in a fresh virtual environment):

   ```bash
   python -m pip install --require-hashes -r cantrips/requirements-release.txt
   python -m pip install -e .
   python cantrips/check_release_version.py --tag v0.3.0
   python -m build --no-isolation
   python -m twine check --strict dist/*
   python cantrips/check_wheel_install.py --dist dist
   ```

4. Tag the merge commit and push the tag:

   ```bash
   git tag v0.3.0 <merge-commit>
   git push origin v0.3.0
   ```

5. In **Actions → Publish to PyPI**, review and approve the `pypi`
   deployment.  The job installs its hash-pinned tools
   (`cantrips/requirements-release.txt`), checks the tag against the
   version files, builds, checks the metadata, then uploads.

PyPI never accepts the same version twice, even after a deletion.  If
an upload fails after the files went up, fix forward with a new
version number.
