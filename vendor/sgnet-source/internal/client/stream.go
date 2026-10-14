package client

import (
	"context"
	"errors"
	"io"
	"net"
	"sync"
	"sync/atomic"
	"time"

	"github.com/s-gor/sg-net/internal/protocol"
	"github.com/s-gor/sg-net/internal/relay"
)

// These are local resource limits. SG-Net/1 frames, stream IDs and the
// TLS/device handshake remain identical to the original SG-Net/1 release.
const (
	maxActiveStreams       = 128
	maxReceiveFrames       = 128
	maxReceiveBytes        = 4 << 20
	maxSessionReceiveBytes = 16 << 20
	maxWriteFrameBytes     = 32 << 10
)

var (
	ErrTooManyStreams = errors.New("sgnet: too many concurrent streams")
	ErrSlowReceiver   = errors.New("sgnet: stream receive buffer exhausted")
)

// StreamClient multiplexes independent TCP streams on an authenticated session.
// No slow application reader may block the single TLS frame reader.
type StreamClient struct {
	Conn   *Conn
	next   atomic.Uint32
	once   sync.Once
	mu     sync.Mutex
	streams map[uint32]*logicalConn
	err    error
	buffered atomic.Int64
	evictions atomic.Uint64
}

func NewStreamClient(c *Conn) *StreamClient {
	return &StreamClient{Conn: c, streams: make(map[uint32]*logicalConn)}
}

func (s *StreamClient) reserve(n int) bool {
	if n < 0 || n > maxSessionReceiveBytes {
		return false
	}
	for {
		used := s.buffered.Load()
		if used+int64(n) > maxSessionReceiveBytes {
			return false
		}
		if s.buffered.CompareAndSwap(used, used+int64(n)) {
			return true
		}
	}
}

// SlowReceiverEvictions counts streams closed due to sustained receiver overload.
func (s *StreamClient) SlowReceiverEvictions() uint64 { return s.evictions.Load() }

func (s *StreamClient) release(n int) {
	if n != 0 {
		s.buffered.Add(-int64(n))
	}
}

func (s *StreamClient) OpenTCP(ctx context.Context, address relay.Address) (net.Conn, error) {
	if s.Conn == nil {
		return nil, errors.New("sgnet: nil connection")
	}
	s.once.Do(func() { go s.readLoop() })
	id := s.next.Add(1)
	if id == 0 {
		return nil, errors.New("sgnet: stream IDs exhausted")
	}
	lc := &logicalConn{
		id: id, owner: s, rx: make(chan []byte, maxReceiveFrames),
		closed: make(chan struct{}), opened: make(chan error, 1),
	}
	s.mu.Lock()
	if s.err != nil {
		err := s.err
		s.mu.Unlock()
		return nil, err
	}
	if len(s.streams) >= maxActiveStreams {
		s.mu.Unlock()
		return nil, ErrTooManyStreams
	}
	s.streams[id] = lc
	s.mu.Unlock()

	if err := s.Conn.OpenTCP(id, address); err != nil {
		lc.terminate(false, true)
		return nil, err
	}
	select {
	case err := <-lc.opened:
		if err != nil {
			lc.terminate(false, true)
			return nil, err
		}
		return lc, nil
	case <-ctx.Done():
		lc.terminate(true, true)
		return nil, ctx.Err()
	case <-lc.closed:
		return nil, errors.New("sgnet: stream closed before open completed")
	}
}

func (s *StreamClient) readLoop() {
	for {
		f, err := s.Conn.ReadFrame()
		if err != nil {
			s.fail(err)
			return
		}
		s.mu.Lock()
		lc := s.streams[f.StreamID]
		s.mu.Unlock()
		if lc == nil {
			continue
		}
		switch f.Type {
		case protocol.TypeOpenResult:
			if len(f.Payload) == 1 && f.Payload[0] == protocol.OpenOK {
				lc.openResult(nil)
			} else {
				lc.openResult(errors.New("sgnet: remote TCP open failed"))
			}
		case protocol.TypeData:
			if !lc.deliver(f.Payload) {
				// Evict only the slow stream. The session reader never waits for
				// a full application buffer or for an outgoing TLS write.
				select {
				case <-lc.closed:
					continue
				default:
				}
				s.evictions.Add(1)
				lc.abort(ErrSlowReceiver)
			}
		case protocol.TypeClose:
			lc.remoteClose()
		}
	}
}

func (s *StreamClient) fail(err error) {
	s.mu.Lock()
	s.err = err
	active := make([]*logicalConn, 0, len(s.streams))
	for _, lc := range s.streams {
		active = append(active, lc)
	}
	s.streams = make(map[uint32]*logicalConn)
	s.mu.Unlock()
	for _, lc := range active {
		lc.openResult(err)
		lc.setTerminalError(err)
		lc.remoteClose()
	}
}

func (s *StreamClient) remove(id uint32) {
	s.mu.Lock()
	delete(s.streams, id)
	s.mu.Unlock()
}

