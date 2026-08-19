---
name: Python package installation
description: The managed Python installer may infer local module names as third-party packages.
---

When installing Python dependencies in this workspace, temporarily stage Python source outside the workspace if the managed installer incorrectly infers local module names as packages.

**Why:** The installer scans visible Python files and can add imports such as command-module names to dependency resolution, causing an otherwise valid install to fail.

**How to apply:** Stage the source, install the intended package in a clean root, then restore the source and verify the dependency declaration.