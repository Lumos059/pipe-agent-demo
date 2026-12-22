FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY run.py .
RUN mkdir -p /app/data
ENV WCP_AGENT_HOST=0.0.0.0
ENV WCP_AGENT_PORT=10000
EXPOSE 10000
CMD ["python", "run.py"]
