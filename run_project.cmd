@echo off
setlocal

set "PYTHON_EXE="

if exist "C:\Users\CodePAN\AppData\Local\Programs\Python\Python312\python.exe" (
    set "PYTHON_EXE=C:\Users\CodePAN\AppData\Local\Programs\Python\Python312\python.exe"
)

if not defined PYTHON_EXE if exist "C:\Users\CodePAN\AppData\Local\Programs\Python\Python310\python.exe" (
    set "PYTHON_EXE=C:\Users\CodePAN\AppData\Local\Programs\Python\Python310\python.exe"
)

if not defined PYTHON_EXE (
    for %%I in (python.exe) do set "PYTHON_EXE=%%~$PATH:I"
)

if not defined PYTHON_EXE (
    echo Python was not found. Install Python 3.10+ or update run_project.cmd with the correct path.
    exit /b 1
)

"%PYTHON_EXE%" "%~dp0main.py" %*
exit /b %ERRORLEVEL%
