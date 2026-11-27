FROM arm64v8/golang:1.20-alpine
ENV sourcesdir /go/src/github.com/microservices-demo/user/
ENV MONGO_HOST mytestdb:27017
ENV HATEAOS user
ENV USER_DATABASE mongodb

COPY . ${sourcesdir}
RUN apk update
RUN apk add git
RUN wget https://github.com/Masterminds/glide/releases/download/v0.13.1/glide-v0.13.1-linux-arm64.tar.gz && tar -zxvf glide-v0.13.1-linux-arm64.tar.gz && mv ./linux-arm64/glide /usr/local/bin/

RUN cd ${sourcesdir} && glide install

RUN cd ${sourcesdir} && go mod init
RUN cd ${sourcesdir} && go mod tidy
RUN cd ${sourcesdir} && go mod vendor
RUN cd ${sourcesdir} && go install

ENTRYPOINT user
EXPOSE 8084
