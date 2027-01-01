@echo off
cd /d "%~dp0"
python -m pip install -r antigravity_team\requirements.txt || (echo Instale o Python e tente de novo. & pause & exit /b 1)
powershell -NoProfile -Command "$d='%~dp0'.TrimEnd('\'); $p=[string][Environment]::GetEnvironmentVariable('Path','User'); if(($p -split ';') -notcontains $d){[Environment]::SetEnvironmentVariable('Path',($p.TrimEnd(';')+';'+$d).TrimStart(';'),'User')}"
echo Pronto. Feche o terminal, abra outro e digite: agents
pause
