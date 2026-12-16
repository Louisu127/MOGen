@echo off
rem ===========================================================================
rem traductions.bat - Fichiers de traduction de MOGen (D72).
rem
rem Emplacement : dossier principal de MOGen, a cote de mogen\ et python\.
rem
rem Usage (invite de commandes ouverte dans le dossier MOGen) :
rem   traductions.bat extraire     met les fichiers a jour d'apres le code
rem                                (nouveaux textes ajoutes, a traduire)
rem   traductions.bat editer       ouvre mogen\traductions\en\interface.ts
rem                                dans Qt Linguist (textes de l'interface)
rem   traductions.bat compiler     produit les fichiers lus par MOGen
rem                                (interface.qm et LC_MESSAGES\mogen.mo)
rem   traductions.bat verifier     liste ce qui reste a traduire
rem   traductions.bat ajouter de   cree une nouvelle langue (ici l'allemand)
rem
rem Cycle apres une modification du code : extraire, traduire (Qt Linguist
rem pour interface.ts ; Poedit ou un editeur de texte pour
rem LC_MESSAGES\mogen.po), compiler, puis lancer_tests.bat.
rem
rem Outils utilises : lupdate, lrelease et linguist (fournis avec
rem PySide6-Essentials) et Babel (requirements.txt). Rien a installer en
rem dehors du Python portable ; pas de droits administrateur.
rem Chemins : relatifs au dossier de ce fichier (%~dp0).
rem Codes de sortie : 0 = correct, 1 = textes a traduire (verifier),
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

"%PYTHON%" -X utf8 "%DOSSIER_MOGEN%outils\traductions.py" %*
set "CODE_RETOUR=%ERRORLEVEL%"

:fin
rem Pause uniquement en cas de double-clic, pour lire le resultat.
echo %CMDCMDLINE% | find /i "%~nx0" >nul && pause

endlocal & exit /b %CODE_RETOUR%
