# Automatic updates

The desktop app uses the official Tauri updater plugin. Updates are signed;
the public key is embedded in `apps/desktop/src-tauri/tauri.conf.json`, and the
private key is kept only in GitHub Actions secrets.

## Repository setup

Before the Windows release workflow can build, add a repository secret named
`TAURI_SIGNING_PRIVATE_KEY` containing the full contents of the private key
file generated for this app. The generated file is stored outside this
repository at:

```text
C:\Users\eliab\Documents\Codex\.tauri\lol-pick-tracker.key
```

In GitHub, open **Settings → Secrets and variables → Actions → New repository
secret**, enter that exact name, and paste the file contents as the value. The
generated key has no passphrase, so no password secret is needed. Never commit
the private key or paste it into an issue, pull request, or chat.

## Releases

Pushes to `main` create prereleases for testing. Installed apps check the
stable GitHub release manifest at `latest.json`; therefore an app update is
published when a stable tag is pushed. The tag must match the version in
`tauri.conf.json` (for example, version `0.1.1` uses tag `v0.1.1`). The
workflow builds the NSIS and MSI installers with Tauri's current updater
artifact format, which signs the installer files directly. It attaches both
installers, their `.sig` files, the portable archive, and `latest.json` to
that stable release.

The first updater-enabled build must be installed manually over older builds
that did not include the Tauri updater plugin. After that, newer stable
versions can be offered and installed from inside the app.
