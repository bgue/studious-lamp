"""Shared test helpers of the repository (P2-UX2-TH1).

Dev-only: the root `dev` dependency group installs it; no runtime package depends on it and it is
not shipped. Helper modules that a test in another directory imports live here, grouped by the
module or package they came from (`tui`, `materials`, `awp`, ...). Tests import them as
`from tl_testkit.<group> import <module>`; none puts another directory on `sys.path`
(`dev/tests/test_no_cross_dir_sys_path.py`).
"""
