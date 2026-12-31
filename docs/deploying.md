# Deploying

How a version of the library, the website and this documentation get to the public. The steps need accounts
that belong to the owner of the project.

## The library, on PyPI

[PyPI](https://pypi.org) is where `pip install` looks for packages. A version there is final: it can be
hidden ("yanked") or deleted, but its number can never be used again.

No password or token is stored for this. PyPI is told once to trust the file
[release.yml](../.github/workflows/release.yml) in this repository, and accepts what that file uploads.
This is called trusted publishing.

### Once, before the first release

1. Create an account on [pypi.org](https://pypi.org/account/register/), confirm the email address and switch on
    two-factor authentication, which PyPI requires. Keep the recovery codes somewhere safe.
2. Open [Publishing](https://pypi.org/manage/account/publishing/) in the account and add a pending publisher
    for GitHub with these values:

    | Field | Value |
    |---|---|
    | PyPI project name | `contextanvil` |
    | Owner | `binaryCoder-101` |
    | Repository name | `contextanvil` |
    | Workflow name | `release.yml` |
    | Environment name | `pypi` |

    This does not reserve the name. It belongs to the project from the first release on.

3. On GitHub, open **Settings → Environments → New environment**, name it `pypi`, tick **Required reviewers**
    and add yourself. Then every release waits until you approve it.

### Every release

1. Choose the number, for example `0.1.0`. While it starts with 0, a change that breaks someone's code raises
    the middle number, and everything else the last one.
2. Write it into `__version__` in `src/contextanvil/__init__.py`. It is the only place.
3. In `CHANGELOG.md`, put `## [0.1.0] - <date>` below the line `## [Unreleased]`.
4. Run `make demo-openapi`, because the demo API's description contains the version, and `make lint test`.
5. Commit, push to `main`, and wait until CI is green.
6. Push the tag:

    ```bash
    git tag v0.1.0
    git push origin v0.1.0
    ```

7. On GitHub, open the run under **Actions → Release** and approve it when it asks.
8. Try it in an empty folder: `pip install contextanvil`.

The workflow stops before publishing if a test fails, if the tag, the version and the changelog do not
belong together, or if a file is in the package that should not be there. To try it without publishing,
start it by hand under **Actions → Release → Run workflow**.

## The website, on Vercel

It is online at <https://contextanvil.vercel.app>, and Vercel builds it again after every push to `main`.
How to set it up from the start is in [demo/web](../demo/web/README.md#hosting).

## This documentation, on GitHub Pages

[GitHub Pages](https://docs.github.com/pages) shows files of a repository as a website, for free. The address is
<https://binarycoder-101.github.io/contextanvil/>.

**Once:** on GitHub, open **Settings → Pages** and choose **GitHub Actions** under **Source**. Do this before the
first push, or the step that publishes fails. Then you can start it again under **Actions → Docs website**.

**After that** there is nothing to do. A push to `main` that changes `docs/` or `mkdocs.yml` builds the pages again
and publishes them. A broken link stops it, and the old pages stay online.

To see the pages on your computer, run `make docs-serve` and open <http://localhost:8000>. A new page also needs a line under
`nav` in `mkdocs.yml`.

## The demo API

It is optional and not online ([decision 208](decisions.md#documentation-website)). [demo/api](../demo/api/README.md) says how to run it, on your computer or in Docker.
