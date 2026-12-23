"""
Install the R packages RConsole needs into the R at R_HOME (or the Rscript on PATH).

    uv run python scripts/install_r_packages.py [--snapshot 2026-12-01] [--rscript PATH]

Packages come from a date-pinned Posit Package Manager snapshot, so every build gets the same
versions, as prebuilt binaries on Windows, macOS and Ubuntu (no compiler needed, and no mix of
old binaries and newer sources). The BlueSky R package is then installed from GitHub.

The package list is startup.REQUIRED_R_PACKAGES, the same list RConsole checks at startup.
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from startup import REQUIRED_R_PACKAGES  # noqa: E402

# Change the date to move every build to newer package versions at once.
DEFAULT_SNAPSHOT = '2026-12-01'
P3M = 'https://packagemanager.posit.co/cran'
BLUESKY_REPO = 'BlueSkyStatistics/BlueSky'


def find_rscript(explicit):
    if explicit:
        return explicit
    r_home = os.environ.get('R_HOME')
    if r_home:
        for sub in (('bin', 'Rscript.exe'), ('bin', 'x64', 'Rscript.exe'), ('bin', 'Rscript')):
            candidate = Path(r_home, *sub)
            if candidate.is_file():
                return str(candidate)
    found = shutil.which('Rscript')
    if not found:
        sys.exit('Rscript not found: set R_HOME or pass --rscript')
    return found


def linux_codename():
    try:
        for line in Path('/etc/os-release').read_text().splitlines():
            if line.startswith('VERSION_CODENAME='):
                return line.split('=', 1)[1].strip().strip('"')
    except OSError:
        pass
    return None


def repo_url(snapshot):
    if sys.platform.startswith('linux'):
        codename = linux_codename()
        if codename:
            # Ubuntu binaries; P3M serves them only to R with an R-style HTTP user agent (set below).
            return f'{P3M}/__linux__/{codename}/{snapshot}'
    return f'{P3M}/{snapshot}'


R_SCRIPT = r'''
args <- commandArgs(trailingOnly = TRUE)
repo <- args[[1]]; bluesky <- args[[2]]; pkgs <- args[-(1:2)]
options(
  repos = c(CRAN = repo),
  HTTPUserAgent = sprintf("R/%s R (%s)", getRversion(),
                          paste(getRversion(), R.version["platform"], R.version["arch"], R.version["os"])),
  install.packages.compile.from.source = "never",
  Ncpus = max(1L, parallel::detectCores())
)
# RConsole loads packages only from R's own library and the site library (it runs
# .libPaths(.Library)), so install there: R_PACKAGES_LIB if set (CI points it at R_LIBS_SITE),
# else R's own library, which is how the app's bundled R ships them.
lib <- Sys.getenv("R_PACKAGES_LIB", .Library)
dir.create(lib, showWarnings = FALSE, recursive = TRUE)
.libPaths(c(lib, .libPaths()))
cat("R", as.character(getRversion()), "| library:", lib, "| repo:", repo, "\n")
needed <- c(setdiff(pkgs, "BlueSky"), "remotes")
has <- function(p) nzchar(system.file(package = p, lib.loc = c(lib, .Library.site, .Library)))
missing <- needed[!vapply(needed, has, logical(1))]
if (length(missing)) install.packages(missing, lib = lib)
remotes::install_github(bluesky, lib = lib, upgrade = "never")
still <- pkgs[!vapply(pkgs, has, logical(1))]
if (length(still)) stop("not installed: ", paste(still, collapse = ", "))
cat("all", length(pkgs), "packages installed\n")
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--snapshot', default=os.environ.get('R_PACKAGES_SNAPSHOT', DEFAULT_SNAPSHOT),
                        help=f'Posit Package Manager snapshot date (default {DEFAULT_SNAPSHOT})')
    parser.add_argument('--rscript', help='Rscript to use (default: from R_HOME, then PATH)')
    args = parser.parse_args()

    rscript = find_rscript(args.rscript)
    repo = repo_url(args.snapshot)
    print(f'{platform.system()} {platform.machine()}: {rscript}', flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp, 'install_r_packages.R')
        script.write_text(R_SCRIPT)
        result = subprocess.run([rscript, str(script), repo, BLUESKY_REPO, *REQUIRED_R_PACKAGES])
    sys.exit(result.returncode)


if __name__ == '__main__':
    main()
