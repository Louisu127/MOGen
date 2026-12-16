@echo off
rem ===========================================================================
rem mogen_gui.bat - Lance l'interface graphique de MOGen (editeur).
rem
rem Emplacement : dossier principal de MOGen, a cote de mogen\ et python\.
rem
rem Usage :
rem   - double-clic : ouvre l'editeur vide (Fichier > Nouveau ou Ouvrir) ;
rem   - glisser-deposer un ou plusieurs fichiers .mogen sur ce .bat : un onglet chacun ;
rem     (un ancien dossier de document y est converti en .mogen apres confirmation)
rem   - invite de commandes : mogen_gui.bat exemples\EXP099_vitrine-du-validateur.mogen
rem
rem L'interface est lancee avec pythonw.exe (sans fenetre de console). Une
rem erreur imprevue s'affiche dans une boite de dialogue.
rem Chemins : relatifs au dossier de ce fichier (%~dp0).
rem ===========================================================================
setlocal
chcp 65001 >nul

set "DOSSIER_MOGEN=%~dp0"
set "PYTHON=%DOSSIER_MOGEN%python\python.exe"
set "PYTHONW=%DOSSIER_MOGEN%python\pythonw.exe"
set "SCRIPT=%DOSSIER_MOGEN%mogen\gui\__main__.py"

if not exist "%PYTHON%" goto python_absent

rem Verification prealable : sans console, une bibliotheque manquante
rem ferait echouer le lancement sans aucun message.
"%PYTHON%" -c "import PySide6.QtWidgets, ruamel.yaml" 2>nul
if errorlevel 1 goto dependances_absentes

rem Lancement sans console si pythonw.exe existe, sinon avec python.exe.
if not exist "%PYTHONW%" goto avec_console
start "" "%PYTHONW%" -X utf8 "%SCRIPT%" %*
endlocal & exit /b 0

:avec_console
"%PYTHON%" -X utf8 "%SCRIPT%" %*
endlocal & exit /b %ERRORLEVEL%

:python_absent
echo Python portable introuvable : "%PYTHON%"
echo Le dossier "python" doit se trouver a cote de ce fichier .bat.
pause
endlocal & exit /b 2

:dependances_absentes
echo Bibliotheques manquantes (PySide6-Essentials ou ruamel.yaml).
echo Lancez d'abord installer_dependances.bat.
pause
endlocal & exit /b 2
