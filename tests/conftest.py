import os

# Never let tests reach a real central unit, even when app.main is imported.
os.environ["TELETASK_HOST"] = "127.0.0.1"
os.environ["TELETASK_PORT"] = "1"
