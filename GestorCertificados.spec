# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
import os

# 1. Recolectar dependencias
datas = []
binaries = []
hiddenimports = []

tmp_ret = collect_all('customtkinter')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

tmp_ret = collect_all('pdfplumber')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

block_cipher = None

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # IMPORTANTE: Mantenemos esto para que NO meta tu lógica dentro del EXE
    # y así puedas actualizarla desde el Excel/OneDrive sin recompilar.
    excludes=['extractor', 'templates'], 
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# --- CAMBIO PARA UN SOLO ARCHIVO (ONEFILE) ---
# Hemos eliminado la sección COLLECT y movido todo aquí dentro.
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,   # <--- Agregado aquí
    a.zipfiles,   # <--- Agregado aquí
    a.datas,      # <--- Agregado aquí
    [],
    name='GestorCertificados',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False, # False para que no salga la pantalla negra
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)