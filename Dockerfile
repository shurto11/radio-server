FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt install -y \
    icecast2 \
    ffmpeg \
    cmake \
    build-essential \
    git \
    libsoapysdr-dev \
    soapysdr-tools \
    soapysdr-module-hackrf \
    nginx \
    python3 \
    python3-pip \
    python3-flask \
    && rm -rf /var/lib/apt/lists/*

# rx_toolsのビルド
RUN git clone https://github.com/rxseger/rx_tools.git /root/tools/rx_tools && \
    cd /root/tools/rx_tools && \
    mkdir build && cd build && \
    cmake .. && make && make install

# nginxの設定
RUN printf 'server {\n\
    listen 80 default_server;\n\
    listen [::]:80 default_server;\n\
    server_name _;\n\
\n\
    location / {\n\
        proxy_pass http://127.0.0.1:8080;\n\
        proxy_set_header Host $host;\n\
        proxy_set_header X-Real-IP $remote_addr;\n\
    }\n\
\n\
    location /radio {\n\
        proxy_pass http://127.0.0.1:8000/radio;\n\
        proxy_set_header Host $host;\n\
        proxy_buffering off;\n\
    }\n\
}\n' > /etc/nginx/sites-available/default

# Icecast2設定
COPY icecast.xml /etc/icecast2/icecast.xml

# アプリをコピー
RUN mkdir -p /root/radio-ui
COPY server.py /root/radio-ui/server.py

EXPOSE 80 8000

CMD service icecast2 start && \
    service nginx start && \
    cd /root/radio-ui && python3 server.py
