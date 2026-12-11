"""
Blue Hole keymap runtime internals.

``keymaps.keymap_utils`` is the public adapter; the modules here are its implementation, layered
bottom-up: state, native, cleanup, assignments, overrides, features.
"""
