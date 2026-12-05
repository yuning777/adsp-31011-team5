FROM gcr.io/google.com/cloudsdktool/google-cloud-cli:slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-requests \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY download_tlc.py .
CMD ["python3", "download_tlc.py"]
