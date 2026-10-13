package protocol

import (
    "encoding/binary"
    "io"
)

func ReadFrame(r io.Reader) (Frame, error) {
    var header [HeaderSize]byte
    if _, err := io.ReadFull(r, header[:]); err != nil {
        return Frame{}, err
    }
    if header[0] != VersionMajor {
        return Frame{}, ErrUnsupportedVersion
    }
    typ := Type(header[1])
    if !validType(typ) {
        return Frame{}, ErrInvalidType
    }
    n := binary.BigEndian.Uint32(header[7:11])
    if n > MaxPayloadSize {
        return Frame{}, ErrPayloadTooLarge
    }
    payload := make([]byte, int(n))
    if _, err := io.ReadFull(r, payload); err != nil {
        return Frame{}, err
    }
    return Frame{
        Type: typ,
        Flags: Flags(header[2]),
        StreamID: binary.BigEndian.Uint32(header[3:7]),
        Payload: payload,
    }, nil
}

func WriteFrame(w io.Writer, f Frame) error {
    if !validType(f.Type) {
        return ErrInvalidType
    }
    if len(f.Payload) > MaxPayloadSize {
        return ErrPayloadTooLarge
    }
    var header [HeaderSize]byte
    header[0] = VersionMajor
    header[1] = byte(f.Type)
    header[2] = byte(f.Flags)
    binary.BigEndian.PutUint32(header[3:7], f.StreamID)
    binary.BigEndian.PutUint32(header[7:11], uint32(len(f.Payload)))
    if err := writeAll(w, header[:]); err != nil {
        return err
    }
    return writeAll(w, f.Payload)
}

func writeAll(w io.Writer, p []byte) error {
    for len(p) > 0 {
        n, err := w.Write(p)
        if err != nil {
            return err
        }
        if n == 0 {
            return io.ErrShortWrite
        }
        p = p[n:]
    }
    return nil
}
