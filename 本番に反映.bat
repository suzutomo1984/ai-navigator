@echo off
rem Publish edited articles (posts/honban) to production. Body: publish_edits.py
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
python -u publish_edits.py
echo.
python -u -c "print('\u4f55\u304b\u30ad\u30fc\u3092\u62bc\u3059\u3068\u9589\u3058\u307e\u3059')" || echo Press any key to close.
pause >nul
