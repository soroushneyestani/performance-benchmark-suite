package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

const testToken = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

func TestListenerBoundary(t *testing.T) {
	for _, tt := range []struct {
		address   string
		container bool
		allowed   bool
	}{
		{"127.0.0.1:0", false, true},
		{"[::1]:65535", false, true},
		{"127.0.0.1:65536", false, false},
		{"0.0.0.0:8080", false, false},
		{"localhost:8080", false, false},
		{"192.0.2.9:80", false, false},
		{"0.0.0.0:8080", true, true},
		{"0.0.0.0:9000", true, false},
		{"192.0.2.9:8080", true, false},
	} {
		if got := allowedListener(tt.address, tt.container); got != tt.allowed {
			t.Errorf("allowedListener(%q, %v) = %v, want %v", tt.address, tt.container, got, tt.allowed)
		}
	}
}

func TestTokenValidation(t *testing.T) {
	for _, token := range []string{testToken, strings.Repeat("0", 128)} {
		if !validToken(token) {
			t.Error("rejected valid hexadecimal token length", len(token))
		}
	}
	for _, token := range []string{"", testToken + "0", testToken + "zz", strings.Repeat("0", 130)} {
		if validToken(token) {
			t.Error("accepted invalid token")
		}
	}
}

func TestDigestFixture(t *testing.T) {
	for _, tt := range []struct {
		seed    int64
		fixture string
		want    string
	}{
		{3, "preview-v1", "6df3dc35b0b27d538618758b64e8358c112aeb8c0da115715bad2a4a3a558205"},
		{maxSeed, strings.Repeat("A", 128), "4d484a8f20a87665faeecd48d29bf9cdfd00011749f72b74e1dddb44765889a0"},
		{0, "a", "9e7644ae398a2c5bf50f98dba23d401416708adc1b195f6f7276152e7e0da0f0"},
	} {
		if got := digestFixture(tt.seed, tt.fixture); got != tt.want {
			t.Errorf("digestFixture(%d, %q) = %s, want %s", tt.seed, tt.fixture, got, tt.want)
		}
	}
}

func TestHTTPContract(t *testing.T) {
	server := httptest.NewServer(newTarget(testToken))
	defer server.Close()
	for _, tt := range []struct {
		method string
		path   string
		token  string
		body   string
		status int
		json   string
	}{
		{"GET", "/health", "", "", 403, `{"error":"invalid_token"}`},
		{"GET", "/health", testToken, "", 200, `{"status":"ok","version":"0.1.0"}`},
		{"GET", "/stats", testToken, "", 200, `{"requests":0}`},
		{"GET", "/work", testToken, "", 405, `{"error":"invalid_method"}`},
		{"GET", "/work/", testToken, "", 404, `{"error":"unknown_path"}`},
		{"GET", "/failure?other=1", testToken, "", 400, `{"error":"invalid_path"}`},
		{"POST", "/work", testToken, `{"seed":3,"fixture":"preview-v1"}`, 200, `{"seed":3,"fixture":"preview-v1","digest":"6df3dc35b0b27d538618758b64e8358c112aeb8c0da115715bad2a4a3a558205"}`},
		{"GET", "/failure", testToken, "", 503, `{"error":"controlled_failure"}`},
		{"GET", "/stats", testToken, "", 200, `{"requests":2}`},
	} {
		req, err := http.NewRequest(tt.method, server.URL+tt.path, strings.NewReader(tt.body))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set(tokenHeader, tt.token)
		req.Header.Set("Content-Type", "application/json")
		resp, err := server.Client().Do(req)
		if err != nil {
			t.Fatal(err)
		}
		var body json.RawMessage
		err = json.NewDecoder(resp.Body).Decode(&body)
		resp.Body.Close()
		if err != nil {
			t.Fatal(err)
		}
		if resp.StatusCode != tt.status || string(body) != tt.json {
			t.Errorf("%s %s: got %d %s, want %d %s", tt.method, tt.path, resp.StatusCode, body, tt.status, tt.json)
		}
		if got := resp.Header.Get("Cache-Control"); got != "no-store" {
			t.Errorf("%s %s Cache-Control = %q, want no-store", tt.method, tt.path, got)
		}
	}
}

func TestInvalidWorkloads(t *testing.T) {
	h := newTarget(testToken)
	for _, tt := range []struct {
		name      string
		mediaType string
		body      string
		status    int
	}{
		{"missing content type", "", `{"seed":1,"fixture":"a"}`, 415},
		{"missing seed", "application/json", `{"fixture":"a"}`, 400},
		{"null seed", "application/json", `{"seed":null,"fixture":"a"}`, 400},
		{"string seed", "application/json", `{"seed":"1","fixture":"a"}`, 400},
		{"fractional seed", "application/json", `{"seed":1.5,"fixture":"a"}`, 400},
		{"negative seed", "application/json", `{"seed":-1,"fixture":"a"}`, 400},
		{"seed overflow", "application/json", `{"seed":2147483648,"fixture":"a"}`, 400},
		{"missing fixture", "application/json", `{"seed":1}`, 400},
		{"invalid fixture", "application/json", `{"seed":1,"fixture":"a?b"}`, 400},
		{"non-ASCII fixture", "application/json", `{"seed":1,"fixture":"آزمایش"}`, 400},
		{"oversized fixture", "application/json", `{"seed":1,"fixture":"` + strings.Repeat("a", 129) + `"}`, 400},
		{"unknown field", "application/json", `{"seed":1,"fixture":"a","extra":true}`, 400},
		{"malformed JSON", "application/json", `{"seed":1,"fixture":`, 400},
		{"multiple values", "application/json", `{"seed":1,"fixture":"a"} {}`, 400},
		{"oversized body", "application/json", `{"seed":1,"fixture":"` + strings.Repeat("a", maxBody) + `"}`, 413},
	} {
		t.Run(tt.name, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodPost, "/work", strings.NewReader(tt.body))
			req.Header.Set(tokenHeader, testToken)
			req.Header.Set("Content-Type", tt.mediaType)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, req)
			if w.Code != tt.status {
				t.Fatalf("status = %d, want %d: %s", w.Code, tt.status, w.Body.String())
			}
		})
	}
}

func TestWorkLimit(t *testing.T) {
	h := newTarget(testToken)
	for range maxActiveWork {
		h.active <- struct{}{}
	}
	req := httptest.NewRequest(http.MethodGet, "/failure", nil)
	req.Header.Set(tokenHeader, testToken)
	w := httptest.NewRecorder()
	h.ServeHTTP(w, req)
	if w.Code != http.StatusTooManyRequests || h.requests.Load() != 0 {
		t.Fatalf("busy target: got status %d with %d admitted requests", w.Code, h.requests.Load())
	}
}

func TestConcurrentRequestCount(t *testing.T) {
	h := newTarget(testToken)
	var group sync.WaitGroup
	for range 20 {
		group.Go(func() {
			req := httptest.NewRequest(http.MethodGet, "/failure", nil)
			req.Header.Set(tokenHeader, testToken)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, req)
			if w.Code != http.StatusServiceUnavailable {
				t.Errorf("concurrent request received unexpected status %d", w.Code)
			}
		})
	}
	group.Wait()
	if got := h.requests.Load(); got != 20 {
		t.Fatalf("admitted requests = %d, want 20", got)
	}
}
