@echo off
setlocal
set "ALRAMSHA_NODE_EXE=%~dp0..\.tools\node\node-v24.22.3-win-x64\node.exe"
set "ALRAMSHA_NPM_CLI=%~dp0..\.tools\npm\bin\npm-cli.js"
set "PATH=%~dp0..\.tools\node\node-v24.22.3-win-x64;%PATH%"
if not exist "%ALRAMSHA_NODE_EXE%" (
  echo Project-local Node is missing. Re-run the Al-Ramsha toolchain setup.
  exit /b 1
)
if not exist "%ALRAMSHA_NPM_CLI%" (
  echo Project-local npm is missing. Re-run the Al-Ramsha toolchain setup.
  exit /b 1
)
for %%I in ("%ALRAMSHA_NPM_CLI%") do set "ALRAMSHA_NPM_CLI=%%~fI"
for %%I in ("%ALRAMSHA_NODE_EXE%") do set "ALRAMSHA_NODE_EXE=%%~fI"
"%ALRAMSHA_NODE_EXE%" "%ALRAMSHA_NPM_CLI%" %*
exit /b %ERRORLEVEL%
