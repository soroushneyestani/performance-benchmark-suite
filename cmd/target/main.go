package main

import (
	"context"
	"encoding/hex"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

const (
	containerAddress = "0.0.0.0:8080"
	containerHealth  = "http://127.0.0.1:8080/health"
	targetLifetime   = 15 * time.Minute
)

func main() {
	address := flag.String("listen", "127.0.0.1:0", "literal loopback address to bind (port 0 selects a free port)")
	container := flag.Bool("container", false, "allow the container-internal listener configured by Compose")
	probe := flag.Bool("probe", false, "check health from inside the target container")
	flag.Parse()

	token := os.Getenv("BENCH_TOKEN")
	if flag.NArg() != 0 || !validToken(token) {
		fmt.Fprintln(os.Stderr, "target requires BENCH_TOKEN set to 32–128 hexadecimal characters")
		os.Exit(1)
	}
	if *probe {
		if err := probeHealth(token); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if !allowedListener(*address, *container) {
		fmt.Fprintln(os.Stderr, "target listen address must use literal loopback or the fixed Compose listener")
		os.Exit(1)
	}

	signals, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(signals, targetLifetime)
	defer cancel()
	if err := serve(ctx, *address, token); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func validToken(token string) bool {
	if len(token) < 32 || len(token) > 128 {
		return false
	}
	_, err := hex.DecodeString(token)
	return err == nil
}

func allowedListener(address string, container bool) bool {
	if container {
		return address == containerAddress
	}
	host, port, err := net.SplitHostPort(address)
	if err != nil || (host != "127.0.0.1" && host != "::1") {
		return false
	}
	_, err = strconv.ParseUint(port, 10, 16)
	return err == nil
}

func serve(ctx context.Context, address, token string) error {
	listener, err := net.Listen("tcp", address)
	if err != nil {
		return fmt.Errorf("listen: %w", err)
	}
	server := &http.Server{
		Handler:           newTarget(token),
		ReadHeaderTimeout: 2 * time.Second,
		ReadTimeout:       3 * time.Second,
		WriteTimeout:      3 * time.Second,
		IdleTimeout:       5 * time.Second,
		MaxHeaderBytes:    4096,
	}
	done := make(chan error, 1)
	go func() {
		done <- server.Serve(listener)
	}()
	fmt.Printf("READY http://%s\n", listener.Addr())

	select {
	case err := <-done:
		return err
	case <-ctx.Done():
		shutdown, cancel := context.WithTimeout(context.Background(), 4*time.Second)
		defer cancel()
		if err := server.Shutdown(shutdown); err != nil {
			return err
		}
		if err := <-done; !errors.Is(err, http.ErrServerClosed) {
			return err
		}
		return nil
	}
}

func probeHealth(token string) error {
	request, err := http.NewRequest(http.MethodGet, containerHealth, nil)
	if err != nil {
		return err
	}
	request.Header.Set(tokenHeader, token)
	client := &http.Client{
		Transport: &http.Transport{DisableKeepAlives: true},
		Timeout:   time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	response, err := client.Do(request)
	if err != nil {
		return fmt.Errorf("health probe: %w", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		return fmt.Errorf("health probe received HTTP %d", response.StatusCode)
	}
	return nil
}
