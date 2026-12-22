FROM python:3.13-alpine

ENV PYTHONUNBUFFERED=1

RUN apk add --no-cache ffmpeg

COPY app/requirements.txt /opt/app/requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: -r /opt/app/requirements.txt

COPY app/ /opt/app/
WORKDIR /opt/app

CMD ["python", "main.py"]
