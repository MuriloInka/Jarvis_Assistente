@echo off
rem Liga o Jarvis escondido, só escutando (igual ao início do Windows). Diga "Bom dia, Jarvis" para acordar.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" jarvis.py --dormindo
