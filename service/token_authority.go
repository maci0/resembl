package service

import (
	"context"
	"crypto/subtle"
	"errors"
	"io"
	"os"
	"strings"
)

// TokenAuthority grants query access to one operator-configured index.
// Rotation takes effect when the service restarts.
type TokenAuthority struct {
	// token is the raw 32 credential bytes Allow compares a
	// well-formed candidate against in constant time.
	token    [32]byte
	resource string
}

// decodeLowerHex32 decodes exactly 64 lowercase hex characters into
// 32 bytes on the stack, without allocating. Uppercase spellings,
// non-hex characters and any other length report false; a false
// result leaves out only partially filled and must not be used.
func decodeLowerHex32(s string) (out [32]byte, ok bool) {
	if len(s) != 64 {
		return out, false
	}
	for i := range out {
		hi, okHi := lowerHexVal(s[2*i])
		lo, okLo := lowerHexVal(s[2*i+1])
		if !okHi || !okLo {
			return out, false
		}
		out[i] = hi<<4 | lo
	}
	return out, true
}

func lowerHexVal(c byte) (byte, bool) {
	switch {
	case '0' <= c && c <= '9':
		return c - '0', true
	case 'a' <= c && c <= 'f':
		return c - 'a' + 10, true
	default:
		return 0, false
	}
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
	// Read one byte past the longest well-formed file
	// (64 hex + CRLF = 66) so trailing garbage beyond the newline
	// cannot hide past the limit: 64 hex + CRLF + one extra byte
	// previously read as exactly 66 bytes, trimmed to a valid
	// token, silently accepting a padded credential file.
	data, err := io.ReadAll(io.LimitReader(f, 67))
	if err != nil {
		return nil, errors.New("credential unavailable")
	}
	if len(data) == 67 {
		return nil, errors.New("credential must be 64 lowercase hexadecimal characters")
	}
	// One trailing newline (LF or CRLF, as a Windows editor writes)
	// is file framing, not credential: strip it before the exact
	// length gate. Still bounded by the 67-byte read above, so a
	// padded file cannot smuggle trailing whitespace past the gate.
	token := strings.TrimSuffix(string(data), "\n")
	token = strings.TrimSuffix(token, "\r")
	stored, ok := decodeLowerHex32(token)
	if !ok {
		return nil, errors.New("credential must be 64 lowercase hexadecimal characters")
	}
	return &TokenAuthority{token: stored, resource: resource}, nil
}

func (a *TokenAuthority) Allow(ctx context.Context, credential, resource, verb string) (bool, error) {
	if err := ctx.Err(); err != nil {
		return false, err
	}
	// A nil or zero-value authority was never constructed with a
	// credential: deny without touching its fields. Without this a
	// typed nil panics in the handler goroutine, and a zero value
	// matches an empty resource with the all-zero token.
	if a == nil || a.resource == "" {
		return false, nil
	}
	scheme, token, present := strings.Cut(credential, " ")
	if resource != a.resource || verb != "query" || !present || !asciiEqualFold(scheme, "bearer") {
		return false, nil
	}
	// Well-formed credential: decode the 64 hex characters to the raw
	// 32 bytes the constructor stored and compare in constant time.
	// Anything else (wrong length, non-hex, uppercase) runs the same
	// 32-byte constant-time compare against a zero value (result
	// discarded, answer deny), so timing does not branch on where a
	// candidate first differs — and work stays fixed-size whatever
	// length an attacker sends, instead of hashing it.
	if raw, ok := decodeLowerHex32(token); ok {
		return subtle.ConstantTimeCompare(raw[:], a.token[:]) == 1, nil
	}
	var zero [32]byte
	_ = subtle.ConstantTimeCompare(zero[:], a.token[:])
	return false, nil
}
