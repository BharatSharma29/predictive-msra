FROM python:3-slim

WORKDIR /usr/src/app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 1000 --create-home --shell /usr/sbin/nologin msdda

COPY src ./src

USER msdda

CMD ["python3", "-u", "src/task.py"]
