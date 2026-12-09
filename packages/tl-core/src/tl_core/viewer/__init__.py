"""The viewer pane's core rules (ADR-0033 decisions 5 and 10, P2-VP2-S2).

``origin`` decides whether an address may be the viewer's origin (pure, shared by the settings
write check and the web mount); ``pane`` decides whether the pane exists for a project.
"""
