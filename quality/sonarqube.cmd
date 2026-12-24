@echo off
pushd "%~dp0.." || exit /b 1
wsl.exe -d docker-desktop -u root -- sysctl -w vm.max_map_count=524288
".venv\Scripts\python.exe" "quality\server.py" start
popd