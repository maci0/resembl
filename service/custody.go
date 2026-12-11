package service

import (
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"sync/atomic"
)

var ErrCapacity = errors.New("no execution capacity")

// Custody durably claims capacity before dispatch. Release is valid only after a
// definite completed response, including validation rejections (400 and 413).
// Other engine errors and interrupted calls retain their claim.
type Custody interface{ Claim() (func() error, error) }

// FileCustody is a single-host shared-filesystem adapter. The directory must be
// on persistent storage, private to the service and shared by all local replicas.
// Orphaned slots require independently verified physical stop and operator repair.
type FileCustody struct {
	directory string
	// dirFile is the custody directory held open at construction, so
	// Claim/release sync it with one Sync instead of an open+Sync+close
	// per call. Ceiling: it pins the inode seen at construction, so a
	// directory removed and recreated under a running service would
	// sync the old inode -- the directory is documented pre-created
	// and persistent, and mkdir of a slot would fail against a removed
	// directory anyway. Nil when the construction-time open failed
	// (e.g. a 0300 directory): Claim then falls back to opening per
	// call, preserving that failure surfacing at Claim, not here.
	dirFile *os.File
	// dirMu guards dirFile against Close only: Claim snapshots
	// dirFile under dirMu, releases it, then Stat+Syncs the
	// snapshot unlocked, so concurrent claims fsync in parallel
	// instead of serializing on dirMu for the whole disk flush
	// (the old held-across-Sync form made Claim latency the sum
	// of every queued fsync). A snapshot racing Close takes
	// syncHeldDir's per-call open fallback on the resulting
	// ErrClosed (see syncHeldDir), so the racing claim never
	// fails on the close alone; it can never sync an unrelated
	// file, because Go's os.File keeps the descriptor pinned
	// until its last in-flight call returns -- Close only
	// prevents new calls. Close takes dirMu, closes once, and
	// nils dirFile so later claims take the per-call fallback.
	dirMu sync.Mutex
	// slots holds the precomputed slot-%02d paths, one per capacity
	// index, so Claim does not re-Join and re-format the same strings
	// on every request (capacity is fixed at construction). Its length
	// is the capacity bound Claim iterates.
	slots []string
	// hint is a round-robin start index, kept in-process only. Claim
	// still proves occupancy with mkdir (the durable authority across
	// restarts and replicas), but starts at the hint instead of
	// always rescanning from slot-00: at full occupancy the old scan
	// paid one failed mkdir per occupied slot on every claim, and
	// under steady load slot-00..k-1 were re-probed for every request
	// that landed on k. The hint is advanced past each success and
	// never rewound (see advanceHint), so a freed slot is re-found
	// within one lap at most, and a full-custody claim still probes every slot once
	// (ErrCapacity only after a full lap of exist failures). It
	// carries no durability meaning: a hint pointing at an occupied
	// slot costs one failed mkdir, exactly as the old scan's prefix
	// did, and a restart re-derives it from claims alone.
	hint atomic.Uint64
}

func NewFileCustody(directory string, capacity int) (*FileCustody, error) {
	if directory == "" || capacity < 1 || capacity > 64 {
		return nil, errors.New("invalid custody configuration")
	}
	info, err := os.Stat(directory)
	if err != nil || !info.IsDir() || info.Mode().Perm()&0077 != 0 {
		return nil, errors.New("custody directory must be private and pre-created")
	}
	// Hold the directory open once (the open error is deliberately
	// not fatal here): a 0300 directory must still surface its open
	// failure at Claim via the per-call fallback in syncDirFile, not
	// at construction, so the failure decides nothing until a claim
	// actually syncs -- and then the fallback's own error (never a
	// silent success) is the verdict.
	// Windows sync is best effort and an open directory handle there
	// can block TempDir cleanup, so it keeps the per-call open.
	var dirFile *os.File
	if runtime.GOOS != "windows" {
		dirFile, _ = os.Open(directory)
	}
	f := &FileCustody{directory: directory, dirFile: dirFile, slots: make([]string, capacity)}
	for i := range f.slots {
		f.slots[i] = filepath.Join(directory, fmt.Sprintf("slot-%02d", i))
	}
	return f, nil
}

