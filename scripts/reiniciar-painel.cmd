@echo off
rem Reinicia o Painel OmniRoute (use depois de atualizar os arquivos do painel)
cd /d "%~dp0.."
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*painel.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
timeout /t 1 >nul
where pythonw >nul 2>nul && (start "" pythonw painel\painel.py) || (start "" /min python painel\painel.py)
