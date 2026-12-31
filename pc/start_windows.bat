@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -m pip install --quiet --disable-pip-version-check cryptography
if errorlevel 1 goto end
%PY% -m pip install --quiet --disable-pip-version-check playwright
%PY% -X utf8 collector.py %*
:end
pause
