package auth

import (
	"crypto/hmac"
	"crypto/sha256"
)

func Proof(secret, transcript []byte) [32]byte {
	h := hmac.New(sha256.New, secret)
	h.Write(transcript)
	var out [32]byte
	copy(out[:], h.Sum(nil))
	return out
}

func Verify(secret, transcript, proof []byte) bool {
	if len(proof) != sha256.Size { return false }
	p := Proof(secret, transcript)
	return hmac.Equal(p[:], proof)
}
