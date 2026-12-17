@echo off
setlocal
cd /d "%~dp0"

rem Pick a Python 3 launcher.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo Python 3 is needed: https://www.python.org/downloads/
    pause
    exit /b 1
)

rem default.xex is encrypted; reading it needs the pycryptodome package.
%PY% -c "import Crypto.Cipher" >nul 2>nul || (
    echo Installing pycryptodome, needed to read default.xex ...
    %PY% -m pip install --user pycryptodome
)

rem Drag the game folder (or its default.xex) onto this file, or type the path when asked.
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Path to the X-Blades game folder: "
set "TARGET=%TARGET:"=%"
if "%TARGET%"=="" (
    echo No path was given. Nothing was changed.
    pause
    exit /b 1
)

%PY% "%~dp0xblades_patch.py" %MODE% "%TARGET%"
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
