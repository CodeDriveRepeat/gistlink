# GistLink native transforms

Optional PyO3 compression transforms for [GistLink](https://github.com/CodeDriveRepeat/gistlink).
The core library works without this extension.

Build with `maturin build --release` in this directory, then install the wheel
from `target/wheels/`. Install `gistlink[fast]` separately for the Python zstd
binding used by fallback decoding.

Based on work by [AstralCompression Creator](https://github.com/tomblanchard312/astralcompression).
Distributed under the MIT License with Attribution Requirement; see LICENSE.
