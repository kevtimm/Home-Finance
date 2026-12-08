ARG BUILD_FROM
FROM ${BUILD_FROM}

RUN apk add --no-cache tzdata
COPY requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY app /opt/finance/app
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
