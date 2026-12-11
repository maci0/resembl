package service

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"strings"
)

// TokenAuthority grants query access to one operator-configured index.
// Rotation takes effect when the service restarts.
type TokenAuthority struct {
	// token is the raw 32 credential bytes Allow compares a
	// well-formed candidate against; digest is kept for the
	// malformed-candidate path in Allow.
	token    [32]byte
	digest   [32]byte
	resource string
}

func NewTokenAuthority(path, resource string) (*TokenAuthority, error) {
	if path == "" || resource == "" {
		return nil, errors.New("credential file and resource required")
	}
	before, err := os.Lstat(path)
	if err != nil || !before.Mode().IsRegular() || before.Mode().Perm()&0077 != 0 {
		return nil, errors.New("credential file must be private and regular")
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, errors.New("credential unavailable")
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !os.SameFile(before, info) || !info.Mode().IsRegular() || info.Mode().Perm()&0077 != 0 {
		return nil, errors.New("credential changed")
	}
	data, err := io.ReadAll(io.LimitReader(f, 66))
	if err != nil {
		return nil, errors.New("credential unavailable")
	}
	token := strings.TrimSuffix(string(data), "\n")
	raw, err := hex.DecodeString(token)
	if err != nil || len(raw) != 32 || hex.EncodeToString(raw) != token {
		return nil, errors.New("credential must be 64 lowercase hexadecimal characters")
	}
	var stored [32]byte
	copy(stored[:], raw)
	return &TokenAuthority{token: stored, digest: sha256.Sum256([]byte(token)), resource: resource}, nil
}

func (a *TokenAuthority) Allow(ctx context.Context, credential, resource, verb string) (bool, error) {
	if err := ctx.Err(); err != nil {
		return false, err
	}
	scheme, token, present := strings.Cut(credential, " ")
	if resource != a.resource || verb != "query" || !present || !isASCII(scheme) || !strings.EqualFold(scheme, "Bearer") {
		return false, nil
	}
	// Fast path for the well-formed credential: decode the 64 hex
	// characters to the raw 32 bytes TokenAuthority stored, and
	// compare those directly in constant time — no SHA-256 over a
	// secret the constructor already holds in decoded form. Anything
	// that is not exactly those bytes (wrong length, non-hex,
	// uppercase) still runs a same-length constant-time compare
	// against a zero digest, so Allow's timing does not branch on
	// where a candidate first differs; the compare result there is
	// discarded and the answer is deny.
	if raw, err := hex.DecodeString(token); err == nil && len(raw) == 32 && hex.EncodeToString(raw) == token {
		return subtle.ConstantTimeCompare(raw, a.token[:]) == 1, nil
	}
	candidate := sha256.Sum256([]byte(token))
	_ = subtle.ConstantTimeCompare(candidate[:], a.digest[:])
	return false, nil
}
