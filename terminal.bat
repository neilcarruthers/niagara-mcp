@echo off
rem Opens a command prompt in this folder with the project Python active.
rem In it, "python" means the copy in .venv, so commands are short:
rem     python bacnet_client.py whois
cd /d "%~dp0"
title niagara-mcp
cmd /k ".venv\Scripts\activate.bat"
