FROM golang:1.27.4-bookworm@sha256:ce59b41415e2524ae99926fe1f37ce48ba8c194dcbd2a56a65436cdcefa2bd34 AS build
WORKDIR /src
COPY go.mod ./
COPY cmd/target/ ./cmd/target/
RUN CGO_ENABLED=0 GOTOOLCHAIN=local go build -trimpath -buildvcs=false -mod=readonly -o /out/target ./cmd/target

FROM scratch
COPY --from=build /out/target /target
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/target"]
CMD ["-container", "-listen", "0.0.0.0:8080"]
