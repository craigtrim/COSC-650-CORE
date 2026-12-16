# COSC-650 Core

This repository owns the Claude Pro adapter the COSC-650 notebooks import. Student starters and their nbconvert readers are authored in public `craigtrim/COSC-650-LABS` (`../labs`). Canvas links to those notebooks; the private course build owns assignment requirements and instructor references.

## Local repository relationships

Craig's checkout is `D:\git\cosc\650\content\core`, origin `https://github.com/craigtrim/COSC-650-CORE.git` (public). Read the parent workspace and course `AGENTS.md` files. The neighboring checkouts are `../master` for the private course build and instructor evidence, and `../labs` for public student notebooks. Term records under `../../terms/` are private.

## Package and release rules

- Keep imports under `cosc650_core` and Python sources under `src/`.
- Course-package installation instructions must use
  `python -m pip install --upgrade cosc-650-core` (in a notebook,
  `%pip install -q --upgrade cosc-650-core`), without a version pin.
  Preserve release versions in package metadata and the changelog.
- Keep `chat`, `chat_with_tools`, `ready`, `last_call`, the `last_call()` keys
  and `DEFAULT_MODEL` compatible; the notebooks use them by name.
- The package has no runtime dependencies.
- Keep credentials, student outputs and notebook setup out of releases.
- `setup_token.py` is the one exception, at Craig's direction (https://github.com/craigtrim/COSC-650-CORE/issues/3): it runs Claude Code's own `claude setup-token` for students without a terminal and returns the token to the caller without printing or storing it.
- Keep tests offline. Live Claude calls need explicit authorization.
- Run pytest and Ruff, build the wheel and source archive, and check installation
  outside the checkout before publishing a release.
- Follow Craig's standing D: storage and cleanup instructions.
