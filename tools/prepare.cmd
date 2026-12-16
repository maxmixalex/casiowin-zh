@echo off
setlocal
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python prepare.py %*
) else (
    py -3 prepare.py %*
)
set status=%errorlevel%
popd
pause
exit /b %status%
