Askboard - the Tally program
======================================

This program sends your TallyPrime data (ledgers, ledger groups, stock items, vouchers and their entries and
items) to your Askboard workspace, at most every 15 minutes. It only reads from Tally.

Before you start
----------------
1. In TallyPrime press F1, then Settings, then Connectivity (Advanced Configuration in some releases), and let
   TallyPrime act as Both or Server on port 9000.
2. Keep this computer on and TallyPrime open with the company loaded.

Run it with Python
------------------
1. Install Python 3.9 or later from python.org (tick "Add Python to PATH").
2. Unzip this folder anywhere, for example C:\AskboardTally.
3. Open a Command Prompt in that folder and run:

       python askboard_tally.py

   It sends at once, then every 15 minutes. Close the window to stop it. "python askboard_tally.py --once" sends
   one time and stops (handy for Windows Task Scheduler).

Build a single .exe (optional)
------------------------------
On the same computer, with Python installed:

       pip install pyinstaller
       pyinstaller --onefile askboard_tally.py

The program is written to dist\askboard_tally.exe. Keep config.json in the same folder as the .exe.

The key
-------
config.json holds a key for this one connection, so don't pass it around. Downloading the program again from the
connection makes a new key and stops this one.
