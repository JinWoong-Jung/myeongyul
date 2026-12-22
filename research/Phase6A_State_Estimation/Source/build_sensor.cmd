@echo off
setlocal
set "LIBDIR=%~1"
if "%LIBDIR%"=="" set "LIBDIR=%~dp0..\..\p60scratch\packages\mujoco"
if not exist "%LIBDIR%\include\mujoco\mujoco.h" if not exist "%LIBDIR%\include\mujoco\mujoco\mujoco.h" exit /b 2
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VCROOT=%%i"
call "%VCROOT%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
pushd "%~dp0legacy"
cl /nologo /O2 /EHsc /std:c++17 /openmp /LD /I"%LIBDIR%\include" /I"%LIBDIR%\include\mujoco" sensor_plant.cpp /link /out:sensor_plant.dll
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
