FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

ENV MEM0_API_URL=http://mem0:8080
ENV MEM0_USER_ID=user
ENV PORT=8000

EXPOSE 8000

CMD ["python", "server.py"]
