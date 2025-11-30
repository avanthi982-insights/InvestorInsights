# scheduler.py
import schedule
import time
import os
from threading import Thread

def run_update():
    print("Starting NSE data refresh...")
    os.system("python prepare_nse_data_full.py")
    print("NSE data refresh finished.")

def start_scheduler():
    # run once at start (optional)
    # run_update()
    schedule.every(90).days.do(run_update)
    print("Scheduler started (every ~90 days).")
    while True:
        schedule.run_pending()
        time.sleep(10)

def start_in_thread():
    t = Thread(target=start_scheduler, daemon=True)
    t.start()
    return t
