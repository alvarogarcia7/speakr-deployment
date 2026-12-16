# Speakr on your server, behind Caddy

Library of recordings with a transcript editor (find and replace, speaker per segment), click a line to jump there, highlight following playback. Transcription runs locally with WhisperX; models are stored in `./models`. Only Caddy is reachable from outside, behind an Authelia login (username and password).

```bash
make init             # creates .env with random Speakr admin password and secret key; SITE_ADDRESS must contain a dot
make certs            # local CA and HTTPS certificate in caddy/certs (install ca.crt on your machines)
make password         # login in front of Speakr (Authelia): username (default admin) and a generated 24-character password, shown once
make build            # pulls the images (WhisperX is several GB)
make start            # open PUBLIC_URL from .env, default https://speakr.localhost:8446
make admin-password   # the Speakr login from .env and the Authelia username (the password is not stored)
make logs             # the first start downloads the Whisper model
make stop
```

Needs Docker with the Compose v2 plugin (`docker compose version`). Without it, install the plugin, for example for one user: `mkdir -p ~/.docker/cli-plugins` and put the `docker-compose` binary from the Compose releases there. `make password` and `make certs` need `python3` and `openssl` on the host.

## Settings worth knowing (`.env`)

- `WHISPER_MODEL`: model loaded at start, default `small`. On CPU, `small` or `medium` is practical; `large-v3` is slow without a GPU. `WHISPER_ALLOWED_MODELS` limits which ones Speakr may pick per upload.
- Speaker detection: see [Speaker detection](#speaker-detection) below.
- GPU: uncomment `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml` and set `WHISPERX_DEVICE=cuda`, `WHISPERX_COMPUTE_TYPE=float16`, `WHISPERX_BATCH_SIZE=16`.
- Summaries, titles and chat need a text model (`TEXT_MODEL_*`). Leave them empty to only transcribe and edit; point them at a local Ollama to keep everything on the server.
- `SPEAKR_VERSION=0.12.3-lite` (default) pins Speakr v0.12.3 with the small image; `0.12.3` adds semantic search. A tag like `lite` or `latest` moves when Speakr publishes a new release.

## Where things are

- `./models`: Whisper, alignment and speaker models (Hugging Face cache). Survives restarts and upgrades.
- `./data`: Speakr database, settings and uploaded audio. Back this up.
- `./authelia/users_database.yml`: the login's username and argon2id password hash. The password itself is never written to disk: `make password` shows it once. Run `make password` again to set a new one (it replaces the old login).
- `./authelia/secrets/`: random keys for Authelia's sessions and storage. Keep it with the users file in your backups.
- `caddy/Caddyfile` is copied into the `speakr-caddy-etc` volume by `make caddy-sync`; the Authelia config, users and secrets are copied into the `speakr-authelia` volume by `make authelia-sync`. Both run from `make start`. After editing the Caddyfile or `authelia/configuration.yml.in`, run `make restart`.

## Start automatically at boot

Installs a systemd unit (`systemd/speakr.service.in` becomes `/etc/systemd/system/speakr.service`). At boot, after Docker and the network are up, it runs `docker compose up -d` here; on stop or shutdown, `docker compose down`.

```bash
make service-install      # sudo; then sudo systemctl start|stop|restart speakr
make service-status
make service-uninstall
```

## HTTPS

Caddy serves HTTPS on `HTTPS_PORT` (default 8446) with a certificate from a local CA that `make certs` creates in `caddy/certs/` (`scripts/gen-certs.sh`):

- `ca.crt` is the public part of the CA. Install it on each machine that opens Speakr (macOS Keychain, Windows "Trusted Root Certification Authorities", or the browser's certificate store). Without it the browser warns about the certificate.
- `ca.key` and `server.key` stay private and are git-ignored.
- The certificate names are `localhost`, `127.0.0.1`, `::1`, the machine's hostname and `SITE_ADDRESS` from `.env`. To add a name, set `SITE_ADDRESS` in `.env`, then run `FORCE=1 make certs` and `make restart`. `make certs` prints the `SITE_ADDRESS` it uses.
- Plain HTTP on `HTTP_PORT` only redirects to the HTTPS address. Authelia sets its session cookie only over HTTPS, so Speakr cannot sit behind the login on plain HTTP.
- The Authelia login needs `SITE_ADDRESS` to contain a dot, such as `speakr.localhost` or a real name on your network (Authelia does not accept `localhost` or a bare name as a cookie domain). It is also the name the certificate is made for, so change it with `FORCE=1 make certs`.

For a public domain with a trusted certificate (Let's Encrypt), this setup is not enough: remove `auto_https off` and the `tls` line from `caddy/Caddyfile`, use the domain as `SITE_ADDRESS`, and point its DNS at the server with ports 80 and 443 open.

## Speaker detection

Without it (`ASR_DIARIZE=false`), the ASR logs show `diarize=false` and speakers are not separated.

1. Create a free account on huggingface.co and a read token (Settings > Access Tokens).
2. Open `pyannote/speaker-diarization-community-1` on huggingface.co while logged in and accept its terms.
3. In `.env`, set `HF_TOKEN` to the token and `ASR_DIARIZE=true`.
4. Run `make restart`, then `make check-diarization`. It reads `.env` only: it fails if `ASR_DIARIZE` is not `true` or `HF_TOKEN` is empty, and never prints the token. It does not check that the token is valid or that the model terms were accepted: an invalid token or unaccepted terms show in the ASR container's logs (`docker logs speakr-whisperx`) after the restart.
5. Transcribe a recording with two speakers and check that they are separated. Then name each speaker in Speakr. A name that is not suggested in another recording is not a setup error by itself: voice matching depends on the audio.

## Accounts

Two accounts, so administration and daily use are separate:

- **Admin:** the `ADMIN_*` values in `.env`, created on the first start. Use it only to manage Speakr (users, settings).
- **Everyday user:** `USER_EMAIL` and `USER_PASSWORD` in `.env`. Set them, then:
  1. `make user` makes the Authelia login (username = the part of the email before `@`). Other Authelia logins are kept.
  2. Log in to Speakr as the admin, open the admin panel, and create a user with `USER_EMAIL` and `USER_PASSWORD`. Leave it without admin rights. Speakr has no API for this step, so it is manual.
  3. Use the everyday login for daily work, and use its API token for `speakr-sync`.

`make password` changes only the admin's Authelia login now; other logins are kept. `.env` keeps the passwords in plain text on the server.

## Login (Authelia)

Authelia asks for the username and password before Speakr. The login page is `PUBLIC_URL/authelia/`. After logging in, the session lasts until it expires (12 hours, or 1 hour without activity). To change the login, run `make password`.

## Notes

- WhisperX ASR service is alpha software and its upstream targets NVIDIA GPUs. CPU mode works but long recordings are slow.
- Speakr is AGPL-3.0 with a paid commercial license; self-hosting for yourself is covered by the AGPL.

## Spoken punctuation

WhisperX writes "period", "comma" and "new line" as words when the speaker says them. The `asr-punctuate` service sits between Speakr and WhisperX and turns them into `. , ? !` and line breaks in every transcript, before Speakr stores it. The conversion lives in `scripts/spoken_punctuation.py`. Rebuild after changing it with `docker compose build asr-punctuate` and `make restart`.

To convert a text file by hand:

```bash
python3 scripts/spoken_punctuation.py < transcript.txt > punctuated.txt
```

## Chars/s in the ASR editor

Each row of the "Edit ASR Transcription" editor has a Chars/s badge: the sentence's character count divided by its duration. Normal speech is about 10 to 20. Red means above 25 (too fast: wrong timing or merged text), amber means below 5 (too slow: text padded over silence or a missing word). The column updates as you edit. It is defined in `speakr-patches/templates/components/asr-editor-pane.html`, a copy of Speakr v0.12.3's transcript pane with the badge added to each row. The `app` image builds on top of Speakr's own image. When upgrading Speakr, copy the new upstream file and add the badge again.
