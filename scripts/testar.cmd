@echo off
chcp 65001 >nul
cd /d "%~dp0.."
python painel\testar_tudo.py %*
pause
