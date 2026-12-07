; Instalador de GlobTune para Windows (Inno Setup 6).
;
; Lo compila build_windows.ps1 después de «flet build windows»:
;   ISCC.exe /DVersion=1.0.0 /DOrigen=dist\GlobTune-1.0.0 /DExe=GlobTune.exe /DSalida=dist instalador\GlobTune.iss
;
; Se puede instalar solo para el usuario (sin permisos de administrador) o para todos. Asocia los
; espectáculos (.globtune) y los paquetes (.gtpack) a GlobTune y, si se instala para todos, puede abrir
; el firewall de Windows en redes privadas para el control remoto desde el celular. Al desinstalar no
; se borran los espectáculos, los registros ni los ajustes del usuario.

#ifndef Version
  #define Version "1.0.0"
#endif
#ifndef Origen
  #define Origen "..\dist\GlobTune-" + Version
#endif
#ifndef Exe
  #define Exe "GlobTune.exe"
#endif
#ifndef Salida
  #define Salida "..\dist"
#endif

#define Nombre "GlobTune"
#define Autor "Dev_Dayuuu"
#define ReglaFirewall "GlobTune (control remoto)"

[Setup]
AppId={{54BBD487-9FCF-411D-84EB-9A37849E5D64}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher={#Autor}
AppCopyright=(c) 2026 {#Autor}
VersionInfoVersion={#Version}
VersionInfoDescription=Instalador de {#Nombre}
DefaultDirName={autopf}\{#Nombre}
DefaultGroupName={#Nombre}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Salida}
OutputBaseFilename={#Nombre}-{#Version}-instalador
SetupIconFile=..\src\assets\icon.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Nombre} {#Version}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"
Name: "firewall"; Description: "Permitir el control remoto desde el celular (firewall de Windows, solo redes privadas)"; GroupDescription: "Red:"; Check: IsAdminInstallMode

[Files]
Source: "{#Origen}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Nombre}"; Filename: "{app}\{#Exe}"; Comment: "Efectos de sonido para eventos en vivo"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Exe}"; Tasks: escritorio

[Registry]
; Espectáculos (.globtune)
Root: HKA; Subkey: "Software\Classes\.globtune"; ValueType: string; ValueName: ""; ValueData: "GlobTune.Espectaculo"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\GlobTune.Espectaculo"; ValueType: string; ValueName: ""; ValueData: "Espectáculo de GlobTune"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\GlobTune.Espectaculo\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#Exe},0"
Root: HKA; Subkey: "Software\Classes\GlobTune.Espectaculo\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#Exe}"" ""%1"""
; Paquetes para llevar a otra PC (.gtpack)
Root: HKA; Subkey: "Software\Classes\.gtpack"; ValueType: string; ValueName: ""; ValueData: "GlobTune.Paquete"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\GlobTune.Paquete"; ValueType: string; ValueName: ""; ValueData: "Paquete de GlobTune"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\GlobTune.Paquete\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#Exe},0"
Root: HKA; Subkey: "Software\Classes\GlobTune.Paquete\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#Exe}"" ""%1"""

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#ReglaFirewall}"""; Flags: runhidden; Tasks: firewall
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#ReglaFirewall}"" dir=in action=allow program=""{app}\{#Exe}"" enable=yes profile=private protocol=TCP localport=8765-8774"; Flags: runhidden; StatusMsg: "Configurando el firewall para el control remoto..."; Tasks: firewall
Filename: "{app}\{#Exe}"; Description: "Abrir {#Nombre}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#ReglaFirewall}"""; Flags: runhidden; RunOnceId: "QuitarFirewall"; Check: IsAdminInstallMode
