FROM python:3.11-slim
WORKDIR /app
COPY . /app
EXPOSE 8015
CMD ["python", "-m", "app.server"]
