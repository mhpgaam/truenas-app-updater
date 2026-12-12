FROM python:3-alpine

# tzdata: the time zones of the Schedule page.
RUN apk add --no-cache tzdata

# The official TrueNAS API client, at the release it was tested with. It is not on PyPI.
ARG API_CLIENT=TS-25.10.8
RUN pip install --no-cache-dir \
    https://github.com/truenas/api_client/archive/refs/tags/${API_CLIENT}.tar.gz

# An unprivileged user, owning the directory the settings are kept in.
RUN adduser -D -H -u 568 updater && mkdir /data && chown updater /data
WORKDIR /app
COPY truenas_app_updater ./truenas_app_updater
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

USER updater
VOLUME /data
EXPOSE 8927
ENTRYPOINT ["python3", "-m", "truenas_app_updater"]
CMD ["--port", "8927", "--data", "/data"]
