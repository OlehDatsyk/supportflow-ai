@echo off
rem =====================================================================
rem  SupportFlow AI - Windows Startup Script
rem  Was made by Oleh Datsyk
rem
rem  This file is intentionally tiny. It relaunches the real startup
rem  logic (in "_run_windows.bat") inside "cmd /k", which keeps this
rem  window open no matter what happens next - including a crash or a
rem  parse error inside the real script. That guarantees you will always
rem  be able to read whatever it printed, instead of the window flashing
rem  and closing before you can see anything.
rem =====================================================================
title SupportFlow AI - Startup
cmd /k call "%~dp0_run_windows.bat"
