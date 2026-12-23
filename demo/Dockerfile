# DEMO ONLY: MariaDB runs inside the web container, so all data is lost on every restart or redeploy.
# For real use, deploy with render.yaml and an external MySQL database.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends mariadb-server && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY wsgi.py demo/start.sh ./
CMD ["sh", "start.sh"]
