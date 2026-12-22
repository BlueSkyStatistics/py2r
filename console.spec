# -*- mode: python ; coding: utf-8 -*-
import sys
import os
from PyInstaller.utils.hooks import collect_all


datas = []
binaries = []
hidden_imports = []

# Run PyInstaller from the project environment (`uv run pyinstaller console.spec`), so
# site-packages is already on its search path. The VC++ runtime DLLs the build needs
# are found and collected by PyInstaller itself (64-bit copies, unlike SysWOW64's).
sys.path.insert(0, SPECPATH)

if sys.platform == 'darwin':
    # rpy2 runs in ABI mode on macOS (see py2r/__init__.py); this top-level
    # module is not picked up by collect_all('rpy2').
    hidden_imports.append('_rinterface_cffi_abi')

def collect_package(package_name: str):
    global datas
    global binaries
    global hidden_imports

    d, b, h, *_ = collect_all(package_name)
    datas += d
    binaries += b
    hidden_imports += h

collect_package('urllib3')
collect_package('py2r')
collect_package('rpy2')
collect_package('rpy2.robjects')
collect_package('dulwich')
collect_package('paramiko')
collect_package('certifi')
collect_package('cryptography')
collect_package('astunparse')

# Plain modules, not packages: collect_all() skips them.
hidden_imports += ['six', 'startup', 'trial', 'r_shell_base', 'command_handlers',
                   'console_shell', 'console_http']

block_cipher = None

a = Analysis(['console.py'],
             pathex=[],
             binaries=binaries,
             datas=datas,
             hiddenimports=hidden_imports,
             hookspath=[],
             hooksconfig={},
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)

# rpy2 >= 3.5 (API mode) links against R.dll, so PyInstaller bundles it.
# R must be loaded from R_HOME\bin\x64, otherwise it guesses the wrong R home.
R_DLLS = {'r.dll', 'rblas.dll', 'rlapack.dll', 'rgraphapp.dll', 'riconv.dll'}
a.binaries = [b for b in a.binaries
              if os.path.basename(b[0]).lower() not in R_DLLS]

if sys.platform == 'darwin':
    # Keep R's libraries and rpy2's API-mode module out of the bundle, so the
    # only R in the process is the one ABI mode opens from R_HOME/lib.
    def _is_r_binary(entry):
        name = os.path.basename(entry[0]).lower()
        src = str(entry[1]).lower()
        if name.startswith('_rinterface_cffi_api'):
            return True
        if name in ('libr.dylib', 'librblas.dylib', 'librlapack.dylib'):
            return True
        if name.startswith(('libgfortran', 'libquadmath')) and 'r.framework' in src:
            return True
        return False
    a.binaries = [b for b in a.binaries if not _is_r_binary(b)]
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RConsole',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed binaries trigger antivirus false positives and break macOS signing
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,  # UPX-packed binaries trigger antivirus false positives and break macOS signing
    upx_exclude=[],
    name='RConsole'
)
