# Security

## Design rules
* **No shell.** Every FFmpeg call is an argument list passed to `subprocess` without `shell=True`,
  so file names with spaces, `&`, `;` or quotes cannot run commands.
* **Safe YAML.** Project and clip files are read with `yaml.safe_load`, which cannot create Python
  objects or run code. A test checks that a `!!python/object` tag is rejected.
* **Secrets stay local.** `THESTATSAPI_KEY` is read from the environment (or a `.env` you point to
  with `--env-file`). It is sent only to `https://api.thestatsapi.com` in an `Authorization` header,
  with a 30 s timeout and TLS verification left on. It is never printed, logged, written to
  `stats.json`, or included in error messages (a test checks this).
* **Validated IDs.** Player, season and competition IDs must match `pl_…`, `sn_…`, `comp_…` before
  they are placed in a URL, so a crafted ID cannot change the request path.
* **Nothing installed at runtime.** Ultralytics' auto-install is turned off (`YOLO_AUTOINSTALL=false`);
  dependencies come only from `pyproject.toml`.
* **Fixed download sources.** Fonts come from fixed `https://raw.githubusercontent.com/google/fonts/`
  URLs and are size-checked; YOLO weights are fetched by Ultralytics from its official release.
* **Git ignores** `.env*`, keys, all video/audio/image files, outputs, stats JSON and model weights.

## Things to know
* **Model weights are code.** `.pt` files load through PyTorch pickle. Only use the default
  `yolo11n.pt` or weights you trained yourself; never a `.pt` from an unknown source.
* **Footage rights.** Broadcast footage and music are usually owned by leagues, broadcasters or
  labels. Keep them out of the repository and make sure you may use them.
* **Personal data.** Stats and clips identify real players. Keep project files and outputs in
  private storage.

## Reporting
Open a private security advisory on GitHub (Security → Advisories → Report a vulnerability).
