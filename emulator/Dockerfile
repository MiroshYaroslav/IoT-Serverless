FROM python:3.12-slim

WORKDIR /app
COPY emulator/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt && rm requirements.txt
COPY emulator ./emulator
CMD ["python", "emulator/emulator.py"]
