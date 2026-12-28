# Runs submitted code. Nothing else belongs in this image.
FROM docker.io/library/python:3.13-slim
# Common packages, so that code which imports them can be tested.
RUN pip install --no-cache-dir numpy==2.3.5 requests==2.32.5
COPY runner.py /runner.py
USER 65534:65534
WORKDIR /
ENTRYPOINT ["python", "-I", "-B", "/runner.py"]
