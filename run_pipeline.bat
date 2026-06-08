@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo Lithic transmission-resilience model: reproducible pipeline
echo ============================================================
echo.

where py >nul 2>nul
if %ERRORLEVEL%==0 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>nul
    if %ERRORLEVEL%==0 (
        set "PYTHON_CMD=python"
    ) else (
        echo ERROR: Python was not found.
        echo Install Python 3 from https://www.python.org/downloads/ and tick "Add Python to PATH".
        pause
        exit /b 1
    )
)

echo Using Python command: %PYTHON_CMD%
echo.

if not exist ".venv\Scripts\python.exe" (
    echo Creating local Python virtual environment...
    %PYTHON_CMD% -m venv .venv
    if %ERRORLEVEL% neq 0 (
        echo ERROR: Could not create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
if %ERRORLEVEL% neq 0 (
    echo ERROR: Could not activate virtual environment.
    pause
    exit /b 1
)

echo Installing/updating required packages...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
    echo ERROR: Package installation failed.
    pause
    exit /b 1
)

echo.
echo Running model...
python run_lithic_transmission_model.py --input "input\proceduralisation_metrics_source.xlsx" --out "results"
if %ERRORLEVEL% neq 0 (
    echo ERROR: Model run failed.
    pause
    exit /b 1
)

echo.
echo Done. Open the results folder to view:
echo   results\lithic_transmission_resilience_results.xlsx
echo   results\simulation_results.csv
echo   results\survival_probability.png
echo   results\fidelity_decay_curves.png
echo   results\teacher_sensitivity.png
echo.
pause
endlocal
