"""The notifier: fixed templates, classes, caps, quiet hours, the safety fan-out, the feed, meters.

ADR-0038 (notices) and ADR-0037 d13, d16 (cost). Import by path: ``tl_core.channels.notify.worker``,
``...fanout``, ``...templates``. Nothing here reads the wall clock: the clock is injected.
"""
