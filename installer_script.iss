[Setup]
AppName=YGO Tools by Sholshy
AppVersion=1.1.0
AppPublisher=Subarashii Academy
DefaultDirName={autopf}\YGO Tools
DefaultGroupName=YGO Tools
OutputDir=.\Output
OutputBaseFilename=YGOTools_Installer
SetupIconFile=app_icon.ico
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
; Asegúrate de que la ruta apunte a la carpeta donde PyInstaller generó el ejecutable y sus archivos
Source: "dist\YGO_Tools\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\YGO Tools"; Filename: "{app}\YGO_Tools.exe"; IconFilename: "{app}\_internal\app_icon.ico"
Name: "{autodesktop}\YGO Tools"; Filename: "{app}\YGO_Tools.exe"; IconFilename: "{app}\_internal\app_icon.ico"

[Run]
Filename: "{app}\YGO_Tools.exe"; Description: "Ejecutar YGO Tools"; Flags: nowait postinstall skipifsilent
