from . import server

app = server(8000)
print("Demo app on http://127.0.0.1:8000  (Ctrl+C to stop)")
try:
    app.serve_forever()
except KeyboardInterrupt:
    pass
