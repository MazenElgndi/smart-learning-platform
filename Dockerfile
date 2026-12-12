FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV MEMORY_HOST=0.0.0.0 MEMORY_PORT=8765 MEMORY_DATA_DIR=/app/data
EXPOSE 8765
CMD ["python", "-m", "memory_os.main"]
