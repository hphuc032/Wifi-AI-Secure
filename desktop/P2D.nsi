Unicode True
ManifestDPIAware true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"
!define PRODUCT "WiFi-AI Secure P2D"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\WiFiAISecureP2D"
Name "${PRODUCT}"
OutFile "${STAGE}\WiFi-AI Secure P2D 0.3.0 Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\WiFi-AI Secure P2D"
SetCompressor /FINAL zlib
BrandingText "P2D  |  EXPERIMENTAL"
!define MUI_ICON "${STAGE}\p2d.ico"
!define MUI_UNICON "${STAGE}\p2d.ico"
!define MUI_WELCOMEPAGE_TITLE "WiFi-AI Secure P2D"
!define MUI_WELCOMEPAGE_TEXT "Bản thử nghiệm dành cho Windows x64.$\r$\n$\r$\nDashboard và dịch vụ chạy trên máy này. Không cần cài Python. Không thu lưu lượng WiFi.$\r$\n$\r$\nChế độ XGBoost cần gói AWID3 riêng đã được cấp quyền. Bộ cài không chứa mô hình hoặc dữ liệu mạng riêng tư."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\WiFi-AI Secure P2D.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"
!insertmacro MUI_LANGUAGE "English"

Function .onInit
    StrCpy $LANGUAGE 1066
    ${IfNot} ${RunningX64}
        MessageBox MB_OK "Windows x64 required." /SD IDOK
        Abort
    ${EndIf}
FunctionEnd

Section "P2D"
    SetShellVarContext current
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\WiFi-AI Secure P2D"
    IfFileExists "$INSTDIR\*.*" 0 fresh
    MessageBox MB_OK "Thư mục cài đặt đã tồn tại. Hãy gỡ bản P2D cũ trước khi cài lại." /SD IDOK
    Abort
fresh:
    SetOutPath "$INSTDIR"
    File "${STAGE}\WiFi-AI Secure P2D.exe"
    File "${STAGE}\p2d.py"
    File "${STAGE}\README.txt"
    SetOutPath "$INSTDIR\.streamlit"
    File "${STAGE}\.streamlit\config.toml"
    SetOutPath "$INSTDIR\runtime"
    File /r /x *.pkl /x *.csv /x *.whl /x test /x tests "${STAGE}\runtime\*"
    SetOutPath "$INSTDIR\src"
    File /r /x *.pkl /x *.csv /x *.whl /x test /x tests "${STAGE}\src\*"
    SetOutPath "$INSTDIR\scripts"
    File "${STAGE}\scripts\awid3_demo.py"
    SetOutPath "$INSTDIR"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    CreateShortcut "$DESKTOP\WiFi-AI Secure P2D.lnk" "$INSTDIR\WiFi-AI Secure P2D.exe"
    CreateShortcut "$SMPROGRAMS\WiFi-AI Secure P2D.lnk" "$INSTDIR\WiFi-AI Secure P2D.exe"
    WriteRegStr HKCU "${KEY}" "DisplayName" "WiFi-AI Secure P2D"
    WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\WiFi-AI Secure P2D.exe"
    WriteRegStr HKCU "${KEY}" "DisplayVersion" "0.3.0"
    WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Function un.onInit
    StrCpy $LANGUAGE 1066
    System::Call 'kernel32::OpenMutexW(i 0x100000,i 0,w "Local\WiFiAISecureP2D") p.r0'
    StrCmp $0 0 done
    MessageBox MB_OK "Đóng WiFi-AI Secure P2D trước khi gỡ cài đặt." /SD IDOK
    Abort
done:
FunctionEnd

Section "Uninstall"
    SetShellVarContext current
    StrCmp $INSTDIR "$LOCALAPPDATA\Programs\WiFi-AI Secure P2D" +2
    Abort
    Delete "$DESKTOP\WiFi-AI Secure P2D.lnk"
    Delete "$SMPROGRAMS\WiFi-AI Secure P2D.lnk"
    DeleteRegKey HKCU "${KEY}"
    !include "${STAGE}\installed.nsh"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
SectionEnd
