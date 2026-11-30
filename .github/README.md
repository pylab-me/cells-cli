# Release operations

The **Publish PyPI** workflow is the manual release entry point. Run it on `main`.

- Leave version empty to publish the version in `cells/cli/version.py`, or enter a version such as `0.2.1` (the `v` prefix is optional).
- The workflow reuses a matching existing tag and wheel, or updates the source version, commits it to main (fast-forward only), validates/builds the wheel, and creates the stable tag and GitHub release. No separate manual tag or release creation is required.
- Uncheck Publish to PyPI to prepare the GitHub release only. Manual version tags still use Build for GitHub Releases.
- If main protection disallows the version commit, update the version via an approved PR, then rerun; the automation never bypasses protection.
- For Token authentication, set `PYPI_API_TOKEN` in GitHub secrets. For OIDC, register the trusted publisher for `pylab-me/cells-cli`, workflow `publish-pypi.yml`, environment `pypi`. An unset token uses OIDC; set `PYPI_AUTH_MODE=oidc` to force OIDC when retaining the token. No automatic retry with alternate credentials.
- A retry reuses the existing tag and identical wheel; an already-published PyPI version must not be overwritten. If PyPI reports a duplicate, inspect the published distribution before taking further action.

See [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
