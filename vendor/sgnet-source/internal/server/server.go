package server

import("crypto/tls";"errors";"net";"sync";"time";"github.com/s-gor/sg-net/internal/protocol";"github.com/s-gor/sg-net/internal/relay";"github.com/s-gor/sg-net/internal/session";"github.com/s-gor/sg-net/internal/transport")
type Credential struct{Secret []byte;Revoked bool}
type Config struct{Listen string;TLS *tls.Config;Credentials map[string]Credential;MaxStreams int;DialTimeout time.Duration}
type Server struct{cfg Config;mu sync.RWMutex}
func New(cfg Config)*Server{if cfg.MaxStreams<=0{cfg.MaxStreams=128};if cfg.DialTimeout<=0{cfg.DialTimeout=10*time.Second};return &Server{cfg:cfg}}
func(s *Server)ReplaceCredentials(c map[string]Credential){s.mu.Lock();defer s.mu.Unlock();s.cfg.Credentials=c}
func(s *Server)lookup(id string)([]byte,bool,bool){s.mu.RLock();defer s.mu.RUnlock();c,ok:=s.cfg.Credentials[id];return c.Secret,c.Revoked,ok}
func(s *Server)Serve(l net.Listener)error{for{c,e:=l.Accept();if e!=nil{return e};go s.Handle(c)}}
func(s *Server)Handle(c net.Conn)error{defer c.Close();tc,ok:=c.(*tls.Conn);if !ok{return errors.New("sgnet: TLS required")};if e:=tc.Handshake();e!=nil{return e};st:=tc.ConnectionState();if st.NegotiatedProtocol!=transport.ALPN{return errors.New("sgnet: required ALPN not negotiated")};binding,e:=st.ExportKeyingMaterial("EXPORTER-SG-NET-1",nil,32);if e!=nil{return e};return s.handleProtected(c,binding)}
func(s *Server)handleProtected(c net.Conn,binding []byte)error{if len(binding)==0{return errors.New("sgnet: missing TLS binding")};if _,e:=session.ServerHandshake(c,s.lookup,binding);e!=nil{return e};return s.serveFrames(c)}
func(s *Server)serveFrames(c net.Conn)error{var wmu,smmu sync.Mutex;streams:=map[uint32]net.Conn{};pending:=map[uint32]uint64{};var nextPending uint64;closed:=false;queues:=newStreamWrites(128);write:=func(f protocol.Frame)error{
 wmu.Lock();defer wmu.Unlock()
 if err:=c.SetWriteDeadline(time.Now().Add(60*time.Second));err!=nil{return err}
 err:=protocol.WriteFrame(c,f)
 _=c.SetWriteDeadline(time.Time{})
 if err!=nil {_=c.Close()}
 return err
};defer func(){smmu.Lock();defer smmu.Unlock();closed=true;queues.closeAll();for _,x:=range streams{x.Close()}}();for{f,e:=protocol.ReadFrame(c);if e!=nil{return e};switch f.Type{case protocol.TypePing:if e=write(protocol.Frame{Type:protocol.TypePong,StreamID:f.StreamID,Payload:f.Payload});e!=nil{return e};case protocol.TypeOpen:
a,_,x:=relay.DecodeAddress(f.Payload);if x!=nil{return x}
id:=f.StreamID
smmu.Lock()
_,alreadyPending:=pending[id]
_,alreadyOpen:=streams[id]
atLimit:=closed||len(streams)+len(pending)>=s.cfg.MaxStreams||alreadyPending||alreadyOpen
var ticket uint64;if !atLimit {nextPending++;ticket=nextPending;pending[id]=ticket}
smmu.Unlock()
if atLimit {if e=write(protocol.Frame{Type:protocol.TypeOpenResult,StreamID:id,Payload:[]byte{protocol.OpenFailed}});e!=nil{return e};continue}
go func(){
 d:=net.Dialer{Timeout:s.cfg.DialTimeout}
 nc,dialErr:=d.Dial("tcp",net.JoinHostPort(a.Host,portString(a.Port)))
 smmu.Lock()
 activeTicket,stillPending:=pending[id]
 allowed:=stillPending&&activeTicket==ticket&&!closed
 if allowed {delete(pending,id)}
 if dialErr==nil&&allowed {streams[id]=nc;queues.add(id,nc,func(){smmu.Lock();if streams[id]==nc{delete(streams,id)};smmu.Unlock();nc.Close();_ = write(protocol.Frame{Type:protocol.TypeClose,StreamID:id})})}
 smmu.Unlock()
 if !allowed {if nc!=nil{nc.Close()};return}
 if dialErr!=nil {_=write(protocol.Frame{Type:protocol.TypeOpenResult,StreamID:id,Payload:[]byte{protocol.OpenFailed}});return}
 if err:=write(protocol.Frame{Type:protocol.TypeOpenResult,StreamID:id,Payload:[]byte{protocol.OpenOK}});err!=nil{
 smmu.Lock();if streams[id]==nc{delete(streams,id)};smmu.Unlock();queues.close(id,nc);nc.Close();return
 }
 go func(id uint32,nc net.Conn){
 buf:=make([]byte,32*1024)
 for {
 n,rerr:=nc.Read(buf)
 if n>0 {if write(protocol.Frame{Type:protocol.TypeData,StreamID:id,Payload:buf[:n]})!=nil {nc.Close();return}}
 if rerr!=nil{
 smmu.Lock();if streams[id]==nc{delete(streams,id)};smmu.Unlock()
 queues.close(id,nc);nc.Close();_ = write(protocol.Frame{Type:protocol.TypeClose,StreamID:id});return
 }
 }
 }(id,nc)
}()
case protocol.TypeData:
 smmu.Lock();target:=streams[f.StreamID];smmu.Unlock()
 if target==nil {continue}
 // Downstream writes are handled by a bounded per-stream worker. The session
 // read loop must never wait for a slow remote socket.
 if !queues.send(f.StreamID, target, f.Payload) {
  smmu.Lock()
  if streams[f.StreamID]==target {delete(streams,f.StreamID)}
  smmu.Unlock()
  queues.close(f.StreamID,target)
  target.Close()
  if e=write(protocol.Frame{Type:protocol.TypeClose,StreamID:f.StreamID});e!=nil{return e}
 }
case protocol.TypeClose:
 smmu.Lock();target:=streams[f.StreamID];delete(streams,f.StreamID);delete(pending,f.StreamID);smmu.Unlock()
 if target!=nil {queues.close(f.StreamID,target);target.Close()}
case protocol.TypeDatagram:a,n,x:=relay.DecodeAddress(f.Payload);if x!=nil{return x};u,er:=net.DialTimeout("udp",net.JoinHostPort(a.Host,portString(a.Port)),s.cfg.DialTimeout);if er!=nil{return er};u.SetDeadline(time.Now().Add(s.cfg.DialTimeout));if _,er=u.Write(f.Payload[n:]);er!=nil{u.Close();return er};buf:=make([]byte,65535);rn,er:=u.Read(buf);u.Close();if er!=nil{return er};ap,_:=relay.EncodeAddress(a);if er=write(protocol.Frame{Type:protocol.TypeDatagram,StreamID:f.StreamID,Payload:append(ap,buf[:rn]...)});er!=nil{return er};default:return errors.New("sgnet: unsupported frame")}}}
func portString(p uint16)string{const d="0123456789";if p==0{return "0"};var b [5]byte;i:=len(b);n:=int(p);for n>0{i--;b[i]=d[n%10];n/=10};return string(b[i:])}

// writeTCPFull preserves complete frame delivery even when a downstream
// connection performs a short write without returning an error.
func writeTCPFull(c net.Conn, p []byte) error {
    for len(p) != 0 {
        n, err := c.Write(p)
        if err != nil { return err }
        if n <= 0 { return errors.New("sgnet: downstream short write") }
        p = p[n:]
    }
    return nil
}
