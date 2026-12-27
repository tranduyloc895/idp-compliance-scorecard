# Multi-stage Go 1.26 distroless nonroot Dockerfile (Golden Path — D3).
# Runs cleanly under readOnlyRootFilesystem: true, runAsNonRoot: true (UID 65532), capabilities.drop: [ALL].
FROM golang:1.26-alpine AS build

WORKDIR /src
COPY go.mod ./
COPY main.go main_test.go ./

RUN CGO_ENABLED=0 go test -v ./... && \
    CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/server .

FROM gcr.io/distroless/static-debian12:nonroot

COPY --from=build /out/server /server

USER nonroot:nonroot
EXPOSE 8080

ENTRYPOINT ["/server"]
