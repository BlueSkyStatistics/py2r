# py2r backend (RConsole)

Python layer between the BlueSky Electron app and R (rpy2). It is frozen with PyInstaller
into `RConsole`, which the app starts and talks to over stdin/stdout (one JSON message per line).

## Requirements
- [uv](https://docs.astral.sh/uv/) (`pip install uv`). uv uses Python 3.13 from `.python-version`
  (and downloads it if needed). Don't use a newer Python than rpy2 has Windows wheels for: without a
  wheel, rpy2-rinterface is built from source, which needs R and a C compiler.
- R (the version bundled with the app, 4.4.3 at the time of writing) with the R packages
  listed in `startup.py` (`REQUIRED_R_PACKAGES`), including the BlueSky R package
- Environment variables: `R_HOME` (R folder) and `R_HOME_DIR` (same value, used by the R executable)

## Develop
```
uv sync            # installs runtime + dev dependencies (PyInstaller is a dev dependency)
uv run console.py  # interactive shell mode
```

## Build RConsole
```
uv run pyinstaller console.spec --noconfirm
dist/RConsole/RConsole --self-test        # Windows: dist\RConsole\RConsole.exe --self-test
```
`--self-test` starts R the same way the app does (R_HOME, R start, R packages, BlueSky init,
an R expression), prints one JSON report and exits 0 only when every check passed. Run it on
every build before copying `dist/RConsole` into BlueSkyJS (`package/RConsole`).

The repository folder can have any name; the spec only uses paths relative to itself.

## Startup errors
Problems found at startup are printed as one JSON line and the process exits with code 2:
```
{"type": "exception", "error_code": "r_packages_missing",
 "message": "STARTUP_ERROR (r_packages_missing): R packages not installed: BlueSky", "details": {...}}
```
`error_code` is one of `r_home_missing`, `r_home_not_found`, `r_init_failed`, `r_packages_missing`.
