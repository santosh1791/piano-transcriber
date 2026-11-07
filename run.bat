@echo off
echo Starting Piano Transcriber Setup...

:: Check if Python is available via 'py'
where py >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python launcher 'py' was not found. Please install Python 3.10+ and make sure it is on your PATH.
    pause
    exit /b 1
)

:: Create virtual environment if it doesn't exist
if not exist venv (
    echo Creating Python virtual environment in 'venv' folder...
    py -m venv venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

:: Activate virtual environment and install packages
echo Activating virtual environment...
call venv\Scripts\activate

echo Upgrading pip, setuptools, and wheel...
python -m pip install --upgrade pip setuptools wheel

echo Installing dependencies from requirements.txt...
echo This might take a few moments if basic-pitch or onnxruntime are being installed...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [WARNING] Some dependencies failed to install. We will attempt to run anyway, falling back to DSP analysis if basic-pitch is unavailable.
)

:: Create uploads directory if it doesn't exist
if not exist uploads mkdir uploads

:: Launch the Flask application and open the browser
echo Launching server...
start "" http://localhost:5000
python app.py

pause
