# Build on Windows x64. Drivers are deliberately excluded from the application.
from PyInstaller.utils.hooks import collect_all
mp_datas, mp_binaries, mp_hidden = collect_all('mediapipe')
a = Analysis(
    ['run.py'], pathex=[], binaries=mp_binaries, datas=mp_datas + [('cardboarddrive/assets', 'cardboarddrive/assets')],
    hiddenimports=['cv2', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets'] + mp_hidden,
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtQml',
              'PySide6.QtQuick', 'pytest', 'pymupdf', 'tkinter', 'onnxruntime'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='CardboardDrive',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='CardboardDrive')

