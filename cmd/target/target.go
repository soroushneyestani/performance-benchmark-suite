package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"regexp"
	"strconv"
	"sync/atomic"
)

const (
	serviceVersion = "0.1.0"
	tokenHeader    = "X-Benchmark-Token"
	maxSeed        = 2147483647
	maxBody        = 1024
	maxActiveWork  = 32
)

var fixtureName = regexp.MustCompile(`^[A-Za-z0-9_.-]{1,128}$`)

type target struct {
	token    []byte
	requests atomic.Uint64
	active   chan struct{}
}

type fixtureRequest struct {
	Seed    *int64 `json:"seed"`
	Fixture string `json:"fixture"`
}

type fixtureResponse struct {
	Seed    int64  `json:"seed"`
	Fixture string `json:"fixture"`
	Digest  string `json:"digest"`
}

func newTarget(token string) *target {
	return &target{token: []byte(token), active: make(chan struct{}, maxActiveWork)}
}

func (t *target) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if subtle.ConstantTimeCompare([]byte(r.Header.Get(tokenHeader)), t.token) != 1 {
		writeError(w, http.StatusForbidden, "invalid_token")
		return
	}
	if r.URL.RawQuery != "" || r.URL.EscapedPath() != r.URL.Path {
		writeError(w, http.StatusBadRequest, "invalid_path")
		return
	}
	method := http.MethodGet
	switch r.URL.Path {
	case "/health", "/stats", "/failure":
	case "/work":
		method = http.MethodPost
	default:
		writeError(w, http.StatusNotFound, "unknown_path")
		return
	}
	if r.Method != method {
		w.Header().Set("Allow", method)
		writeError(w, http.StatusMethodNotAllowed, "invalid_method")
		return
	}
	switch r.URL.Path {
	case "/health":
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "version": serviceVersion})
	case "/stats":
		writeJSON(w, http.StatusOK, map[string]uint64{"requests": t.requests.Load()})
	default:
		t.serveWorkload(w, r)
	}
}

func (t *target) serveWorkload(w http.ResponseWriter, r *http.Request) {
	select {
	case t.active <- struct{}{}:
		defer func() { <-t.active }()
	default:
		writeError(w, http.StatusTooManyRequests, "target_busy")
		return
	}
	t.requests.Add(1)
	if r.URL.Path == "/failure" {
		writeError(w, http.StatusServiceUnavailable, "controlled_failure")
		return
	}
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		writeError(w, http.StatusUnsupportedMediaType, "expected_json")
		return
	}

	r.Body = http.MaxBytesReader(w, r.Body, maxBody)
	decoder := json.NewDecoder(r.Body)
	decoder.DisallowUnknownFields()
	var input fixtureRequest
	err = decoder.Decode(&input)
	if err == nil {
		if next := decoder.Decode(new(json.RawMessage)); next != io.EOF {
			err = next
			if next == nil {
				err = errors.New("unexpected second JSON value")
			}
		}
	}
	var tooLarge *http.MaxBytesError
	if errors.As(err, &tooLarge) {
		writeError(w, http.StatusRequestEntityTooLarge, "body_too_large")
		return
	}
	if err != nil || input.Seed == nil || *input.Seed < 0 || *input.Seed > maxSeed || !fixtureName.MatchString(input.Fixture) {
		writeError(w, http.StatusBadRequest, "invalid_fixture")
		return
	}
	writeJSON(w, http.StatusOK, fixtureResponse{
		Seed: *input.Seed, Fixture: input.Fixture, Digest: digestFixture(*input.Seed, input.Fixture),
	})
}

func digestFixture(seed int64, fixture string) string {
	input := []byte(strconv.FormatInt(seed, 10) + ":" + fixture)
	var hexDigest [sha256.Size * 2]byte
	for range 16 {
		sum := sha256.Sum256(input)
		hex.Encode(hexDigest[:], sum[:])
		input = hexDigest[:]
	}
	return string(hexDigest[:])
}

func writeError(w http.ResponseWriter, status int, code string) {
	writeJSON(w, status, map[string]string{"error": code})
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}
