FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PULSE_DATA=/var/lib/pulsepress
WORKDIR /app
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends fonts-noto-cjk \
    && useradd --create-home --uid 10001 pulse && mkdir -p /var/lib/pulsepress && chown pulse /var/lib/pulsepress
COPY requirements.txt .
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi && pip install --no-cache-dir -r requirements.txt
COPY --chown=pulse:pulse *.py ./
COPY --chown=pulse:pulse static static
COPY --chown=pulse:pulse writing writing
COPY --chown=pulse:pulse artwork artwork
COPY --chown=pulse:pulse migrations migrations
USER pulse
EXPOSE 8765
CMD ["python", "main.py"]
