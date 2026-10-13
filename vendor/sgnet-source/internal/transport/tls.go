package transport

import (
	"crypto/tls"
	"crypto/x509"
)

const ALPN = "sg-net/1"

func ServerTLSConfig(cert tls.Certificate) *tls.Config { return &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13, MaxVersion: tls.VersionTLS13, NextProtos: []string{ALPN}} }
func ClientTLSConfig(name string, roots *x509.CertPool) *tls.Config { return &tls.Config{ServerName:name, RootCAs:roots, MinVersion:tls.VersionTLS13, MaxVersion:tls.VersionTLS13, NextProtos: []string{ALPN}} }
