@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Installation de Whiteboard Studio

echo.
echo  ==============================================
echo     Whiteboard Studio - installation
echo  ==============================================
echo.

rem ---------------------------------------------------------------
rem 1. Trouver Python 3.10 ou plus recent (sinon l'installer)
rem ---------------------------------------------------------------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [1/6] Python introuvable : installation de Python 3.12 avec winget...
    where winget >nul 2>nul
    if errorlevel 1 goto :sans_winget
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    ) else (
        py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
    )
)
if not defined PY goto :sans_winget
echo [1/6] Python trouve :
%PY% --version

rem ---------------------------------------------------------------
rem 2. Environnement isole (.venv) pour ne rien toucher au systeme
rem ---------------------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [2/6] Creation de l'environnement .venv...
    %PY% -m venv .venv
    if errorlevel 1 goto :erreur
) else (
    echo [2/6] Environnement .venv deja present.
)

rem ---------------------------------------------------------------
rem 3. Dependances (numpy, OpenCV, Pillow, ffmpeg)
rem ---------------------------------------------------------------
echo [3/6] Installation des dependances (quelques minutes la premiere fois)...
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check -q
if errorlevel 1 goto :erreur
".venv\Scripts\python.exe" -c "import tkinter, cv2, PIL, numpy, svgelements, imageio_ffmpeg; imageio_ffmpeg.get_ffmpeg_exe()"
if errorlevel 1 goto :erreur

rem ---------------------------------------------------------------
rem 4. Raccourcis sur le Bureau et dans le menu Demarrer
rem ---------------------------------------------------------------
echo [4/6] Creation des raccourcis...
set "DOSSIER=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = $env:DOSSIER; $w = New-Object -ComObject WScript.Shell;" ^
  "foreach ($cible in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $s = $w.CreateShortcut((Join-Path $cible 'Whiteboard Studio.lnk'));" ^
  "  $s.TargetPath = (Join-Path $d '.venv\Scripts\pythonw.exe');" ^
  "  $s.Arguments = '-m whiteboard';" ^
  "  $s.WorkingDirectory = $d;" ^
  "  $s.IconLocation = (Join-Path $d 'whiteboard\assets\icone.ico');" ^
  "  $s.Description = 'Videos main qui dessine';" ^
  "  $s.Save() }"

rem ---------------------------------------------------------------
rem 5. Claude et ChatGPT avec l'abonnement (facultatif, sans cle API)
rem ---------------------------------------------------------------
echo.
echo [5/6] Claude et ChatGPT avec votre abonnement (facultatif, sans cle API)
echo       - Claude Code redige les scenarios (abonnement Claude Pro ou Max)
echo       - Codex dessine les illustrations (abonnement ChatGPT)
chcp 65001 >nul
call :claude_code
call :codex

rem ---------------------------------------------------------------
rem 6. ComfyUI : illustrations dessinees en local (facultatif)
rem ---------------------------------------------------------------
echo.
echo [6/6] ComfyUI : illustrations dessinees en local, sur la carte graphique (facultatif)
echo       - sans abonnement : Z-Image Turbo ou FLUX.2 Klein, demarre et arrete tout seul
echo       - un ComfyUI deja installe (Film Studio...) peut etre reutilise
echo       - les modeles video (LTX-2.5) peuvent etre telecharges des maintenant, pour plus tard
call :comfyui

echo.
echo  Installation terminee !
echo  Un raccourci "Whiteboard Studio" est sur le Bureau.
echo.
choice /c ON /n /m "Lancer Whiteboard Studio maintenant ? [O/N] "
if errorlevel 2 goto :fin
start "" ".venv\Scripts\pythonw.exe" -m whiteboard
goto :fin

:claude_code
set "CLAUDE="
where claude >nul 2>nul && set "CLAUDE=claude"
if not defined CLAUDE if exist "%USERPROFILE%\.local\bin\claude.exe" set "CLAUDE=%USERPROFILE%\.local\bin\claude.exe"
if defined CLAUDE goto :claude_verifier
echo.
echo   Claude Code n'est pas installe.
choice /c ON /n /m "  L'installer maintenant ? [O/N] "
if errorlevel 2 goto :claude_ignore
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
if exist "%USERPROFILE%\.local\bin\claude.exe" set "CLAUDE=%USERPROFILE%\.local\bin\claude.exe"
if not defined CLAUDE where claude >nul 2>nul && set "CLAUDE=claude"
if defined CLAUDE goto :claude_verifier
echo   L'installation de Claude Code a echoue. Voir https://code.claude.com/docs
goto :claude_ignore

