# This is the baseimage used by msdda project
# All common installations should be done in this image
FROM python:3

WORKDIR /usr/src/app

COPY . .

RUN pip install -r requirements.txt

#Install Cron
RUN apt-get update
RUN apt-get -y install cron
# Create the non-root user required by MS-DDA components
RUN useradd --create-home --shell /usr/sbin/nologin msdda \
    && chown -R msdda:msdda /usr/src/app
