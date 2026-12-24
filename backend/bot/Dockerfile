FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV BOT_CONFIG=/data/bot_config.json
VOLUME ["/data"]
EXPOSE 8080
CMD ["python", "bot.py"]
