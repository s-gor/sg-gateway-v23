package server

import (
	"net"
	"sync"
	"sync/atomic"
)

// Limits apply to each authenticated TLS session, not to individual clients
// globally. Frames and the peer wire format are unchanged from SG-Net/1.
const maxSessionQueuedWriteBytes = 16 << 20

// streamWrites makes each TCP destination an independent bounded writer.
// A stalled downstream socket can close its own stream, but it never blocks
// the TLS reader or consumes unbounded memory.
type streamWrites struct {
	mu    sync.Mutex
	depth int
	byID  map[uint32]*streamWriter
	bytes atomic.Int64 // includes queued and currently-writing data
}

type streamWriter struct {
	conn net.Conn
	data chan []byte
	done chan struct{}
	once sync.Once
}

func newStreamWrites(depth int) *streamWrites {
	if depth < 1 {
		depth = 1
	}
	return &streamWrites{
		depth: depth,
		byID: make(map[uint32]*streamWriter),
	}
}

func (q *streamWrites) reserve(n int) bool {
	if n < 0 || n > maxSessionQueuedWriteBytes {
		return false
	}
	for {
		used := q.bytes.Load()
		if used+int64(n) > maxSessionQueuedWriteBytes {
			return false
		}
		if q.bytes.CompareAndSwap(used, used+int64(n)) {
			return true
		}
	}
}

func (q *streamWrites) release(n int) {
	if n > 0 {
		q.bytes.Add(-int64(n))
	}
}

// stop closes a writer and frees every queued (not currently writing) buffer.
// Its caller must not hold q.mu. Concurrent stop calls are idempotent.
func (q *streamWrites) stop(w *streamWriter) {
	w.once.Do(func() {
		close(w.done)
		_ = w.conn.Close()
	})
	for {
		select {
		case p := <-w.data:
			q.release(len(p))
		default:
			return
		}
	}
}

func (q *streamWrites) add(id uint32, conn net.Conn, onFailure func()) {
	w := &streamWriter{
		conn: conn,
		data: make(chan []byte, q.depth),
		done: make(chan struct{}),
	}
	q.mu.Lock()
	old := q.byID[id]
	q.byID[id] = w
	q.mu.Unlock()
	if old != nil {
		q.stop(old)
	}
	go func() {
		defer q.stop(w)
		for {
			select {
			case <-w.done:
				return
			default:
			}
			select {
			case <-w.done:
				return
			case p := <-w.data:
				select {
				case <-w.done:
					q.release(len(p))
					return
				default:
				}
				err := writeTCPFull(conn, p)
				q.release(len(p))
				if err != nil {
					q.mu.Lock()
					active := q.byID[id] == w
					if active {
						delete(q.byID, id)
					}
					q.mu.Unlock()
					if active {
						onFailure()
					}
					return
				}
			}
		}
	}()
}

// send never waits for a slow destination. If the per-stream queue or the
// aggregate per-session budget is exhausted the caller closes only this stream.
func (q *streamWrites) send(id uint32, conn net.Conn, p []byte) bool {
	q.mu.Lock()
	defer q.mu.Unlock()
	w := q.byID[id]
	if w == nil || w.conn != conn {
		return false
	}
	select {
	case <-w.done:
		return false
	default:
	}
	if !q.reserve(len(p)) {
		return false
	}
	select {
	case w.data <- p:
		return true
	default:
		q.release(len(p))
		return false
	}
}

func (q *streamWrites) close(id uint32, conn net.Conn) {
	q.mu.Lock()
	w := q.byID[id]
	if w != nil && w.conn == conn {
		delete(q.byID, id)
	} else {
		w = nil
	}
	q.mu.Unlock()
	if w != nil {
		q.stop(w)
	}
}

func (q *streamWrites) closeAll() {
	q.mu.Lock()
	all := make([]*streamWriter, 0, len(q.byID))
	for _, w := range q.byID {
		all = append(all, w)
	}
	clear(q.byID)
	q.mu.Unlock()
	for _, w := range all {
		q.stop(w)
	}
}
