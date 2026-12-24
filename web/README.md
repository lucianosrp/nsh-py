# nsh-py on the web (preview)

nsh-py apps run in a browser: Pyodide runs the Python, and NSH's DOM
backend renders it, with Python handlers, signals, `@nsh.computed`,
`nsh.table`, `nsh.card` and timers. The same app file runs on desktop and
on the web. NSH 0.11.0, Pyodide 314.0.7, stable Rust. Not a supported
target yet: no wheels, no CI.

NSH 0.5.0 has our emscripten libc fix
([longbridge/nsh#896](https://github.com/longbridge/nsh/pull/896)), so
this builds from the released crates with no patches.

## Try it

```sh
sh web/pyodide/build.sh                      # one-time setup: see the script's header
python3 -m http.server -d web/pyodide/site 8766
# http://localhost:8766/                      the counter (site/counter.py)
# http://localhost:8766/?app=examples/poll.py any of the repo's examples
```

Or from your own script: pass `platform="web"` to `nsh.run` and run it
as usual. It serves the page and the script's folder on localhost and
opens your browser; save and refresh to see changes. In the browser,
`nsh.run` ignores it, so the same file works in both places.

```python
nsh.run(App, platform="web")                 # uv run python app.py -> a browser tab
```

The web wheel carries its own copy of `nsh`'s Python: after changing
`python/nsh/`, run `build.sh` again (quick when no Rust changed).

## How it works (`web/pyodide/`)

The whole extension (PyO3 + NSH core/engine/base + `nsh-platform-web`) is
built as one Pyodide side module (`wasm32-unknown-emscripten`). In the page:

1. Pyodide loads. The page then makes NSH's player (`createPlayer` in
   `nsh.js`), which wants to load an `nsh.wasm` of its own. The page gives
   it an empty module to compile.
2. The player asks `WebAssembly.instantiate` for that module's instance. A
   hook in `index.html` answers: `micropip` installs the wheel, and Pyodide
   instantiates the extension, with the player's `nsh` imports (text
   measuring, fonts, `submit`, `request_pump`, ...) added.
3. The hook gives the player the extension's instance, with Pyodide's
   memory, and goes away.
4. The app runs (`counter.py`, or `?app=examples/<name>.py`: `build.sh`
   copies `examples/` next to the page): on the web `nsh.run()` registers
   the root with `nsh_platform_web::set_root`, starts the engine queue and
   returns. `player.runRust()` starts it; the engine runs on the page's
   main thread (`LocalEngine`), pumped by JS.

Verified in a browser on NSH 0.5.0 (2026-11-12): the counter, the poll
and the stopwatch (a class component with `nsh.set_interval`). Earlier, on
0.4.0 (Pyodide 314.0.7 and, before the toolchain switch, 0.29.5): the counter's +1/−1 call the Python handlers and the bound text
and `class_` update; in the poll, voting re-sorts the table and updates
the vote count; `nsh.set_interval`/`set_timeout` fire, and
`nsh.call_soon` called before the app starts runs once its pump does.

`nsh.js` is NSH's own file, unchanged. It isn't in the repo: `build.sh`
copies it from the `nsh-platform-web` crate in `Cargo.lock`, so it always
fits the extension. The hook relies on two things in its `Player.load`:
that it takes a `Response` as `options.wasm`, and that it calls the global
`WebAssembly.instantiate(module, imports)`. Check them when you update NSH.

## NSH 0.11.0 (2026-12-24)

Skips 0.9 and 0.10. Until now the repo had a copy of `nsh.js` with one
option added (`instantiate`, in `Player.load`), and each update merged our
change into the new file. The hook in `index.html` does that job now, so
the copy is gone. The wheel is 6.1 MB (7.9 MB on 0.8.1). Checked in a
browser: the counter, the poll and the toggles call their Python handlers
and show the result.

## NSH 0.8.1 (2026-12-04)

Upstream's `nsh.js` grew again (browser hosts for wasm-bindgen glue,
stubs for unused intrinsics, `nsh_part_*` gates for the parts of
`nsh/base` a runtime links). The new loading code all sits in the
compile-it-ourselves branch of `Player.load`, so a three-way merge of our
patch (0.7.0 → ours) onto 0.8.1's file applied with no conflicts. The
part gates run after instantiation on both paths, so Pyodide-loaded
modules register their parts too. The wheel is 7.9 MB. Checked in a
browser: the poll renders and voting re-sorts the table.

## NSH 0.7.0 (2026-11-25)