:claude_verifier
echo   Verification de Claude Code (une petite question de test)...
".venv\Scripts\python.exe" -m whiteboard verifier-ia --outil claude
if not errorlevel 1 exit /b 0
echo.
echo   Claude Code doit etre connecte a votre abonnement Claude.
choice /c ON /n /m "  Le connecter maintenant ? [O/N] "
if errorlevel 2 goto :claude_ignore
echo.
echo   Claude Code va s'ouvrir dans cette fenetre :
echo     1. choisissez la connexion avec votre compte Claude (abonnement)
echo     2. validez dans le navigateur qui s'ouvre
echo     3. de retour ici, tapez /exit puis Entree
echo.
pause
call "%CLAUDE%"
".venv\Scripts\python.exe" -m whiteboard verifier-ia --outil claude
if not errorlevel 1 exit /b 0
echo   Claude Code n'est toujours pas connecte : relancez install.bat plus tard.
exit /b 0

:claude_ignore
echo   Sans Claude Code, le copier-coller du prompt et Ollama restent disponibles.
exit /b 0

:codex
set "PATH=%PATH%;%ProgramFiles%\nodejs;%APPDATA%\npm"
set "CODEX="
where codex >nul 2>nul && set "CODEX=codex"
if not defined CODEX if exist "%APPDATA%\npm\codex.cmd" set "CODEX=%APPDATA%\npm\codex.cmd"
if defined CODEX goto :codex_verifier
echo.
echo   Codex (ChatGPT) n'est pas installe.
choice /c ON /n /m "  L'installer maintenant ? [O/N] "
if errorlevel 2 goto :codex_ignore
where npm >nul 2>nul
if not errorlevel 1 goto :codex_npm
echo   Node.js est necessaire : installation avec winget...
where winget >nul 2>nul
if errorlevel 1 goto :codex_sans_node
winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
where npm >nul 2>nul
if errorlevel 1 goto :codex_sans_node

:codex_npm
call npm install -g @openai/codex
where codex >nul 2>nul && set "CODEX=codex"
if not defined CODEX if exist "%APPDATA%\npm\codex.cmd" set "CODEX=%APPDATA%\npm\codex.cmd"
if defined CODEX goto :codex_verifier
echo   L'installation de Codex a echoue (voir les messages ci-dessus).
goto :codex_ignore

:codex_sans_node
echo   Node.js n'a pas pu etre installe automatiquement : https://nodejs.org
goto :codex_ignore

:codex_verifier
echo   Verification de Codex...
".venv\Scripts\python.exe" -m whiteboard verifier-ia --outil codex
if not errorlevel 1 exit /b 0
echo.
echo   Codex doit etre connecte a votre compte ChatGPT.
choice /c ON /n /m "  Le connecter maintenant ? [O/N] "
if errorlevel 2 goto :codex_ignore
echo   Une page de connexion ChatGPT va s'ouvrir dans le navigateur.
call "%CODEX%" login
".venv\Scripts\python.exe" -m whiteboard verifier-ia --outil codex
if not errorlevel 1 exit /b 0
echo   Codex n'est toujours pas connecte : relancez install.bat plus tard.
exit /b 0

:codex_ignore
echo   Sans Codex, le prompt des illustrations a copier-coller dans ChatGPT reste disponible.
exit /b 0

:comfyui
echo.
choice /c ON /n /m "  Installer ou configurer ComfyUI et ses modeles ? [O/N] "
if errorlevel 2 goto :comfyui_ignore
".venv\Scripts\python.exe" -m whiteboard comfyui installer
if errorlevel 20 echo   ComfyUI n'est pas complet : relancez install.bat plus tard, les telechargements reprendront.
exit /b 0

:comfyui_ignore
echo   Sans ComfyUI, les illustrations restent possibles avec ChatGPT (abonnement ou copier-coller).
exit /b 0

:sans_winget
echo.
echo  Python 3.10+ est necessaire et n'a pas pu etre installe automatiquement.
echo  La page de telechargement va s'ouvrir : installez Python en cochant
echo  "Add python.exe to PATH", puis relancez install.bat.
start "" https://www.python.org/downloads/windows/
pause
exit /b 1

:erreur
echo.
echo  L'installation a echoue (voir les messages ci-dessus).
echo  Verifiez la connexion Internet puis relancez install.bat.
pause
exit /b 1

:fin
endlocal
exit /b 0
