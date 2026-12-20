I rebuilt my GitHub skill folder last night. Four scripts, 12 files, zero API keys.

The part I didn't expect: writing the install script took longer than the scripts themselves. Half my test runs failed because the venv couldn't find Pillow, and the other half because my font fallback picked a Chinese font for English text.

Fixed it by checking glyph coverage per character. Took 20 minutes. Works on macOS and Ubuntu now.

Repo's in the reply if you want to poke at it. What broke first when you tried it?
