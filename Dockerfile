FROM python:3.12-slim

WORKDIR /app
COPY health_monitor/ ./health_monitor/
COPY examples/ ./examples/

RUN useradd --create-home appuser
USER appuser

ENTRYPOINT ["python", "-m", "health_monitor"]
CMD ["examples/endpoints.json"]
