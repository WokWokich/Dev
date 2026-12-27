# Core changelog

## 1.1.0

Added:
- `Core.caps` — public API facade. Scripts should import from `caps`, not
  from individual modules. Old modules remain as implementation.
- `Core.log` — human-readable output: `info`, `debug`, `warn`, `error`,
  `confirm`. Configured via `log.configure(debug=..., quiet=...)`.
- `Core.progress` — `progress.iter(items, label=..., total=...)` for
  determinate progress + auto-summary; `progress.spin(label=...)` for
  indeterminate.
- `Core.env` — `require_bins`, `require_modules` for fail-fast dependency
  checks. Raises `MissingDependency`.
- `Core.constants` — `EXIT_OK`, `EXIT_ERROR`, `EXIT_USAGE`.
- `Core.caps.run(main_fn)` — wraps main, converts common exceptions to
  `log.error` + exit code.
- `Core.io.backup(path, timestamped=...)` — copy to `.bak`.
- `Core.io.tempdir(prefix=..., dir=...)` — context manager.
- `Core.report.format_ok`, `format_fail` — pure string helpers.
- `Core.report.ok/fail` now accept `hint=` keyword.

Changed:
- `Core.args.add_standard_args` adds `--quiet` and `--yes`.
- `Core.args.resolve_template` now raises `LookupError` instead of
  `SystemExit(1)`. Wrap `main()` in `caps.run` to handle uniformly.

Migration:
- Existing scripts using `from Core import paths, clipboard, ...` continue
  to work. No code changes required.
- New scripts should use `from Core import caps, log, progress, env`.
- Scripts calling `args.resolve_template` and expecting `SystemExit`:
  either wrap `main()` in `caps.run`, or catch `LookupError`.
