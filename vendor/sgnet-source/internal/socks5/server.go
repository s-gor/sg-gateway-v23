package socks5

import (
    "context"
    "encoding/binary"
    "errors"
    "io"
    "net"

    "github.com/s-gor/sg-net/internal/relay"
)

type StreamOpener interface {
    OpenTCP(context.Context, relay.Address) (net.Conn, error)
}

type Server struct{ opener StreamOpener }

func New(opener StreamOpener) *Server { return &Server{opener: opener} }

func (s *Server) ServeConn(ctx context.Context, c net.Conn) error {
    defer c.Close()
    var h [2]byte
    if _, err := io.ReadFull(c, h[:]); err != nil { return err }
    if h[0] != 5 || h[1] == 0 { return errors.New("socks5: invalid greeting") }
    methods := make([]byte, int(h[1]))
    if _, err := io.ReadFull(c, methods); err != nil { return err }
    ok := false
    for _, m := range methods { if m == 0 { ok = true; break } }
    if !ok { _, _ = c.Write([]byte{5, 0xff}); return errors.New("socks5: no supported auth method") }
    if _, err := c.Write([]byte{5, 0}); err != nil { return err }

    var q [4]byte
    if _, err := io.ReadFull(c, q[:]); err != nil { return err }
    if q[0] != 5 || q[1] != 1 || q[2] != 0 { return errors.New("socks5: CONNECT required") }
    a, err := readAddress(c, q[3])
    if err != nil { return err }
    upstream, err := s.opener.OpenTCP(ctx, a)
    if err != nil { _, _ = c.Write([]byte{5, 5, 0, 1, 0, 0, 0, 0, 0, 0}); return err }
    defer upstream.Close()
    if _, err := c.Write([]byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 0}); err != nil { return err }

    errc := make(chan error, 2)
    go func(){ _, e := io.Copy(upstream, c); errc <- e }()
    go func(){ _, e := io.Copy(c, upstream); errc <- e }()
    select { case <-ctx.Done(): return ctx.Err(); case err := <-errc: return err }
}

func readAddress(r io.Reader, atyp byte) (relay.Address, error) {
    var host string
    switch atyp {
    case 1:
        b := make([]byte, 4); if _, err := io.ReadFull(r, b); err != nil { return relay.Address{}, err }; host = net.IP(b).String()
    case 4:
        b := make([]byte, 16); if _, err := io.ReadFull(r, b); err != nil { return relay.Address{}, err }; host = net.IP(b).String()
    case 3:
        var n [1]byte; if _, err := io.ReadFull(r, n[:]); err != nil { return relay.Address{}, err }; if n[0] == 0 { return relay.Address{}, errors.New("socks5: empty domain") }; b := make([]byte, int(n[0])); if _, err := io.ReadFull(r, b); err != nil { return relay.Address{}, err }; host = string(b)
    default:
        return relay.Address{}, errors.New("socks5: unsupported address type")
    }
    var p [2]byte
    if _, err := io.ReadFull(r, p[:]); err != nil { return relay.Address{}, err }
    port := binary.BigEndian.Uint16(p[:])
    if port == 0 { return relay.Address{}, errors.New("socks5: zero port") }
    return relay.Address{Host: host, Port: port}, nil
}
