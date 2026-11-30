FROM jpksn/msdda-baseimage:0.0.1

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --create-home --shell /usr/sbin/nologin msdda

WORKDIR /app
ENV PYTHONPATH=/app/src

COPY requirements.txt .

RUN python3 -m pip install --no-cache-dir -r requirements.txt

ENV CMDSTAN=/opt/cmdstan-2.36.0

RUN python3 -c "import cmdstanpy; cmdstanpy.install_cmdstan(dir='/opt', version='2.36.0', cores=2)"

# Recompile Prophet's Stan model using the installed CmdStan version
RUN mkdir -p /tmp/prophet-build \
    && cp /usr/local/lib/python3.11/site-packages/prophet/stan_model/prophet.stan /tmp/prophet-build/ \
    && cd /opt/cmdstan-2.36.0 \
    && make /tmp/prophet-build/prophet \
    && cp /tmp/prophet-build/prophet /usr/local/lib/python3.11/site-packages/prophet/stan_model/prophet_model.bin \
    && chmod 755 /usr/local/lib/python3.11/site-packages/prophet/stan_model/prophet_model.bin \
    && rm -rf /tmp/prophet-build


RUN rm -rf /usr/local/lib/python3.11/site-packages/prophet/stan_model/cmdstan-2.33.1

RUN chown -R msdda:msdda /opt/cmdstan-2.36.0

COPY --chown=msdda:msdda . .

USER msdda

CMD ["python3", "-u", "task.py"]
