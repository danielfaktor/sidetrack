# All the tools that bench.py compares. How to run it: docs/comparison.md
FROM debian:trixie-slim
RUN apt-get update -q && apt-get install -yq --no-install-recommends flac sox mpg123 python3-mutagen python3-numpy \
    ffmpeg lame vorbis-tools opus-tools mp3val jdupes python3-venv curl ca-certificates && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/beets && /opt/beets/bin/pip install -q --no-cache-dir beets==2.15.0 && ln -s /opt/beets/bin/beet /usr/local/bin/beet
RUN curl -fsSL -o /usr/local/bin/czkawka_cli https://github.com/qarmin/czkawka/releases/download/12.0.2/linux_czkawka_cli_x86_64 && chmod 755 /usr/local/bin/czkawka_cli