// advanceHint moves the round-robin hint to at least target, never
// backwards: concurrent claims advance it with Add. An unconditional
// Store(start+k) on release rewound the hint to a long-held claim's
// start after later claims had advanced it, collapsing the spread
// (all later claims re-scanned from the stale slot). The CAS loop
// keeps the hint monotonic; losing costs nothing, because the
// winner already moved it at least as far.
//
// Callers must not pass a target computed past the uint64 wrap
// (see hintTargets). The comparison itself is wrap-aware (serial):
// int64(target-cur) > 0 means target is ahead of the current hint
// within half the uint64 range. A plain cur >= target reads a
// post-wrap hint (0, after a peer's Add wrapped it) as behind a
// still-pending pre-wrap target (MaxUint64-1) and CAS-es the hint
// back across the wrap, re-poisoning every later claim to restart
// at MaxUint64%n -- the interleaving hintTargets alone cannot stop,
// because the pending claim's own targets never wrapped. Ceiling:
// serial order is unambiguous only within 2^63, and a pending
// target differs from the hint by at most the in-flight claims
// plus one lap (each claim Adds 1 and targets start+k, k < 64), so
// reaching the ambiguity needs ~2^63 concurrent claims.
func (f *FileCustody) advanceHint(target uint64) {
	for {
		cur := f.hint.Load()
		if int64(target-cur) <= 0 || f.hint.CompareAndSwap(cur, target) {
			return
		}
	}
}

// hintTargets returns the advanceHint target for a claim that
// landed k probes from its start: advance (past the landed slot,
// for the success and sync-error paths). ok is false when
// start+k+1 would wrap past MaxUint64: the claim's own Add already
// wrapped the hint to small values, and advancing to a pre-wrap
// target would CAS it back across the wrap (see advanceHint), so
// the caller skips the advance and loses only this claim's spread
// hint. The wrap test is start > MaxUint64-(k+1), not
// advance < start: Claim passes only k < capacity (<=64), where
// both agree, but a full-circle k (start+k+1 wrapping all the way
// back to >= start) defeats the bare comparison while still
// wrapping -- k == MaxUint64 alone would also make k+1 == 0.
func hintTargets(start, k uint64) (advance uint64, ok bool) {
	if k == math.MaxUint64 || start > math.MaxUint64-(k+1) {
		return 0, false
	}
	return start + k + 1, true
}

// syncDirFile flushes directory entries against a directory held open at construction:
// one Sync, no open/close per call. A nil file (construction-time open
// failed) falls back to an open-per-call path so the failure
// still surfaces here. Windows remains best effort either way.
func syncDirFile(file *os.File, dir string) error {
	if file != nil {
		if runtime.GOOS == "windows" {
			return nil
		}
		// An already-open fd ignores a later chmod, but the
		// open-per-call form failed a sync whose directory had lost
		// owner read (mode 0300) -- and custody_sync_test pins that
		// failure surfacing, not silent success. One fstat restores
		// the verdict for the private 0700 directory custody
		// requires (owner access only) at a fraction of open+close.
		// A failed fstat decides nothing: it must not fall through
		// to a Sync verdict that reads as permission intact, so
		// surface the fstat error itself.
		info, err := file.Stat()
		if err != nil {
			return err
		}
		if info.Mode().Perm()&0o400 == 0 {
			return os.ErrPermission
		}
		return file.Sync()
	}
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	syncErr := d.Sync()
	closeErr := d.Close()
	if runtime.GOOS == "windows" {
		syncErr = nil
	}
	return errors.Join(syncErr, closeErr)
}

// Close releases the held directory file descriptor. Claim and
// release remain usable afterwards: syncDirFile falls back to a
// per-call open when dirFile is nil, so Close only trades the
// held-descriptor fast path for that fallback. Safe to call
// concurrently with Claim and with itself (later calls are no-ops).
func (f *FileCustody) Close() error {
	f.dirMu.Lock()
	defer f.dirMu.Unlock()
	if f.dirFile == nil {
		return nil
	}
	err := f.dirFile.Close()
	f.dirFile = nil
	return err
}

