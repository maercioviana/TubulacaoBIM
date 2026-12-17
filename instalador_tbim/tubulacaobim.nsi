; SPDX-License-Identifier: GPL-3.0-or-later
; Instalador por usuário (sem senha de administrador). Gerado por construir.py.
Unicode true
!include "MUI2.nsh"

!define NOME "TubulacaoBIM"
!define CHAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\TubulacaoBIM"

Name "${NOME} ${VERSAO}"
OutFile "${SAIDA}"
; pasta fixa, sem página de escolha: o desinstalador nunca apaga pastas do usuário
InstallDir "$LOCALAPPDATA\Programs\TubulacaoBIM"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ICON "${ORIGEM}\tubulacaobim.ico"
!define MUI_UNICON "${ORIGEM}\tubulacaobim.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\TubulacaoBIM.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o TubulacaoBIM"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${ORIGEM}\licencas\GPL-3.0.txt"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

Section "Programa"
  ; reinstalação: apaga só as pastas que pertencem ao programa
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\licencas"
  RMDir /r "$INSTDIR\manual"
  SetOutPath "$INSTDIR"
  File /r "${ORIGEM}\*.*"
  WriteUninstaller "$INSTDIR\desinstalar.exe"

  CreateShortCut "$SMPROGRAMS\${NOME}.lnk" "$INSTDIR\TubulacaoBIM.exe"
  CreateShortCut "$SMPROGRAMS\${NOME} - Manual.lnk" "$INSTDIR\manual\Manual_TubulacaoBIM.pdf"
  CreateShortCut "$DESKTOP\${NOME}.lnk" "$INSTDIR\TubulacaoBIM.exe"

  WriteRegStr HKCU "${CHAVE}" "DisplayName" "${NOME}"
  WriteRegStr HKCU "${CHAVE}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${CHAVE}" "DisplayIcon" "$INSTDIR\tubulacaobim.ico"
  WriteRegStr HKCU "${CHAVE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CHAVE}" "UninstallString" '"$INSTDIR\desinstalar.exe"'
  WriteRegStr HKCU "${CHAVE}" "QuietUninstallString" '"$INSTDIR\desinstalar.exe" /S'
  WriteRegDWORD HKCU "${CHAVE}" "EstimatedSize" ${TAMANHO}
  WriteRegDWORD HKCU "${CHAVE}" "NoModify" 1
  WriteRegDWORD HKCU "${CHAVE}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  ; só arquivos do programa. Projetos e dados em %APPDATA%\TubulacaoBIM não são tocados.
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\licencas"
  RMDir /r "$INSTDIR\manual"
  Delete "$INSTDIR\TubulacaoBIM.exe"
  Delete "$INSTDIR\tubulacaobim.ico"
  Delete "$INSTDIR\codigo-fonte.zip"
  Delete "$INSTDIR\desinstalar.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NOME}.lnk"
  Delete "$SMPROGRAMS\${NOME} - Manual.lnk"
  Delete "$DESKTOP\${NOME}.lnk"
  DeleteRegKey HKCU "${CHAVE}"
SectionEnd
