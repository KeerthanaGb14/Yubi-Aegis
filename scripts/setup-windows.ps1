$ErrorActionPreference = 'Stop'
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip==25.3
& .\.venv\Scripts\pip.exe install -r backend\requirements-dev.lock
New-Item -ItemType Directory -Force data | Out-Null
Write-Host "Environment ready. Activate with: .\.venv\Scripts\Activate.ps1"
Write-Host "Backend: `$env:PYTHONPATH='backend\src'; `$env:DATABASE_URL='sqlite:///./data/yubi_aegis.db'; uvicorn yubi_aegis.main:app --app-dir backend\src --reload --port 8000"
Write-Host "Frontend: cd frontend; npm install; npm run dev"
