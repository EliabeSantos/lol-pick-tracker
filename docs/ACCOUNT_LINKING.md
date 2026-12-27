# Account Linking and Local Features

## Product boundary

Account linking is optional. The app's existing local workflow must remain
usable without a Riot login, an internet connection, or Riot API credentials.
Account-backed collection may add data, but must not gate or replace locally
collected champion-select and match data.

### Available without an account

These features continue to use the local League client and the local database:

* champion-select swap detection and accepted/rejected outcomes;
* draft pick order and final-lane mapping;
* match result and post-game review collection while the League client is
  available;
* lane checkpoints, swap impact statistics, match history, and exports;
* settings and local data storage.

The core must keep operating when Riot Sign On or the remote API is unavailable.

### Potential account-backed additions

After approved Riot Sign On access is available, the linked account can provide
a verified PUUID and consented access to account-scoped Riot API data. The
initial useful additions are:

* identify the local player without manually entering a PUUID;
* backfill eligible match records that the app did not observe locally;
* reconcile match IDs and results, and enrich match timelines where official
  API data is available.

Every imported field must retain its source and collection status. A remote
request failure must not alter or remove valid local records. The UI should
show which features use local collection and which require a linked account.

## Authentication and storage requirements

Riot Sign On uses an OAuth flow and requires a Riot production application and
an approved RSO client. RSO is not available from a personal/development API
key. Do not add a fake login button or collect Riot passwords in the app.

The RSO client secret must not be embedded in the desktop executable or stored
in the app's plain JSON settings. Before implementing token exchange, choose an
approved architecture that keeps the client secret on a trusted service and
stores user tokens in the operating system credential store. Until then, keep
the current local-only behavior intact and the manually configured PUUID path
available for existing users.

## Implementation sequence

1. Obtain Riot production application approval and RSO client access.
2. Confirm the registered redirect URI and secret-handling architecture.
3. Add explicit account states: disconnected, connecting, connected, and
   expired/error; keep the state separate from LCU collector health.
4. Add opt-in account linking and an explicit disconnect/revoke action.
5. Add remote backfill as a separate, retryable ingestion source with rate
   limiting, deduplication, provenance, and no overwrite of richer local data.
6. Present local-only and account-enhanced features separately in the UI, with
   account linking optional and failures explained in place.
