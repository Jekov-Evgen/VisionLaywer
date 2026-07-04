# VisionLawyer Telegram bot
FROM python:3.13-slim

# Не пишемо .pyc, не буферизуємо stdout (щоб логи йшли одразу).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Спочатку залежності — краще кешується.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Локальна STT-модель (faster-whisper) — запікаємо у образ, щоб бот працював офлайн
# без доступу до OpenAI whisper. HF_HOME фіксує кеш у образі.
ENV HF_HOME=/opt/models
ARG STT_MODEL=base
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${STT_MODEL}', device='cpu', compute_type='int8')"

# Код застосунку. Індекс (chroma_db) і .env монтуються ззовні (див. docker-compose.yml),
# щоб не роздувати образ 269-МБ індексом і не запікати секрети.
COPY src ./src

CMD ["python", "-m", "visionlawyer.bot"]