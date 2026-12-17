@echo off
rem Puts the original Japanese files back. Drag the game folder onto this file.
set "MODE=--undo"
call "%~dp0xblades_patch.bat" %1
