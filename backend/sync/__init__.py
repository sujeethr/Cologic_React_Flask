"""Temporary sync code: keeps CoLo's test data in step with the systems the field team still uses, until CoLo replaces them.

* Live (the .NET app): CoLo takes only inventory and the orders (with their delivery status). Live's trips are ignored;
  orders keep live's trip number as a plain reference.  -> catchup.py, replay.py (+ total_sync.py helpers, master_etl.py)
* The field team's Google Sheet: every trip, replayed on the Trip Board.  -> trip_sheet.py (read), trip_board.py (replay)
Run from backend/ with `venv\\Scripts\\python.exe -X utf8 -m sync.run …` (see run.py); runs are logged in inventory.sync_history.
Nothing in the app calls this package.
Delete the folder when CoLo goes live.
"""
