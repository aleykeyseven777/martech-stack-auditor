FROM python:3.12-slim
WORKDIR /app
COPY api/ api/
COPY connectors/ connectors/
COPY orchestrator/ orchestrator/
COPY tools/ tools/
COPY db/ db/
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" pydantic reportlab "psycopg[binary]"
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
