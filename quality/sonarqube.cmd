@echo off
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" "quality\server.py" start
popd
