FROM python:3.12-slim
WORKDIR /app
COPY requirements-plus.txt .
RUN python -m pip install --no-cache-dir -r requirements-plus.txt
COPY workstrand.py check_jev.py acceptance.py server.py VERSION ./
COPY backend/ backend/
COPY dist/index.html dist/index.html
ENV SERVER=fastapi AGENT_RUNTIME=microsoft PYTHONDONTWRITEBYTECODE=1
CMD ["python","server.py"]
