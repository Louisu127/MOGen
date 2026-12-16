@echo off
rem ===========================================================================
rem mogen.bat - Ligne de commande de MOGen, avec le Python portable.
rem
rem Emplacement : dossier principal de MOGen, a cote de mogen\ et python\.
rem
rem Usage (invite de commandes ouverte dans le dossier MOGen) :
rem   mogen.bat verifier exemples\EXP001_remplacement-du-joint-de-carter.mogen
rem   mogen.bat verifier mon_document.mogen --detail
rem   mogen.bat generer exemples\EXP001_remplacement-du-joint-de-carter.mogen
rem   (un ancien mon_document.mogen.yaml est encore accepte en lecture)
rem   mogen.bat                  (affiche l'aide)
rem Les chemins de fichiers donnes en argument sont relatifs au dossier
rem courant de l'invite de commandes.
rem
rem Chemins internes : relatifs au dossier de ce fichier (%~dp0).
rem Codes de sortie : 0 = correct, 1 = erreurs dans le document,
rem                   2 = probleme d'utilisation ou d'installation.
rem ===========================================================================
setlocal

rem Console en UTF-8 pour afficher correctement les accents des messages.
chcp 65001 >nul

set "DOSSIER_MOGEN=%~dp0"
set "PYTHON=%DOSSIER_MOGEN%python\python.exe"

if not exist "%PYTHON%" (
    echo Python portable introuvable : "%PYTHON%"
    echo Le dossier "python" doit se trouver a cote de ce fichier .bat.
    set "CODE_RETOUR=2"
    goto fin
)

rem -X utf8 : entrees/sorties de Python en UTF-8 (accents des messages).
"%PYTHON%" -X utf8 "%DOSSIER_MOGEN%mogen\__main__.py" %*
set "CODE_RETOUR=%ERRORLEVEL%"

:fin
rem Pause uniquement en cas de double-clic, pour lire le resultat.
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause

endlocal & exit /b %CODE_RETOUR%
