@echo off
rem Live log viewer: newest session under data\, follows new ones. Read-only, safe during a run.
cd /d "%~dp0"
start "" pythonw bench\monitor.py %*
