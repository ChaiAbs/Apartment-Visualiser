# Lets an older start command ("uvicorn main:app") run the new app.
from app.main import app  # noqa: F401
