# SG-Gateway protected release experiment

This branch is an isolated experiment for the public release format.

Goals:

- keep the development repository private;
- publish only installable release artifacts;
- do not ship plain `.py` application sources in the public artifact;
- keep templates/static assets and third-party runtimes available to the installer;
- preserve clean install/update/rollback behavior;
- verify the protected artifact in CI before publication.

Non-goal: claiming that client-side software can be made impossible to reverse engineer.
The target is to remove directly reusable source code from the public package and raise
the reverse-engineering cost without weakening runtime integrity.

The current stable 23.03 checkpoint is not modified by this experiment.
