# rpy2 >= 3.5 in API mode no longer adds R's bin folder to PATH on Windows.
# R needs it to load package DLLs (stats.dll -> Rlapack.dll), so add it here,
# before anything imports rpy2.
import os
import sys

if sys.platform == 'win32':
    _r_home = os.environ.get('R_HOME')
    if _r_home:
        for _sub in (('bin', 'x64'), ('bin',)):
            _bin = os.path.join(_r_home, *_sub)
            if os.path.isfile(os.path.join(_bin, 'R.dll')):
                os.environ['PATH'] = _bin + os.pathsep + os.environ.get('PATH', '')
                break

# On macOS, PyInstaller bundles libR.dylib with rpy2's API-mode module, which
# leaves two copies of R in the process. ABI mode opens R_HOME/lib/libR.dylib
# from the R install at runtime instead (as rpy2 3.4 did).
if sys.platform == 'darwin':
    os.environ.setdefault('RPY2_CFFI_MODE', 'ABI')