Skips 0.6.x for the web (the desktop pin went 0.5.1 → 0.6.1 → 0.7.0, but
`site/nsh.js` stayed on 0.5.1 until now). Upstream's `nsh.js` grew from
8.8k to 11k lines (windows, on-demand side modules, file drop), none of
it in the part of `Player.load` we hook: a three-way merge of our patch
(0.5.1 → ours) onto 0.7.0's file applied with no conflicts, so
`site/nsh.js` is 0.7.0's file with the same one `instantiate` option.
The Rust root now declares its `main` window (0.7 shows nothing on the
desktops without one); off the desktops that window shows its content
in the page, so the web needs nothing more. The wheel is 7.3 MB.
Checked in a browser: the counter's +1 and the poll's voting (the table
re-sorts) call the Python handlers.

## NSH 0.5.1 (2026-11-15)

A bug-fix release with no API changes. Upstream's `nsh.js` gained 173
lines (text input, screen reader and touch scrolling fixes), none in
`Player.load`, so their diff applied cleanly over our copy:
`site/nsh.js` is 0.5.1's file with the same one `instantiate` option.
Not checked in a browser yet.

## NSH 0.5.0 (2026-11-12)

No Rust changes. `nsh.js` moved some browser code into `web/browser/*.js`
modules, but `Player.load` is unchanged where we hook it, so
`site/nsh.js` is 0.5.0's file with the same one `instantiate` option.
The wheel is 7.0 MB (6.4 MB on 0.4.0).

## NSH 0.4.0 port (2026-11-10)

What changed from the 0.3.0 spike:

- **`nsh.js`.** 0.4.0 rewrote the player (`runModule`, a browser JS
  host, side modules), but `Player.load` still builds the import object
  and then compiles and instantiates: the hook is the same one
  `instantiate` option around that part. `runRust()` is unchanged.
- **Engine queue and timers** (new on main): no changes needed. The queue
  is a `Mutex` and a `Waker`, which work without threads; waking the pump
  asks the page for an `nsh_pump`. `nsh.run()` on the web now calls
  `queue::begin()` so jobs posted before the page starts the app wait for
  it. Top-level Python run by the page is not "in the engine", so its
  signal writes go through the queue, as from a worker thread on desktop.
- **libc.** `nsh-core` 0.4.0 still had the bug (fixed in 0.5.0).
- **Toolchain: now stable.** Pyodide 314.0.7 (Python 3.14, emscripten
  5.0.3, ABI `pyemscripten_2026_0`) and the repo's pinned Rust 1.99.1 with
  its `wasm32-unknown-emscripten` target. No nightly, no `-Zbuild-std`,
  no custom sysroot. pyodide-build must run on Python 3.14. maturin 1.16
  writes the PEP 783 tag. ABI checks on the module: legacy wasm
  exceptions (`try`, no `try_table`), no `invoke_*`, `emscripten_longjmp`
  or `__wasm_setjmp` imports. Pyodide's own Rust pin is 1.93.0; 1.99.1
  works too.

| Build | Toolchain | Module | Brotli | Wheel |
|---|---|---|---|---|
| NSH 0.3.0 (before) | nightly + build-std, Pyodide 0.29.5 | 12.8 MB | 3.2 MB | 4.6 MB |
| NSH 0.4.0 | nightly + build-std, Pyodide 0.29.5 | 20.2 MB | 4.0 MB | 6.3 MB |
| NSH 0.4.0 (now) | stable 1.99.1, Pyodide 314.0.7 | 20.3 MB | 4.1 MB | 6.4 MB |

The +60% comes from NSH 0.4.0 itself (more nsh-base parts, math
typesetting, HTML parsing, syntax highlighting), all linked because
`nsh_base::registry()` registers everything. Still no size work at all
(release profile is `lto = "thin"`, no `opt-level = "s"`, no wasm-opt).
A cold release build takes about 3 minutes.

## What's left

- **Size.** 0.4.0's nsh-base has `parts` and `registry_of(..)`, so a
  web-only registry of the parts nsh-py uses no longer needs a patched
  nsh-platform-web. Then a size profile and wasm-opt (`web/PLAN.md`).
- **The hook.** An "adopt this instance" option in NSH's player would
  replace half of it. To propose upstream.
- **Not done:** headless tests on wasm (nsh-testing's driver is off
  there); a panic-to-exception test; the page hook should become a small
  JS loader we ship (`nsh-py.js`); `nsh.run()` options (title, size) are
  ignored on the web; one app per page (the root is taken once); dark
  mode, fonts and assets untested; Python's `KeyboardInterrupt` n/a.
- **Testing note:** the preview browser's coordinate and text-selector
  clicks didn't reach NSH's buttons in the poll; accessibility-ref clicks
  and dispatched pointer events did.
