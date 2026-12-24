@echo off
rem claude-omni: abre o Claude Code usando as sessoes do OmniRoute como modelos (so nesta janela).
rem Le OMNIROUTE_API_KEY do .env na raiz do projeto.
setlocal
for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0..\..\.env") do set "%%a=%%b"
if "%OMNIROUTE_API_KEY%"=="" (echo Preencha OMNIROUTE_API_KEY no .env & exit /b 1)
if "%OMNIROUTE_URL%"=="" set "OMNIROUTE_URL=http://localhost:20128"
set "ANTHROPIC_BASE_URL=%OMNIROUTE_URL%"
set "ANTHROPIC_AUTH_TOKEN=%OMNIROUTE_API_KEY%"
set "ANTHROPIC_API_KEY="
set "ANTHROPIC_MODEL=code/principal"
set "ANTHROPIC_DEFAULT_SONNET_MODEL=code/principal"
set "ANTHROPIC_DEFAULT_SONNET_MODEL_NAME=OmniRoute: code/principal"
set "ANTHROPIC_DEFAULT_OPUS_MODEL=puzzle/agente"
set "ANTHROPIC_DEFAULT_OPUS_MODEL_NAME=OmniRoute: puzzle/agente"
set "ANTHROPIC_DEFAULT_HAIKU_MODEL=code/rapido"
set "ANTHROPIC_DEFAULT_HAIKU_MODEL_NAME=OmniRoute: code/rapido"
set "ANTHROPIC_CUSTOM_MODEL_OPTION=geral/generalista"
set "ANTHROPIC_CUSTOM_MODEL_OPTION_NAME=OmniRoute: geral/generalista"
if "%CLAUDE_CODE_MAX_CONTEXT_TOKENS%"=="" set "CLAUDE_CODE_MAX_CONTEXT_TOKENS=128000"
claude %*
endlocal
