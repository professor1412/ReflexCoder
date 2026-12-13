FROM python:3.13-slim
RUN pip install --no-cache-dir pytest==8.4.2 fastapi==0.168.0 httpx==0.29.0 langchain-core==1.9.4
COPY runner.py /runner.py
WORKDIR /work
USER 65534:65534
ENTRYPOINT ["timeout", "-k", "1"]
