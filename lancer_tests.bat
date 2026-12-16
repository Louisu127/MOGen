@echo off
rem ===========================================================================
rem  lancer_tests.bat - Lance tous les tests unitaires de MOGen.
rem
rem  Role : executer la suite de tests (dossier "tests") avec le Python
rem  portable fourni dans le sous-dossier "python" de MOGen.
rem
rem  Conventions :
rem   - Aucun chemin absolu : tout est relatif au dossier de ce fichier
rem     (%~dp0 = dossier du .bat, termine par "\"). Le dossier MOGen peut
rem     donc etre deplace ou copie sur un autre poste sans modification.
rem   - Python n'a pas besoin d'etre dans le PATH.
rem   - Pas d'accents dans ce fichier : l'invite de commandes Windows les
rem     affiche mal selon la page de code.
rem
rem  Utilisation : double-clic, ou depuis une invite de commandes :
rem      lancer_tests.bat
rem  Code de sortie : 0 si tous les tests passent, 1 sinon.
rem ===========================================================================

setlocal

rem Se placer dans le dossier MOGen (celui du .bat), quel que soit le dossier
rem d'ou le .bat est lance. /d permet aussi de changer de lecteur.
cd /d "%~dp0"

set "PYTHON=%~dp0python\python.exe"

if not exist "%PYTHON%" (
    echo ERREUR : Python introuvable a l'emplacement attendu :
    echo     %PYTHON%
    echo Le Python portable doit se trouver dans le sous-dossier "python"
    echo du dossier MOGen.
    pause
    exit /b 1
)

rem -s tests : dossier ou chercher les fichiers test_*.py
rem -t .     : dossier racine du projet ; unittest l'ajoute lui-meme au
rem            chemin d'import, ce qui permet "import mogen" meme avec un
rem            Python "embeddable" (qui ignore PYTHONPATH).
rem -v       : affiche le nom de chaque test
"%PYTHON%" -m unittest discover -s tests -t . -v
set "CODE_RETOUR=%ERRORLEVEL%"

echo.
if "%CODE_RETOUR%"=="0" (
    echo === Tous les tests sont passes. ===
) else (
    echo === Des tests ont echoue : voir les messages ci-dessus. ===
)

rem Pause pour garder la fenetre ouverte apres un double-clic.
pause
exit /b %CODE_RETOUR%
