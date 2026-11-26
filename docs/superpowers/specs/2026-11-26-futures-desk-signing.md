# B2 offline desk signature, 2026-11-26

This experiment verifies an owner's detached OpenSSH SSHSIG over a synthetic MES desk.
The B4/B5 offline journal can record one consumption per nonce under its execution lock.
The receipt records synthetic history and grants no trading authority.

## Version 1 bytes

The complete message is one UTF-8 JSON object with exactly four keys. Encode with
`algua.contracts.canonical.canonical_json`: NFC text, recursively sorted object keys, literal
Unicode, comma and colon separators, no whitespace, BOM or final newline. Preserve array order.
Sign those bytes directly. Do not sign the hex digest, screen rendering or transport envelope.

| Field | Meaning |
| --- | --- |
| `format` | Literal `algua-futures-b2-offline-v1`, also the SSH signature namespace. The only action in this domain is consuming a synthetic B2 request. |
| `desk` | Exact schema in `algua/futures/desk_signing.py`, with a complete synthetic example in `scripts/examples/futures_desk_fixture.json`. All fields required, unknown fields rejected. |
| `expires_at` | Positive integer Unix seconds UTC. Verification must finish before this instant, according to the verifier clock. |
| `nonce` | Verifier-generated 32 random bytes encoded as 64 lowercase hex digits. Every issuance replaces the previous pending request. |

For the example desk, expiry 100 and nonce consisting of 32 hex byte pairs `01`, the
SHA-256 of the package bytes is `04ca4a59871e01ad1237667261db47b7f8e650edb711f6c4b37344ec35e53e0c`.

The desk identifies one synthetic account and the MES family. Lowercase SHA-256 digests identify
the complete executable bundle, locked dependency artifact inventory, effective settings and
dated contract roll schedule. Each digest covers the exact bytes of its respective immutable
artifact. The fixture supplies synthetic digests. Production artifact construction and independent
measurement remain integration work. The simulator version identifies one immutable simulator
build. The member array orders unique immutable strategy row digests from highest to lowest
priority. Each member carries its own integer USD-cent risk cap. Limits bind slot and contract
counts, daily, peak and pilot loss limits and the incubation floor. All money is integer USD cents.

The verifier takes its public allowed-signers file at construction, checks principal `b2-owner`
in the B2 namespace, compares the outstanding bytes and independently supplied current desk,
then checks expiry and consumes the request under one process lock. Its volatile state disappears
on restart. A file backup containing a package, signature and public anchor cannot recreate a
pending request. This models cold restore only. Executor fencing, quiescence, risk-history
reconciliation, independent runtime identities and a verifier-readable, owner-controlled installed
anchor require deployment proof and designated review before any authority integration.

## Offline journal consumption

`algua.futures.offline_packages.offline_package_session(path, account, disposable_signers)`
creates a fresh journal and yields its locked journal and verifier. Issue and sign a request,
reconcile the synthetic account-wide snapshot, then call the verifier's
`consume(data, signature, current_desk)` with independently supplied desk settings. The
signed account must match the journal. Complete quiescence is required. One SQLite insert
records the canonical package bytes, their SHA-256 and the unique nonce in `b2_receipts`.
The paper adapter retains its staged order terms in `desk.package`.

A failed insert requires fresh reconciliation before retrying the still-pending request.
Process death leaves either zero or one committed receipt. Reopen with `paper_journal`
to inspect history. The signing session refuses every existing journal, including a
backup and a clean restart, because the local file lock cannot distinguish a restart from
an unfenced restore. A separate empty synthetic journal issues independent challenges.
No executor reads receipts as activation or rebuilds pending requests from them.

## Offline reproduction

Run `uv run --offline python -m pytest -q -n0 tests/futures/test_desk_signing.py tests/futures/test_offline_packages.py` with the
project dependencies installed and an SSHSIG-capable OpenSSH. The fixture creates an Ed25519 key
in a temporary signer directory, disables SSH-agent signing and copies only its public identity
into a separate verifier directory. Both directories are removed after each case.

## External owner-phone proof — pending

1. On the phone, create a disposable Ed25519 key and export only its public key. Confirm its
   fingerprint separately and put the public key on one line after `b2-owner ` in a scratch
   allowed-signers file outside the checkout.
2. In a local `uv run python` session, retain a `DeskVerifier` instance, load the example JSON and
   call `issue(desk, expires_at=int(time.time()) + 300)`. Write the returned bytes to
   `desk.json` in scratch space and transfer the file intact to the phone.
3. On the phone inspect the account, ordered rows and caps, limits, expiry and artifact identities.
   Sign the received file using an SSHSIG-capable app or
   `ssh-keygen -Y sign -f disposable -n algua-futures-b2-offline-v1 desk.json`.
   Return only `desk.json.sig`.
4. On the issuing verifier call `consume(issued_bytes, signature_path, current_desk)`.
   Record success and rejection of a second consumption privately with date, phone software,
   public fingerprint and package digest. Delete the disposable key. Local signatures alone
   leave this acceptance item open.
