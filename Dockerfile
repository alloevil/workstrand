FROM python:3.12-slim
WORKDIR /app
COPY requirements-plus.txt .
RUN python -m pip install --no-cache-dir -r requirements-plus.txt
COPY workstrand.py deepfusion.py owl_bridge.py check_jev.py acceptance.py runtime_agent.py runtime_pi.mjs fusion.py server.py enhanced.py memory_engine.py intelligence.py office.py probe.py ./
COPY dist/index.html dist/index.html
ENV SERVER=fastapi AGENT_RUNTIME=microsoft PYTHONDONTWRITEBYTECODE=1
CMD ["python","server.py"]
