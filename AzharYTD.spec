# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Azhar YouTube Video Downloader (lean, fast-startup onedir build)."""

from PyInstaller.utils.hooks import collect_data_files

ctk_datas = collect_data_files("customtkinter")

# Exclude heavy unrelated global packages so the build stays fast and lean
EXCLUDES = [
    "torch", "tensorflow", "tensorboard", "keras", "tf_keras", "jax", "jaxlib",
    "transformers", "sentence_transformers", "huggingface_hub", "tokenizers",
    "sklearn", "scikit-learn", "scipy", "numpy", "pandas", "matplotlib",
    "seaborn", "bokeh", "altair", "cv2", "skimage", "h5py", "sympy",
    "IPython", "ipykernel", "jupyter", "notebook", "streamlit", "django",
    "flask", "fastapi", "uvicorn", "sqlalchemy", "pytest", "unittest",
    "pydoc", "doctest", "yt_dlp", "deepface", "ursina", "toga",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=[],
    datas=ctk_datas + [
        ("assets/azhar.ico", "assets"),
        ("assets/logo.png", "assets"),
    ],
    hiddenimports=[
        "PIL._tkinter_finder",
        "customtkinter",
        "darkdetect",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AzharYTD",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/azhar.ico",
    version="installer/version_info.txt",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AzharYTD",
)
