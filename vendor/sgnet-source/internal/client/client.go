package client

import("context";"crypto/tls";"errors";"sync";"time";"github.com/s-gor/sg-net/internal/protocol";"github.com/s-gor/sg-net/internal/relay";"github.com/s-gor/sg-net/internal/session";"github.com/s-gor/sg-net/internal/transport")
type Conn struct{c *tls.Conn;Session session.Session;wmu sync.Mutex}
func Dial(ctx context.Context,address string,cfg *tls.Config,cred session.Credentials)(*Conn,error){if cfg==nil||cfg.InsecureSkipVerify{return nil,errors.New("sgnet: secure TLS config required")};d:=tls.Dialer{Config:cfg};raw,e:=d.DialContext(ctx,"tcp",address);if e!=nil{return nil,e};tc,ok:=raw.(*tls.Conn);if !ok{raw.Close();return nil,errors.New("sgnet: TLS transport required")};st:=tc.ConnectionState();if st.NegotiatedProtocol!=transport.ALPN {tc.Close();return nil,errors.New("sgnet: required ALPN not negotiated")};binding,e:=st.ExportKeyingMaterial("EXPORTER-SG-NET-1",nil,32);if e!=nil{tc.Close();return nil,e};ss,e:=session.ClientHandshake(tc,cred,binding);if e!=nil{tc.Close();return nil,e};return &Conn{c:tc,Session:ss},nil}
// Bound writes: a half-written frame makes the shared TLS session unusable.
func(c *Conn)WriteFrame(f protocol.Frame)error{
 c.wmu.Lock();defer c.wmu.Unlock()
 if err:=c.c.SetWriteDeadline(time.Now().Add(60*time.Second));err!=nil{return err}
 err:=protocol.WriteFrame(c.c,f)
 _=c.c.SetWriteDeadline(time.Time{})
 if err!=nil {_=c.c.Close()}
 return err
}
func(c *Conn)ReadFrame()(protocol.Frame,error){return protocol.ReadFrame(c.c)}
func(c *Conn)OpenTCP(id uint32,a relay.Address)error{p,e:=relay.EncodeAddress(a);if e!=nil{return e};return c.WriteFrame(protocol.Frame{Type:protocol.TypeOpen,StreamID:id,Payload:p})}
func(c *Conn)SendUDP(id uint32,a relay.Address,payload []byte)error{p,e:=relay.EncodeAddress(a);if e!=nil{return e};if len(p)+len(payload)>protocol.MaxPayloadSize{return protocol.ErrPayloadTooLarge};p=append(p,payload...);return c.WriteFrame(protocol.Frame{Type:protocol.TypeDatagram,StreamID:id,Payload:p})}
func(c *Conn)Close()error{return c.c.Close()}
