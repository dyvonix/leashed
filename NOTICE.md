# Notice and attribution

**Leashed** is a **modified copy** of ULTRON ("Mark LVI"), copyright (c) 2026
**FatihMakes**, obtained from <https://github.com/ProjectJarvisTech/ULTRON-main>.

- **License:** Creative Commons Attribution-NonCommercial 4.0 International
  (CC BY-NC 4.0), unchanged — see [`LICENSE`](LICENSE) and
  <https://creativecommons.org/licenses/by-nc/4.0/legalcode>.
  **Commercial use is not permitted**, for the original code and for these changes.
- **Changes were made** to the original. They are listed in
  [`HARDENING.md`](HARDENING.md), and the exact differences are in this repository's
  git history (the first two commits are the unmodified upstream upload).
- **Not endorsed.** This is an independent fork. It is not affiliated with, sponsored
  by, or approved by FatihMakes or ProjectJarvisTech.
- **Provenance.** The upstream repository is a two-commit upload made on 2026-12-04.
  The copyright line in its `LICENSE` names FatihMakes; this fork could not verify
  anything further. If you are the original author and want this fork changed or
  removed, please open an issue.
- **No warranty.** The software and these changes are provided "as is". See the
  disclaimer in `LICENSE`.

One file from the upstream was removed in this fork: the stale `ULTRON LOCAL/`
folder, an older copy of the code that still contained an unsafe `exec()` sandbox
(see `HARDENING.md`). It remains in the upstream history.
