# Upstream copy

The files in this directory come from
[vibe-coding-wand](https://github.com/DocWorkBox/vibe-coding-wand), directory
`sogou-revival/`, at commit `f41acac` (`f41acacaee70bcbc13d2079abcacf71ad161918c`,
2026-12-08). That commit added them and no later commit changed them. `LICENSE`
is the repository's licence, MIT.

| File | sha256 |
| --- | --- |
| `sogou_revival_server.py` | `ad301e3152b8d6a1f3b6ef08ee7c2eb372a55144df75bffcbc29f290361246c8` |
| `generate_certs.py` | `0df153ef3b4b886d1e89485b9651cfb7b8cb5a8f692984f085646565ff185e11` |
| `test_revival_server.py` | `6b67c3f927bb94d248f542fca24e4691a4cce2e012ebd9197d52d0ceaee43598` |
| `PROTOCOL_REPORT.md` | `f3fc013ad8e65469c7fee18baef8f652eb4165a9eaae8c845db53580156233bd` |
| `LICENSE` | `7c0705c3cbf156fa5b2b8fb2188a11a43f64d74d56e9c39c472c5ae9230ff339` |

Never edit them. `tests/test_vendor.py` fails when one byte of these five files
differs from the table above, so the table is the only place a change goes. To
compare against a checkout of the upstream repository, run this for each file:

```sh
git -C <vibe-coding-wand> show f41acac:sogou-revival/<file> | cmp - vendor/sogou-revival/<file>
```

Our changes are in `src/pen_hub/revival.py`. It imports
`sogou_revival_server` and rebinds its functions at import time, and each
rebinding names the upstream function and lines it replaces.
