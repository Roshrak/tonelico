# Deepening Modules by Dependency Category

Classify a candidate cluster's dependencies to decide how the deepened module is structured and tested across its seam.

## 1. In-Process
Pure computation or in-memory state with no I/O.
- **Action:** Merge the shallow modules into one deep module and test directly through the new interface. No adapter needed.

## 2. Local-Substitutable
Dependencies with faithful local stand-ins (SQLite/PGLite for SQL, tmpdir/in-memory FS).
- **Action:** Keep the seam internal to the module; run tests against the local stand-in through the module's external interface.

## 3. Remote but Owned (Ports & Adapters)
Your own services across a network/process boundary.
- **Action:** Define a port (interface) at the seam. Keep domain logic inside the deep module; inject an HTTP/RPC adapter in production and an in-memory adapter in tests.

## 4. True External (Mock)
Third-party APIs (Stripe, Discord, Telegram, Twilio) you do not control.
- **Action:** Inject a narrow SDK-style port at the system boundary and provide a deterministic fake/mock adapter in tests.

## Testing Strategy: Replace, Don't Layer
- Delete old unit tests that targeted collapsed internal helpers.
- Write behavior tests at the deepened module's external interface.
