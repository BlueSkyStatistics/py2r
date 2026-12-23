"""
Startup checks and the ``--self-test`` mode of RConsole.

At startup, problems the app can explain to the user (no R_HOME, R fails to start,
R packages missing) are reported as ONE JSON line on stdout instead of a bare Python
traceback, so the Electron side does not have to parse stderr:

    {"type": "exception", "error_code": "r_packages_missing",
     "message": "STARTUP_ERROR (r_packages_missing): ...", "details": {...}}

``type`` stays "exception" so the existing handler in BlueSkyJS (subprocess.js) shows it;
``error_code`` is the stable value to branch on. The process then exits with EXIT_STARTUP_ERROR.

``RConsole --self-test`` runs the same startup as the app (start R, load the R packages,
initialise BlueSky, read the R version, evaluate an expression), prints one JSON report and
exits 0 when every check passed, 1 otherwise. CI and developers run it on a freshly built
binary before it is shipped.
"""
import json
import os
import platform
import sys
import time
from traceback import format_exc

EXIT_STARTUP_ERROR = 2

# R packages loaded at startup (py2r/rDriver.py initiate_libs). BlueSky is required by the
# commands run right after loading them, so a missing package means the app cannot start.
REQUIRED_R_PACKAGES = (
    'gdata', 'stringr', 'openxlsx', 'haven', 'readr', 'readxl', 'data.table', 'foreign',
    'BlueSky', 'kableExtra', 'tidyverse', 'formatR', 'future', 'rsm',
)


class StartupError(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_message(self):
        return {
            "type": "exception",
            "error_code": self.code,
            "message": f"STARTUP_ERROR ({self.code}): {self.message}",
            "details": self.details,
        }


def check_r_home():
    """R_HOME must be set and point to an existing folder."""
    r_home = os.environ.get('R_HOME')
    if not r_home:
        raise StartupError('r_home_missing', 'R_HOME is not set.')
    if not os.path.isdir(r_home):
        raise StartupError('r_home_not_found', f'R_HOME does not exist: {r_home}', {"R_HOME": r_home})
    # rpy2 runs R_HOME/bin/R (bin/x64/R.exe or bin/R.exe on Windows) to find R's libraries.
    from rpy2.situation import get_r_exec
    r_exec = get_r_exec(r_home)
    if not os.path.isfile(r_exec):
        hint = ''
        parts = os.path.normpath(r_home).split(os.sep)
        if 'bin' in [p.lower() for p in parts]:
            root = os.sep.join(parts[:[p.lower() for p in parts].index('bin')])
            hint = f' R_HOME must be the R folder itself, not its bin folder: try {root}'
        raise StartupError('r_home_invalid', f'No R executable at {r_exec}.{hint}',
                           {"R_HOME": r_home, "R_exec": r_exec})
    return r_home


def start_r():
    """Start the embedded R (importing py2r.rUtils does that) and return rpy2 details."""
    try:
        import py2r.rUtils  # noqa: F401  (starts R)
        import rpy2.robjects
        try:
            # The mode rpy2 actually loaded (API: compiled against R; ABI: opens libR at run time).
            from rpy2.rinterface_lib import openrlib, ffi_proxy
            cffi_mode = ffi_proxy.get_ffi_mode(openrlib._rinterface_cffi).name
        except Exception:
            cffi_mode = 'unknown'

    except Exception as e:
        raise StartupError('r_init_failed', f'R could not be started: {e}',
                           {"R_HOME": os.environ.get('R_HOME'), "traceback": format_exc()})
    return {"rpy2": rpy2.robjects.__version__, "cffi_mode": cffi_mode}


def missing_r_packages(packages=REQUIRED_R_PACKAGES):
    """Names of the packages R cannot find in its library paths."""
    from rpy2 import robjects
    # Look only where RConsole loads packages from: rDriver.initiate_libs() runs .libPaths(.Library),
    # which keeps R's own library and the site library (R_LIBS_SITE) and drops user libraries.
    # system.file() only looks the package up; it does not load it.
    found = robjects.r('function(p) vapply(p, function(x) nzchar(system.file(package = x, '
                       'lib.loc = unique(c(.Library.site, .Library)))), logical(1))')(
        robjects.StrVector(list(packages)))
    return [p for p, ok in zip(packages, found) if not ok]


def check_r_packages():
    missing = missing_r_packages()
    if missing:
        from rpy2 import robjects
        lib_paths = list(robjects.r('unique(c(.Library.site, .Library))'))
        raise StartupError('r_packages_missing',
                           f'R packages not installed: {", ".join(missing)}',
                           {"missing": missing, "libPaths": lib_paths})


def startup_checks():
    """Checks run before the shell starts. Raises StartupError."""
    check_r_home()
    start_r()
    check_r_packages()


def report_startup_error(error):
    """Print the error as one JSON line, log it, and exit."""
    try:
        from py2r.pylogger import logger
        logger.error("startup failed: %s %s", error.code, error.details)
    except Exception:
        pass
    print(json.dumps(error.to_message()), flush=True)
    print(f"STARTUP_ERROR ({error.code}): {error.message}", file=sys.stderr, flush=True)
    sys.exit(EXIT_STARTUP_ERROR)


def _check(checks, name, fn):
    started = time.monotonic()
    entry = {"name": name}
    try:
        result = fn()
        entry["ok"] = True
        if result is not None:
            entry["result"] = result
    except StartupError as e:
        entry.update(ok=False, error_code=e.code, error=e.message, details=e.details)
    except Exception as e:
        entry.update(ok=False, error=f'{type(e).__name__}: {e}', traceback=format_exc())
    entry["seconds"] = round(time.monotonic() - started, 3)
    checks.append(entry)
    return entry["ok"]


def _init_shell():
    """The same initialisation RConsole runs before it accepts commands."""
    from r_shell_base import RShellBase
    shell = RShellBase()
    messages = list(shell._init_libs())
    if not any(m.get("type") == "init_done" for m in messages):
        raise RuntimeError(f"init_done was not sent; got {messages}")
    return {"r_version": shell._get_r_version()["message"]}


def _eval():
    from py2r.rUtils import execute_r
    value, _ = execute_r("sum(1:10)")
    if isinstance(value, (list, tuple)):
        value = value[0]
    if int(value) != 55:
        raise RuntimeError(f"sum(1:10) returned {value!r}")
    return {"sum(1:10)": int(value)}


def self_test():
    """Run the startup checks, print one JSON report and exit 0 (all passed) or 1."""
    checks = []
    report = {
        "type": "self_test",
        "frozen": bool(getattr(sys, 'frozen', False)),
        "python": platform.python_version(),
        "platform": f"{sys.platform}-{platform.machine()}",
        "R_HOME": os.environ.get('R_HOME'),
        "checks": checks,
    }
    # Each step needs the previous one, so stop at the first failure.
    _check(checks, "r_home", check_r_home) \
        and _check(checks, "r_start", start_r) \
        and _check(checks, "r_packages", check_r_packages) \
        and _check(checks, "init_libs", _init_shell) \
        and _check(checks, "r_eval", _eval)
    report["ok"] = len(checks) == 5 and all(c["ok"] for c in checks)
    print(json.dumps(report, indent=2), flush=True)
    sys.exit(0 if report["ok"] else 1)
