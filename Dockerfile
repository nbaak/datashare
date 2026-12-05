FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY --chown=1000:1000 app/ /app/
RUN install -d -o 1000 -g 1000 /data

USER 1000:1000
EXPOSE 8888
# app.py shuts down cleanly on KeyboardInterrupt
STOPSIGNAL SIGINT
CMD ["python3", "app.py", "--data", "/data"]
