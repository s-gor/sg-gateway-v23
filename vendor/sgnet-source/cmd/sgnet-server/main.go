package main

import (
    "crypto/tls"
    "encoding/base64"
    "encoding/json"
    "flag"
    "log"
    "os"

    "github.com/s-gor/sg-net/internal/server"
    "github.com/s-gor/sg-net/internal/transport"
)

type deviceConfig struct { SecretBase64 string `json:"secret_base64"`; Revoked bool `json:"revoked"` }
type fileConfig struct { Listen string `json:"listen"`; CertFile string `json:"cert_file"`; KeyFile string `json:"key_file"`; Devices map[string]deviceConfig `json:"devices"` }

func main(){
    p:=flag.String("config","sgnet.json","config path");flag.Parse()
    b,e:=os.ReadFile(*p);if e!=nil{log.Fatal(e)}
    var fc fileConfig;if e=json.Unmarshal(b,&fc);e!=nil{log.Fatal(e)}
    if fc.Listen==""||fc.CertFile==""||fc.KeyFile==""{log.Fatal("listen, cert_file and key_file are required")}
    cert,e:=tls.LoadX509KeyPair(fc.CertFile,fc.KeyFile);if e!=nil{log.Fatal(e)}
    creds:=map[string]server.Credential{}
    for id,dc:=range fc.Devices{secret,x:=base64.StdEncoding.DecodeString(dc.SecretBase64);if x!=nil||len(secret)<32{log.Fatalf("device %q has invalid secret_base64",id)};creds[id]=server.Credential{Secret:secret,Revoked:dc.Revoked}}
    tc:=transport.ServerTLSConfig(cert);ln,e:=tls.Listen("tcp",fc.Listen,tc);if e!=nil{log.Fatal(e)};defer ln.Close()
    log.Printf("sg-net server listening on %s",fc.Listen)
    log.Fatal(server.New(server.Config{Listen:fc.Listen,TLS:tc,Credentials:creds}).Serve(ln))
}
