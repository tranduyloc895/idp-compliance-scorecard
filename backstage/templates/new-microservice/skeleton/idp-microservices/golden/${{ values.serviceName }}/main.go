package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"sync/atomic"
	"syscall"
	"time"
)

const serviceName = "${{ values.serviceName }}"

type responsePayload struct {
	Service string `json:"service"`
	Status  string `json:"status"`
}

func newHandler(name string) http.Handler {
	var totalRequests atomic.Uint64
	var healthRequests atomic.Uint64

	mux := http.NewServeMux()

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		totalRequests.Add(1)
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(responsePayload{
			Service: name,
			Status:  "ok",
		})
	})

	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		totalRequests.Add(1)
		healthRequests.Add(1)
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(responsePayload{
			Service: name,
			Status:  "ok",
		})
	})

	mux.HandleFunc("/metrics", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		fmt.Fprintf(w, "# HELP golden_up Service availability gauge (1 = up)\n")
		fmt.Fprintf(w, "# TYPE golden_up gauge\n")
		fmt.Fprintf(w, "golden_up{service=%q} 1\n", name)
		fmt.Fprintf(w, "# HELP golden_http_requests_total Total HTTP requests served\n")
		fmt.Fprintf(w, "# TYPE golden_http_requests_total counter\n")
		fmt.Fprintf(w, "golden_http_requests_total{service=%q,endpoint=\"all\"} %d\n", name, totalRequests.Load())
		fmt.Fprintf(w, "golden_http_requests_total{service=%q,endpoint=\"health\"} %d\n", name, healthRequests.Load())
	})

	return mux
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}

	srv := &http.Server{
		Addr:              ":" + port,
		Handler:           newHandler(serviceName),
		ReadHeaderTimeout: 5 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	go func() {
		log.Printf("%s listening on :%s", serviceName, port)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("server error: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
}
