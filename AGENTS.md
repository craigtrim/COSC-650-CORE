# COSC-650 Core

This repository owns the Claude Pro adapter the COSC-650 notebooks import. The notebooks are authored in the course build and delivered through Canvas course files.

## Local repository relationships

Craig's checkout is `D:\git\cosc\650\content\core`, origin `https://github.com/craigtrim/COSC-650-CORE.git` (public). Read the parent workspace and course `AGENTS.md` files. The neighboring checkout is `../master` for the course build, notebooks and private instructor evidence. Term records under `../../terms/` are private.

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
- Keep tests offline. Live Claude calls need explicit authorization.
- Run pytest and Ruff, build the wheel and source archive, and check installation
  outside the checkout before publishing a release.
- Follow Craig's standing D: storage and cleanup instructions.