type logicalConn struct {
	id       uint32
	owner    *StreamClient
	rx       chan []byte
	closed   chan struct{}
	opened   chan error
	openOnce sync.Once
	once     sync.Once

	mu       sync.Mutex
	readMu   sync.Mutex
	pending  []byte
	pendingBytes int // queued + currently being read, protected by mu
	terminalErr error
}

// The session-wide counter is reserved before buffering. A single oversized or
// stalled TCP stream cannot exhaust the process or stall unrelated streams.
func (l *logicalConn) deliver(payload []byte) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	select {
	case <-l.closed:
		return false
	default:
	}
	if len(payload) > maxReceiveBytes-l.pendingBytes || !l.owner.reserve(len(payload)) {
		return false
	}
	select {
	case l.rx <- payload:
		l.pendingBytes += len(payload)
		return true
	default:
		l.owner.release(len(payload))
		return false
	}
}

func (l *logicalConn) Read(p []byte) (int, error) {
	l.readMu.Lock()
	defer l.readMu.Unlock()
	if len(p) == 0 {
		return 0, nil
	}
	for {
		l.mu.Lock()
		if len(l.pending) > 0 {
			n := copy(p, l.pending)
			l.pending = l.pending[n:]
			l.pendingBytes -= n
			l.owner.release(n)
			l.mu.Unlock()
			return n, nil
		}
		l.mu.Unlock()

		// Drain buffered data before reporting EOF on TypeClose. Selecting a
		// closed channel and a ready rx in one select could silently lose bytes.
		select {
		case data := <-l.rx:
			l.mu.Lock()
			l.pending = data
			l.mu.Unlock()
			continue
		default:
		}
		select {
		case data := <-l.rx:
			l.mu.Lock()
			l.pending = data
			l.mu.Unlock()
		case <-l.closed:
			// A last frame may have arrived just before the close signal.
			select {
			case data := <-l.rx:
				l.mu.Lock()
				l.pending = data
				l.mu.Unlock()
				continue
			default:
				return 0, l.endError()
			}
		}
	}
}

// Writes are chunked to avoid injecting a multi-megabyte frame into the
// shared TLS writer and to preserve the SG-Net/1 payload limit.
func (l *logicalConn) Write(p []byte) (int, error) {
	select {
	case <-l.closed:
		return 0, net.ErrClosed
	default:
	}
	written := 0
	for len(p) > 0 {
		select {
		case <-l.closed:
			return written, net.ErrClosed
		default:
		}
		n := len(p)
		if n > maxWriteFrameBytes {
			n = maxWriteFrameBytes
		}
		if err := l.owner.Conn.WriteFrame(protocol.Frame{Type: protocol.TypeData, StreamID: l.id, Payload: p[:n]}); err != nil {
			return written, err
		}
		written += n
		p = p[n:]
	}
	return written, nil
}

func (l *logicalConn) Close() error {
	l.setTerminalError(net.ErrClosed)
	// Application CLOSE must precede a new OPEN on this shared TLS channel.
	if l.terminate(false, true) {
		return l.owner.Conn.WriteFrame(protocol.Frame{Type: protocol.TypeClose, StreamID: l.id})
	}
	return nil
}

func (l *logicalConn) setTerminalError(err error) {
	l.mu.Lock()
	if l.terminalErr == nil {
		l.terminalErr = err
	}
	l.mu.Unlock()
}

func (l *logicalConn) endError() error {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.terminalErr != nil {
		return l.terminalErr
	}
	return io.EOF
}

func (l *logicalConn) abort(err error) {
	l.setTerminalError(err)
	l.terminate(true, true)
}

// terminate removes only one stream. Remote FIN keeps already buffered bytes
// readable, whereas a local abort discards them and frees the memory budget.
func (l *logicalConn) terminate(notifyPeer, discard bool) bool {
	didClose := false
	l.once.Do(func() {
		didClose = true
		l.owner.remove(l.id)
		l.mu.Lock()
		close(l.closed)
		if discard {
			released := len(l.pending)
			l.pending = nil
			for {
				select {
				case data := <-l.rx:
					released += len(data)
				default:
					l.pendingBytes -= released
					l.owner.release(released)
					l.mu.Unlock()
					if notifyPeer {
						// Never write synchronously from the TLS reader loop.
						go func() {
							_ = l.owner.Conn.WriteFrame(protocol.Frame{Type: protocol.TypeClose, StreamID: l.id})
						}()
					}
					return
				}
			}
		}
		l.mu.Unlock()
	})
	return didClose
}

func (l *logicalConn) remoteClose() {
	l.terminate(false, false)
}

func (l *logicalConn) openResult(err error) {
	l.openOnce.Do(func() { l.opened <- err })
}

func (l *logicalConn) LocalAddr() net.Addr  { return dummyAddr("sgnet-local") }
func (l *logicalConn) RemoteAddr() net.Addr { return dummyAddr("sgnet-remote") }
func (l *logicalConn) SetDeadline(time.Time) error { return nil }
func (l *logicalConn) SetReadDeadline(time.Time) error { return nil }
func (l *logicalConn) SetWriteDeadline(time.Time) error { return nil }

type dummyAddr string
func (d dummyAddr) Network() string { return "sgnet" }
func (d dummyAddr) String() string { return string(d) }
