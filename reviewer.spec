# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Code Review Agent.

Build with:
    pyinstaller reviewer.spec

First build with --onedir (default) for easier debugging.
Switch to onefile once everything works:
    pyinstaller reviewer.spec --onefile
"""

import os
import sysconfig
from pathlib import Path

block_cipher = None
site_packages = Path(sysconfig.get_paths()['purelib'])


def collect_litellm_data() -> list[tuple[str, str]]:
    """Collect all non-Python data files from the litellm package."""
    litellm_dir = site_packages / 'litellm'
    result = []
    for f in litellm_dir.rglob('*'):
        if not f.is_file():
            continue
        if f.suffix in ('.py', '.pyc', '.pyd', '.so', '.dll'):
            continue
        rel = f.relative_to(site_packages)
        if '__pycache__' in rel.parts:
            continue
        result.append((str(f), str(rel.parent)))
    return result


a = Analysis(
    ['run_app.py'],
    pathex=['backend/src'],
    binaries=[],
    datas=[
        ('frontend/dist', 'frontend/dist'),
        ('backend/src/reviewer/rules', 'reviewer/rules'),
        *collect_litellm_data(),
    ],
    hiddenimports=[
        # litellm uses lazy imports for every provider
        'litellm',
        'litellm.litellm_core_utils',
        'litellm.litellm_core_utils.tokenizers',
        'litellm.litellm_core_utils.get_model_cost_map',
        'litellm.litellm_core_utils.default_encoding',
        'litellm.litellm_core_utils.token_counter',
        'litellm.compression',
        'litellm.compression.compress',
        'litellm.containers',
        'litellm.containers.endpoint_factory',
        'litellm.llms',
        'litellm.llms.openai',
        'litellm.llms.openai_like',
        'litellm.llms.anthropic',
        'litellm.llms.deepseek',
        'litellm.llms.gemini',
        'litellm.llms.dashscope',
        'litellm.llms.moonshot',
        'litellm.llms.volcengine',
        'litellm.llms.minimax',
        'litellm.llms.ollama',
        'litellm.llms.openai.chat',
        'litellm.proxy',
        'litellm.integrations',
        'litellm.router_strategy',
        'litellm.types',
        'litellm.utils',
        # langchain / langgraph
        'langchain_core',
        'langchain_core.output_parsers',
        'langchain_core.messages',
        'langchain_litellm',
        'langgraph',
        # httpx (used by litellm)
        'httpx',
        'httpx._transports',
        'httpx._transports.default',
        # tiktoken (used by litellm for token counting)
        'tiktoken',
        'tiktoken_ext',
        'tiktoken_ext.openai_public',
        # keyring backend on Windows
        'keyring.backends',
        'keyring.backends.Windows',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
        'cv2',
        'pytest',
        'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CodeReviewAgent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,  # set to False for release, True for debugging
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='CodeReviewAgent',
)
