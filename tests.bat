@echo off
rem ===========================================================================
rem tests.bat - Lance les tests unitaires de MOGen avec le Python portable.
rem
rem Emplacement : dossier principal de MOGen, a cote de mogen\, python\, tests\.
rem
rem Usage (double-clic ou invite de commandes) :
rem   tests.bat                  tous les tests
rem   tests.bat test_balisage    un seul fichier de tests
rem
rem Chemins : tout est relatif au dossier de ce fichier (%~dp0). Le dossier
rem MOGen peut donc etre deplace ou copie sans rien modifier.
rem Python n'a pas besoin d'etre dans le PATH.
rem ===========================================================================
setlocal

rem Console en UTF-8 pour afficher correctement les accents des messages.
chcp 65001 >nul

set "DOSSIER_MOGEN=%~dp0"
set "PYTHON=%DOSSIER_MOGEN%python\python.exe"

if not exist "%PYTHON%" (
    echo Python portable introuvable : "%PYTHON%"
    echo Le dossier "python" doit se trouver a cote de ce fichier .bat.
    set "CODE_RETOUR=1"
    goto fin
)

rem -X utf8 : entrees/sorties de Python en UTF-8 (accents des messages).
"%PYTHON%" -X utf8 "%DOSSIER_MOGEN%tests\lancer_tests.py" %*
set "CODE_RETOUR=%ERRORLEVEL%"

:fin
rem Pause uniquement en cas de double-clic, pour lire le resultat avant que
rem la fenetre se ferme. Depuis une invite de commandes, pas de pause.
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause

endlocal & exit /b %CODE_RETOUR%
