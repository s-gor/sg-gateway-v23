package main

import (
    "context"
    "crypto/tls"
    "crypto/x509"
    "encoding/base64"
    "encoding/json"
    "errors"
    "flag"
    "log"
    "net"
    "os"
    "os/signal"
    "syscall"
    "time"

    sgclient "github.com/s-gor/sg-net/internal/client"
    "github.com/s-gor/sg-net/internal/session"
    "github.com/s-gor/sg-net/internal/socks5"
    "github.com/s-gor/sg-net/internal/transport"
)

type config struct {
    Listen       string `json:"listen"`
    Server       string `json:"server"`
    ServerName   string `json:"server_name"`
    DeviceID     string `json:"device_id"`
    SecretBase64 string `json:"secret_base64"`
    CAFile       string `json:"ca_file"`
}

func (c config) validate() error {
    if c.Listen == "" { return errors.New("listen is required") }
    if c.Server == "" { return errors.New("server is required") }
    if c.ServerName == "" { return errors.New("server_name is required") }
    if c.DeviceID == "" { return errors.New("device_id is required") }
    if c.SecretBase64 == "" { return errors.New("secret_base64 is required") }
    return nil
}

func main() {
    p := flag.String("config", "sgnet-client.json", "config path")
    flag.Parse()
    b, e := os.ReadFile(*p); if e != nil { log.Fatal(e) }
    var c config
    if e = json.Unmarshal(b, &c); e != nil { log.Fatal(e) }
    if e = c.validate(); e != nil { log.Fatal(e) }
    secret, e := base64.StdEncoding.DecodeString(c.SecretBase64)
    if e != nil || len(secret) < 32 { log.Fatal("invalid secret_base64: need at least 32 bytes") }
    roots, _ := x509.SystemCertPool(); if roots == nil { roots = x509.NewCertPool() }
    if c.CAFile != "" {
        pem, e := os.ReadFile(c.CAFile); if e != nil { log.Fatal(e) }
        if !roots.AppendCertsFromPEM(pem) { log.Fatal("invalid CA file") }
    }
    tc := &tls.Config{MinVersion: tls.VersionTLS13, MaxVersion: tls.VersionTLS13, ServerName: c.ServerName, RootCAs: roots, NextProtos: []string{transport.ALPN}}
    dialCtx, cancelDial := context.WithTimeout(context.Background(), 15*time.Second)
    defer cancelDial()
    conn, e := sgclient.Dial(dialCtx, c.Server, tc, session.Credentials{DeviceID: c.DeviceID, Secret: secret})
    if e != nil { log.Fatal(e) }
    defer conn.Close()
    streams := sgclient.NewStreamClient(conn)
    proxy := socks5.New(streams)
    ln, e := net.Listen("tcp", c.Listen); if e != nil { log.Fatal(e) }
    defer ln.Close()
    log.Printf("SG-Net SOCKS5 listening on %s via %s", c.Listen, c.Server)
    ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
    defer cancel()
    go func(){ <-ctx.Done(); _ = ln.Close() }()
    for {
        nc, e := ln.Accept()
        if e != nil { if ctx.Err() != nil { return }; log.Printf("accept: %v", e); continue }
        go func(){ if e := proxy.ServeConn(ctx, nc); e != nil { log.Printf("SOCKS session: %v", e) } }()
    }
}
