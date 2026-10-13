package server

import (
 "net"
 "sync"
)

// streamWrites bounds in-flight downstream data independently for each
// stream. Frames already own their payload after protocol.ReadFrame.
type streamWrites struct {
 mu sync.Mutex
 depth int
 byID map[uint32]*streamWriter
}
type streamWriter struct {
 conn net.Conn
 data chan []byte
 done chan struct{}
 once sync.Once
}
func newStreamWrites(depth int)*streamWrites {
 if depth<1 {depth=1}
 return &streamWrites{depth:depth,byID:make(map[uint32]*streamWriter)}
}
func (q *streamWrites)add(id uint32,conn net.Conn,onFailure func()) {
 w:=&streamWriter{conn:conn,data:make(chan []byte,q.depth),done:make(chan struct{})}
 q.mu.Lock()
 old:=q.byID[id]
 q.byID[id]=w
 q.mu.Unlock()
 if old!=nil {old.once.Do(func(){close(old.done);old.conn.Close()})}
 go func(){
  for {
   select {
   case <-w.done: return
   default:
   }
   select {
   case <-w.done: return
   case p:=<-w.data:
    select {case <-w.done:return;default:}
    if err:=writeTCPFull(conn,p);err!=nil {
     q.mu.Lock()
     active:=q.byID[id]==w
     if active {delete(q.byID,id)}
     q.mu.Unlock()
     w.once.Do(func(){close(w.done);conn.Close()})
     if active {onFailure()}
     return
    }
   }
  }
 }()
}
// send never waits for remote TCP writes; a full queue closes only that stream.
// Caller is responsible for notifying the peer when send returns false.
func(q *streamWrites)send(id uint32,conn net.Conn,p []byte)bool{
 q.mu.Lock()
 defer q.mu.Unlock()
 w:=q.byID[id]
 if w==nil||w.conn!=conn{return false}
 select {case <-w.done:return false;default:}
 select {case w.data<-p:return true;default:return false}
}
func(q *streamWrites)close(id uint32,conn net.Conn){
 q.mu.Lock()
 w:=q.byID[id]
 if w!=nil&&w.conn==conn {delete(q.byID,id)}
 q.mu.Unlock()
 if w!=nil&&w.conn==conn {w.once.Do(func(){close(w.done);w.conn.Close()})}
}
func(q *streamWrites)closeAll(){
 q.mu.Lock()
 all:=make([]*streamWriter,0,len(q.byID))
 for _,w:=range q.byID {all=append(all,w)}
 clear(q.byID)
 q.mu.Unlock()
 for _,w:=range all {w.once.Do(func(){close(w.done);w.conn.Close()})}
}
