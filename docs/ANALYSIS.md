# Network analysis (Wireshark) and performance

Every operation was captured with Wireshark and timed from inside the program
(`time.perf_counter()`, logged to `measurements.csv`). Captures were taken on the
Wi-Fi interface for SMTP/IMAP and on the loopback adapter for the notification server.
Test account: a throw-away Gmail account with 2-Step Verification and an App Password
(deleted after testing).

Display filters: `tcp.port == 465`, `tcp.port == 993`, `tcp.port == 9999`.
Counts come from *Statistics → Conversations → TCP* with "Limit to display filter" on.

## SMTP send (port 465) — 39 packets, 11,153 bytes

| Direction | Packets | Bytes |
|---|---:|---:|
| client → server | 14 | 3,124 |
| server → client | 25 | 8,029 |
| **total** | **39** | **11,153** |

1. TCP 3-way handshake (SYN→SYN/ACK ≈ **57 ms**, i.e. the RTT to the server).
2. TLS 1.3 handshake (Client Hello with SNI, Server Hello, encrypted certificate, Finished).
3. SMTP dialogue (visible after decryption): `220` greeting → `EHLO` → `AUTH PLAIN` → `235 Accepted` →
   `MAIL FROM` / `RCPT TO` → `DATA` → `354` → message → `250 OK` → `QUIT` → `221`.
4. FIN/ACK in both directions.

The message itself was only 375 bytes; about **11 KB** of handshake/TLS/auth overhead was needed to deliver it.

## IMAP fetch (port 993) — 36 packets, 11,685 bytes

| Direction | Packets | Bytes |
|---|---:|---:|
| client → server | 14 | 2,655 |
| server → client | 22 | 9,030 |
| **total** | **36** | **11,685** |

Dialogue: greeting → `CAPABILITY` → `LOGIN` → `EXAMINE INBOX` → `SEARCH ALL` → `FETCH n (RFC822)` → `LOGOUT`.
The mailbox is opened read-only, so `imaplib` sends **`EXAMINE`** instead of `SELECT`: nothing is
marked as read. About **1.29 s** passed between the `LOGIN` request and its answer, so most of the
1.95 s fetch time is the server authenticating the user, not data transfer (SYN→SYN/ACK ≈ 54 ms).

## Notification traffic (port 9999, loopback)

Each notification is one short TCP connection of **11 packets** (SYN, SYN/ACK, ACK, one PSH/ACK
with the message, server `ACK` reply, FIN/ACK both ways).

| Message | Payload | Packets (sent/recv) | Bytes |
|---|---:|---|---:|
| `Email Sent Successfully` | 23 B | 11 (6/5) | 534 |
| `Email Received Successfully` | 27 B | 11 (6/5) | 538 |

It is **not encrypted** (plain text is readable in the packet bytes) — acceptable only because the
server binds to `127.0.0.1` and the traffic never leaves the machine.

**Failure case:** with the server stopped, every SYN to port 9999 is answered with `RST, ACK`
(connection refused). The client gives up after its 2 s timeout and the program carries on.

## TLS observations

* Ports 465 and 993 use TLS 1.3 from the first packet after the TCP handshake. Without a key log,
  all commands show up only as "Application Data".
* Only the Client Hello leaks information in clear text (the server name, SNI).
* `AUTH PLAIN` / `LOGIN` send credentials unencrypted *by themselves*; they are safe only because they
  travel inside TLS.

### Reproducing the decrypted view

```powershell
$env:SSLKEYLOGFILE = "$PWD\sslkeys.log"     # Python writes the TLS session secrets here
mailnet send ...
```
Then in Wireshark: *Edit → Preferences → Protocols → TLS → (Pre)-Master-Secret log filename*.
**Treat captures + key log as secrets** (they contain your credentials) — never commit them.

## Performance

Throughput = total bytes ÷ time of the same run.

| Operation | Time (s) | Packets | Bytes | Throughput (B/s) |
|---|---:|---:|---:|---:|
| SMTP send | 1.3396 | 39 | 11,153 | 8,326 |
| IMAP fetch | 1.9524 | 36 | 11,685 | 5,985 |
| Notification (after send) | 0.0161 | 11 | 534 | 33,168 |
| Notification (after receive) | 0.0033 | 11 | 538 | 163,030 |

Averages over the test runs: **SMTP send 1.52 s**, **IMAP fetch 1.38 s**.

**Takeaways**

* Email operations are slow because of **latency, not bandwidth**: TCP handshake + TLS handshake +
  authentication + several ~55 ms round trips, plus server-side authentication time.
* Throughput (6–8 KB/s) says little about link speed; it reflects per-operation overhead and a tiny payload.
* The notification is ~100× faster: local, unencrypted, no login. Its throughput is unstable because
  the duration is only a few milliseconds — average many runs (`mailnet stats`).
