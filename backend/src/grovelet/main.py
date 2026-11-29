from fastapi import FastAPI

from grovelet import __version__


def create_app() -> FastAPI:
    app = FastAPI(title="Grovelet", version=__version__)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
