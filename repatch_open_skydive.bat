@echo off
python -I -X utf8 "%~dp0repatch_open_skydive.py" %*
echo exit=%errorlevel%
pause
