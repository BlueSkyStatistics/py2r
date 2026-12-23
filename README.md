# py2r backend (RConsole)

Python layer between the BlueSky Electron app and R (rpy2). It is frozen with PyInstaller
into `RConsole`, which the app starts and talks to over stdin/stdout (one JSON message per line).

## Requirements
- [uv](https://docs.astral.sh/uv/) (`pip install uv`). uv uses Python 3.13 from `.python-version`
  (and downloads it if needed). Don't use a newer Python than rpy2 has Windows wheels for: without a
  wheel, rpy2-rinterface is built from source, which needs R and a C compiler.
- R (the version bundled with the app, 4.4.3 at the time of writing) with the R packages
  listed in `startup.py` (`REQUIRED_R_PACKAGES`), including the BlueSky R package
- Environment variables: `R_HOME` (the R folder that contains `bin`, not `bin\x64` itself) and `R_HOME_DIR` (same value, used by the R executable)

## R packages
```
uv run python scripts/install_r_packages.py      # into the R at R_HOME
```
installs the R packages RConsole loads (`REQUIRED_R_PACKAGES` in `startup.py`) as prebuilt binaries
from a date-pinned Posit Package Manager snapshot (`DEFAULT_SNAPSHOT` in the script), then the BlueSky
R package from GitHub. They go into R's own library (set `R_PACKAGES_LIB` to choose another one):
RConsole only loads packages from R's own and the site library, not from user libraries.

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

CI does all of this on Windows, macOS (Apple Silicon) and Linux for every pull request and push to
`dev` (`.github/workflows/build-rconsole.yml`) and uploads each build as an `RConsole-<os>` artifact.

## Release
In GitHub: Actions, **Build RConsole**, **Run workflow** on `dev`. With **Bump version** ticked
(default) CI increments the patch version in `pyproject.toml`/`uv.lock`, commits it to `dev`, tags it
`vX.Y.Z`, builds and self-tests all three platforms and publishes GitHub Release `vX.Y.Z` with
`RConsole-vX.Y.Z-win-x64.zip`, `-mac-arm64.tar.gz`, `-linux-x64.tar.gz`, their `.sha256` files and the
self-test reports. Untick it to release the current version as is. Pushing a `vX.Y.Z` tag that
matches `pyproject.toml` also releases. Pushes and pull requests only build.

## Startup errors
Problems found at startup are printed as one JSON line and the process exits with code 2:
```
{"type": "exception", "error_code": "r_packages_missing",
 "message": "STARTUP_ERROR (r_packages_missing): R packages not installed: BlueSky", "details": {...}}
```
`error_code` is one of `r_home_missing`, `r_home_not_found`, `r_home_invalid`, `r_init_failed`, `r_packages_missing`.

## Docker (Linux and development)
The `Dockerfile` builds one image with R 4.4.3, the BlueSky R package and this backend, and runs
`console_http.py` (HTTP on port 8000). No RConsole build is involved.
```
docker compose up --build -d     # start
python test_docker.py            # smoke test against http://localhost:8000 (uv run --group dev ...)
docker compose logs -f
docker compose down
```
Start BlueSkyJS with `USE_DOCKER_R=true` to use it (`assets/js/backend/launchConfig.js`; set
`REMOTE_BACKEND_HOST` and `REMOTE_BACKEND_PORT` for a backend on another host). `./shared` is mounted
at `/shared` for files exchanged with the host. Extra R packages:
`docker exec -it bluesky-unified R`, then `install.packages(...)`.
