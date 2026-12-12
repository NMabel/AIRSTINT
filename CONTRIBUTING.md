# Contributing to AIRSTINT

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Issues

- Open an issue for a bug or an idea. For a bug, say which headset, controllers and game you used, what you expected and what happened.
- Attach `airstint-app.log` and `airstint.log` from the app folder if you can. Check them for anything personal first.

## Pull requests

- Keep one change per pull request, and explain what it changes and why.
- Run the unit tests before you open it:

  ```powershell
  python -m unittest discover -p "test_*.py"
  ```

- Keep UI changes in the existing dark style: the same colours, the Barlow fonts and large, headset-readable controls.

Adding support for another controller? See `docs/ADDING-CONTROLLERS.md`.

## Licence of contributions

AIRSTINT is licensed under the GNU General Public License v3.0 (see `LICENSE`). By submitting a contribution you agree that:

- it is licensed under GPL-3.0, like the rest of the project, and
- you wrote it yourself or have the right to share it under that licence.

## Third-party assets

Do not add third-party assets without a GPL-compatible licence. That includes wheel models, game files, and Valve, Logitech or other brand artwork. Add every new component, with its licence, to `THIRD-PARTY-NOTICES.md`.

## Be kind

Be patient and respectful with everyone in issues and reviews. Everyone here is a volunteer.

Supporting the project on [Ko-fi](https://ko-fi.com/nmabel) is optional and never needed to use or contribute to AIRSTINT.
