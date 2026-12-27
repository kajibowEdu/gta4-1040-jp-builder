@echo off
rem Build GTAIV_1040_JapaneseFont.asi (x86) with Visual Studio 2019/2022 or Build Tools.
rem Needs the "Desktop development with C++" workload (MSVC v14x x86/x64 tools).
setlocal
set "HERE=%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" (
  echo vswhere.exe not found. Install Visual Studio 2022 Build Tools with the C++ workload.
  exit /b 1
)
set "VSDIR="
"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath > "%TEMP%\jp1040_vsdir.txt"
set /p VSDIR=<"%TEMP%\jp1040_vsdir.txt"
del "%TEMP%\jp1040_vsdir.txt" >nul 2>nul
echo Using Visual Studio: %VSDIR%
if not defined VSDIR (
  echo MSVC x86/x64 build tools not found.
  exit /b 1
)
call "%VSDIR%\VC\Auxiliary\Build\vcvars32.bat" >nul
if errorlevel 1 exit /b 1
if not exist "%HERE%build" mkdir "%HERE%build"
pushd "%HERE%build"
cl /nologo /LD /O2 /MT /W4 /EHsc /utf-8 /D_CRT_SECURE_NO_WARNINGS /Brepro "%HERE%GTAIV_1040_JapaneseFont.cpp" /Fe:GTAIV_1040_JapaneseFont.asi /link /OPT:REF /OPT:ICF /Brepro
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" exit /b %RC%
echo Built: %HERE%build\GTAIV_1040_JapaneseFont.asi
