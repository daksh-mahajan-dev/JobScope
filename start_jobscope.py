"""Optional launcher that opens the browser when the local server is ready."""
import threading
import time
import urllib.request
import webbrowser
URL="http://127.0.0.1:8000"
def alive():
    try:
        with urllib.request.urlopen(URL+"/api/config",timeout=.4) as response:
            return response.status==200
    except OSError:return False
def open_when_ready():
    for _ in range(40):
        if alive():
            webbrowser.open(URL);return
        time.sleep(.25)
if __name__=="__main__":
    if alive():
        webbrowser.open(URL)
    else:
        from main import app
        import uvicorn
        threading.Thread(target=open_when_ready,daemon=True).start()
        uvicorn.run(app,host="127.0.0.1",port=8000)
