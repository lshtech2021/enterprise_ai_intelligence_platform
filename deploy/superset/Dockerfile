FROM apache/superset:latest

USER root
# The upstream image is intentionally lean and does not ship a PostgreSQL
# driver for the metadata database.
RUN uv pip install --python /app/.venv/bin/python psycopg2-binary==2.9.10
USER superset
