# Run from the JobScope project folder.
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    py -3.14 -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe main.py
