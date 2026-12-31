"""Start the local API with the project's demo key and automatic reload."""

import os
from pathlib import Path

import uvicorn


def configure_demo_key():
    if os.environ.get("TRIPWISE_GOOGLE_MAPS_KEY"):
        return
    settings = Path(__file__).resolve().parents[2] / "frontend" / ".env.local"
    if settings.is_file():
        for line in settings.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == "VITE_GOOGLE_MAPS_KEY":
                value = value.strip().strip("'\"")
                if value:
                    os.environ["TRIPWISE_GOOGLE_MAPS_KEY"] = value
                return


if __name__ == "__main__":
    configure_demo_key()
    uvicorn.run("tripwise.api:app", host="127.0.0.1", port=8000, reload=True)