// syncHeldDir snapshots dirFile under dirMu, then Stat+Syncs the
// snapshot unlocked (see dirMu), or takes syncDirFile's per-call
// open fallback when Close already ran. The snapshot holds the
// *os.File alive for this call even if Close closes it meanwhile.
func (f *FileCustody) syncHeldDir() error {
	f.dirMu.Lock()
	file := f.dirFile
	dir := f.directory
	f.dirMu.Unlock()
	err := syncDirFile(file, dir)
	// Close can land between the snapshot above and its Stat/Sync:
	// the unlocked sync then fails with ErrClosed on the very
	// handle this call snapshotted, even though Close's contract
	// is that Claim/release stay usable afterwards via the
	// per-call fallback (see Close). Retry once through that
	// fallback when the failure is exactly the racing close, so
	// a shutdown-time Close never surfaces as a spurious claim
	// refusal or a release error for a slot already removed.
	// Any other error (permission verdict, genuine sync failure)
	// is the snapshot's own and stands unchanged. One retry only:
	// the fallback opens per call and cannot race a second Close.
	if file != nil && errors.Is(err, os.ErrClosed) {
		return syncDirFile(nil, dir)
	}
	return err
}

func (f *FileCustody) Claim() (func() error, error) {
	// Verbatim hoists: capacity, the slot paths and the directory are
	// fixed at construction and never mutated, so copying them to
	// locals keeps the loop and the release closure off repeated
	// field loads through f.
	slots := f.slots
	n := uint64(len(slots))
	// A zero-value FileCustody (never built via NewFileCustody, which
	// enforces 1..64) has no slots: refuse instead of dividing by
	// zero in start%n below (panic: integer divide by zero).
	if n == 0 {
		return nil, errors.New("invalid custody configuration")
	}
	// One atomic fetch per claim (not per probe): every concurrent
	// claimer takes the next lap start, so claims spread over the
	// ring instead of all racing slot-00's mkdir first. A full lap
	// below still bounds the ErrCapacity verdict exactly as the old
	// prefix scan did -- every slot is probed once before refusing.
	start := f.hint.Add(1) - 1
	// Walk the ring with a conditional subtract instead of a modulo
	// per probe: start%n is computed once, then each step wraps by
	// subtraction -- the same indices as (start+k)%n, without paying
	// a division on every occupied-slot probe under load. A slot
	// already taken by another replica is just an exist failure, so
	// the lap still proves every slot before ErrCapacity. The
	// post-increment wrap keeps i < nInt at every loop top (start%n
	// starts there), so no top-of-loop wrap check is needed.
	i := int(start % n)
	nInt := int(n)
	for k := uint64(0); k < n; k++ {
		slot := slots[i]
		i++
		if i >= nInt {
			i = 0
		}
		if err := os.Mkdir(slot, 0700); err != nil {
			if os.IsExist(err) {
				continue
			}
			return nil, err
		}
		advance, hintOK := hintTargets(start, k)
		if err := f.syncHeldDir(); err != nil {
			// The mkdir already published the slot durably enough
			// that a later Claim must see it as occupied (same
			// retention the sequential scan had); point the hint
			// past it so the next claim does not re-pay its probe.
			if hintOK {
				f.advanceHint(advance)
			}
			return nil, err
		}
		if hintOK {
			f.advanceHint(advance)
		}
		var once sync.Once
		var releaseErr error
		return func() error {
			once.Do(func() {
				if err := os.Remove(slot); err != nil {
					releaseErr = err
					return
				}
				releaseErr = f.syncHeldDir()
				// No hint advance on release: advanceHint never
				// moves backwards, and the hint already sits
				// past this claim's landed probe (the claim-time
				// advance put it at start+k+1; concurrent Adds
				// only move it further), so a release target at
				// the landed probe start+k could only no-op.
				// A freed slot behind the hint is still found
				// within one lap, and mkdir remains the
				// authority either way.
			})
			return releaseErr
		}, nil
	}
	return nil, ErrCapacity
}
