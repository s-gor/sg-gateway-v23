package relay

import (
	"encoding/binary"
	"errors"
	"net"
)

type Address struct { Host string; Port uint16 }
var ErrAddress = errors.New("sgnet: invalid address")

func EncodeAddress(a Address) ([]byte, error) {
	if a.Host == "" || a.Port == 0 { return nil, ErrAddress }
	ip := net.ParseIP(a.Host)
	var b []byte
	if v := ip.To4(); v != nil { b = append([]byte{1}, v...) } else if v := ip.To16(); v != nil { b = append([]byte{2}, v...) } else {
		if len(a.Host) > 253 { return nil, ErrAddress }
		b = append([]byte{3, byte(len(a.Host))}, []byte(a.Host)...)
	}
	var p [2]byte; binary.BigEndian.PutUint16(p[:], a.Port); return append(b, p[:]...), nil
}

func DecodeAddress(b []byte) (Address, int, error) {
	if len(b) < 1 { return Address{}, 0, ErrAddress }
	var h string; var n int
	switch b[0] {
	case 1: if len(b) < 7 { return Address{},0,ErrAddress }; h=net.IP(b[1:5]).String(); n=5
	case 2: if len(b) < 19 { return Address{},0,ErrAddress }; h=net.IP(b[1:17]).String(); n=17
	case 3: if len(b)<2{return Address{},0,ErrAddress}; l:=int(b[1]); if l==0||l>253||len(b)<2+l+2{return Address{},0,ErrAddress}; h=string(b[2:2+l]); n=2+l
	default: return Address{},0,ErrAddress
	}
	if len(b)<n+2{return Address{},0,ErrAddress}; p:=binary.BigEndian.Uint16(b[n:n+2]); if p==0{return Address{},0,ErrAddress}; return Address{h,p},n+2,nil
}
