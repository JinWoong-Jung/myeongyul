@echo off
setlocal
set "CODE=%~dp0"
set "LIBDIR=%~dp0..\..\p60scratch\packages\mujoco"
if defined MUJOCO_PY_PACKAGE set "LIBDIR=%MUJOCO_PY_PACKAGE%"
set "OUT=%~dp0..\..\p631scratch"
if not exist "%OUT%" mkdir "%OUT%"
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VCROOT=%%i"
call "%VCROOT%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
pushd "%OUT%"
cl /nologo /O2 /EHsc /std:c++17 /openmp /LD /I"%LIBDIR%\include" /I"%LIBDIR%\include\mujoco" "%CODE%physics.cpp" /link /out:physics631.dll
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
