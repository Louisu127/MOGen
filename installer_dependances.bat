@echo off
rem ===========================================================================
rem installer_dependances.bat - Installe les bibliotheques Python de MOGen
rem dans le Python portable (dossier python\).
rem
rem Emplacement : dossier principal de MOGen, a cote de requirements.txt.
rem
rem Usage (double-clic ou invite de commandes) :
rem   installer_dependances.bat
rem   installer_dependances.bat --proxy http://proxy.exemple:8080
rem Les arguments eventuels sont transmis tels quels a pip (proxy, etc.).
rem
rem A relancer apres chaque mise a jour de requirements.txt : les
rem bibliotheques deja presentes ne sont pas reinstallees.
rem
rem Chemins : tout est relatif au dossier de ce fichier (%~dp0).
rem Pas de droits administrateur : les bibliotheques sont copiees dans
rem python\Lib\site-packages, qui appartient a l'utilisateur.
rem ===========================================================================
setlocal

rem Console en UTF-8 pour afficher correctement les accents eventuels.
chcp 65001 >nul

set "DOSSIER_MOGEN=%~dp0"
set "PYTHON=%DOSSIER_MOGEN%python\python.exe"
set "EXIGENCES=%DOSSIER_MOGEN%requirements.txt"

if not exist "%PYTHON%" (
    echo Python portable introuvable : "%PYTHON%"
    echo Le dossier "python" doit se trouver a cote de ce fichier .bat.
    set "CODE_RETOUR=1"
    goto fin
)
if not exist "%EXIGENCES%" (
    echo Fichier introuvable : "%EXIGENCES%"
    set "CODE_RETOUR=1"
    goto fin
)

rem Force l'installation DANS le Python portable : si un pip.ini ou une
rem variable d'environnement imposait --user, les bibliotheques partiraient
rem dans %%APPDATA%% et MOGen ne serait plus autonome.
set "PIP_USER=0"

echo Installation des dependances de MOGen...
echo.
"%PYTHON%" -X utf8 -m pip install --disable-pip-version-check -r "%EXIGENCES%" %*
set "CODE_RETOUR=%ERRORLEVEL%"
echo.

if not "%CODE_RETOUR%"=="0" (
    echo ECHEC de l'installation. Causes frequentes :
    echo  - pas d'acces a Internet, ou proxy d'entreprise : relancer avec
    echo    installer_dependances.bat --proxy http://adresse:port
    echo  - pip absent du Python portable.
    goto fin
)

rem Verification : chaque bibliotheque doit pouvoir etre importee.
"%PYTHON%" -X utf8 -c "import ruamel.yaml, PySide6, docx, docxtpl, PIL, babel; print('ruamel.yaml', ruamel.yaml.__version__, ': OK'); print('PySide6', PySide6.__version__, ': OK'); print('python-docx, docxtpl, Pillow : OK'); print('Babel', babel.__version__, ': OK (traductions)')"
set "CODE_RETOUR=%ERRORLEVEL%"
if "%CODE_RETOUR%"=="0" (
    echo.
    echo Installation terminee.
)

:fin
rem Pause uniquement en cas de double-clic, pour lire le resultat.
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause

endlocal & exit /b %CODE_RETOUR%
