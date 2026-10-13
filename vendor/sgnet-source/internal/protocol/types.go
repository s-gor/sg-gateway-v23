package protocol

import "errors"

const (
    VersionMajor byte = 1
    HeaderSize = 11
    MaxPayloadSize = 1 << 20
)

type Type byte

const (
    TypeOpen Type = 1
    TypeData Type = 2
    TypeDatagram Type = 3
    TypeClose Type = 4
    TypePing Type = 5
    TypePong Type = 6
    TypeOpenResult Type = 7
)

const (
    OpenOK byte = 0
    OpenFailed byte = 1
)

type Flags byte

const (
    FlagFIN Flags = 1 << 0
)

type Frame struct {
    Type Type
    Flags Flags
    StreamID uint32
    Payload []byte
}

var (
    ErrUnsupportedVersion = errors.New("sgnet: unsupported protocol version")
    ErrPayloadTooLarge = errors.New("sgnet: payload too large")
    ErrInvalidType = errors.New("sgnet: invalid frame type")
)

func validType(t Type) bool {
    switch t {
    case TypeOpen, TypeData, TypeDatagram, TypeClose, TypePing, TypePong, TypeOpenResult:
        return true
    default:
        return false
    }
}
