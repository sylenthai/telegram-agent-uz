FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils util-linux tesseract-ocr tesseract-ocr-uzb tesseract-ocr-rus tesseract-ocr-eng && apt-get clean
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py dialogue.py brain.py privacy.py media.py flash.py worker.py ./
CMD ["python", "worker.py"]
