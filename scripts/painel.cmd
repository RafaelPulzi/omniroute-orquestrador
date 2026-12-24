@echo off
rem Abre o Painel OmniRoute (http://localhost:20130)
cd /d "%~dp0.."
where pythonw >nul 2>nul && (start "" pythonw painel\painel.py) || (start "" /min python painel\painel.py)
