import threading
import time

_started = False

def _loop():
    from simulator import simulate
    while True:
        try:
            simulate()
        except Exception as e:
            print("[SCHED] simulate error:", e)
        time.sleep(10)

def start_scheduler():
    global _started
    if _started:
        return
    _started = True
    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    print("[SCHED] Background scheduler started (simulate every 10s)")
