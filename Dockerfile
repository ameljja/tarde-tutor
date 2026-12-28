FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

WORKDIR /app

# Dependencies first, so that a change in the code does not install them again.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY README.md LICENSE ./
COPY src ./src
COPY data/public ./data/public
RUN uv sync --locked --no-dev

# Saved questions go to /db when TUTOR_DB points there.
RUN useradd --system tutor && mkdir /db && chown tutor /db
USER tutor

EXPOSE 8000
CMD [".venv/bin/uvicorn", "--factory", "tarde_tutor.api:create_app", "--host", "0.0.0.0", "--port", "8000"]
