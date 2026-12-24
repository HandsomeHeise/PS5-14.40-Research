# PS5 14.40 – Private Research

PRIVATE – do not publish, do not open PRs, do not mirror.

- `research-alaa/` – main 14.40 workspace (probes, findings, host/guide, kernel analysis)
- `research-upstream/` – 14.00–14.23 reference (mja00/probe1410)
- `research-tuff|claude|nerdy/` – parallel tracks
- `research-ns2*` – WebKit sources
- `STATUS.md`, `README.md`
- `kernels/1440_k.elf`, `1442_k.elf` – private, not for release

## Status (2026-12-22)

🟢 WebKit entry + arbitrary read/write (ARW)
🟢 Address leaks (NKWebKit, libkernel, libc)
🟢 Parent syscall loop + child threads (thr_create 430, full-register "Kind" syscalls)
🟢 SHM_ANON fd trick + 4 MB SHM, content verified (pread p1116/p1117)
🟢 GPU pipeline: /dev/gc fd 432 + PM4 DMA copy P→DST via ioctl 0xc0108102 (p1120)
🟢 SHM GPU mappings: SHARED + PRIVATE prot 0x33; mmap prot 0x11 works too (p1131/p1110)
🟢 Kernel handler analysis (14.40/14.42)
🟢 Child exit without ROP gadgets (.text XO): strlen(rdi)→dst→thr_exit + low32-fd scope tricks
🟢 Stale-GPU-PTE recipe (p1157): fresh SHM4 fd 431 → ftruncate 4 MB → write 431 A's → mmap P4 0x300000000 PRIVATE prot 0x11 → mlock → GPU Full-Read (16 PM4 packets) → mprotect(P4, 0x13) (CPU COW) → ftruncate(431, 0) → 1023 pages freed behind stale GPU PTEs
🟢 Kernel stacks reclaimed on stale pages (p1157/p1158/p1160/p1162): 32× nanosleep(1e9 s) Kind threads → 29–30 stack pages per run readable via P4 GPU dump; trapframe at page qword 313 (RIP=dst, CS 0x43, RFLAGS 0x202, SS 0x3b)
🟢 KASLR slide leaked from stack pointers via GPU dump (KT scan, verified against 1440_k.elf; slide 0x5dba0000 in this boot)
🟢 GPU write works via SHARED prot=0x33 mapping T4 @0x212000000 (marker verified via P4 dump, p1161); PM4 2-packet stream sanity OK (GSAN)

🟢 GPU write into stale kernel-stack pages: P4 prot 0x31 → GPU-Read #9 (GPU RW PTEs) → mprotect(P4, 0x13) (GPU RO, pin dropped) → BIGFILL wrapper stack → ftruncate(431,0) → kind threads reclaim pages → GPU dump. NARROW mprotect(0x33) on the single hit stack page re-enables GPU write (MP33NR, p1181/p1191/p1194); PM4 copy into q16/q48/header verified by GPU readback (p1192, p1194).
🟢 MLOCK4: mlock(P4, 4 MB) before the GPU read (kind FCW syscall 203 between mmap and GPU dump #9) makes H>0 reliable (p1194 H=2, p1195 H=8 with 256 threads × 5 s).
🟢 KASLR slide on-device from kernel stack return pointer q239: slide = q239 − 0xffffffff808c9af0, stackBase = q186 − 0x600 (verified chk=true; slides so far 0x45be0000, 0x5eca0000, 0x0c3c0000, 0x09900000, 0x15f00000, 0x59730000, 0x57830000).
🟢 Kernel ROP chain written into free kernel stack (chain → stackBase+0x80 = q16..q29, header at page offset 0x778: q239=GPS, q240=chainPtr; gadgets pop rdi/pop rdx/pop rax/pop rsp/mov [rdi],rdx from 1440_k.elf + slide); p1192 readback confirmed all writes (no wake, 1e9 s sleep).
🟢 Park strategy implemented (p1196 → fixed in p1197): after wake the threads return into a nanosleep loop (ELF exec-range scan for the libkernel/libc nanosleep wrapper, or pop rax;ret triplet [G,240,dst]; fallback gettimeofday loop) instead of strlen(431)→thr_exit, kern stack is never freed; ASTR skipped so the timespec {5,0} at DST+0x380 stays intact.
🟠 Wake-crash isolation: every H>0 run with wake dies between ROPWAKE_PRE and ROPWAKE_POST (p1185/p1188/p1191/p1194/p1195); p1195 with ROPDIS (no chain/header writes, PM4 P1 only) proves the ROP chain is not the cause; p1192 (H=3, no wake, 1e9 s) survived chain write + GPU readback. p1196 died inside its libkernel scan before NPWRAP (wrong linear stub assumption + scan past mapped range + emit inside fake-cell window); p1197 fixes the scan. Next: does park survive the wake?
🟠 Jailbreak endgame not built yet: ucred/security_flags/cr_sceCaps offsets for 14.40 still to pull from 1440_k.elf; payload/keepalive strategy open; delayed console crash 5–60 s after every run is inherent (stale GPU PTEs/freed pages) → endgame must complete inside the same run.
🟠 sysent bounds check

🔴 14.40 NKWebKit offsets/gadgets
🔴 Merge stable frontend (p1092_stab) into toolbox probes

Details: `STATUS.md`, `research-alaa/findings/`, guide in `research-alaa/exploit/host/document/en/ps5/index.html`.
