"""Python Lab (plan 11): stage SQL results as DataFrames, run a script in a sandbox with no network, and see or
save its outputs.

Modules:
- `constants`: the platform limits and texts every part shares.
- `defaults`: each workspace's "Default" runtime environment.
- `limits`: the effective limits of a run (GET /python-lab/limits, 4.12).
- `storage`: where artifact files live.
- `sandbox`, `runner`, `jobs`, `artifacts`: one run in its own container, the job and log API, outputs (4.4, 4.5, 4.8).
- `checks`, `formatting`, `environments`, `scripts`, `datasets`: validate, Black, environments, saved scripts, and
  saving an output as a dataset (4.6, 4.7, 4.10, 4.11).
- `packages`: the base image's pinned package list (pylab-runtime/requirements.txt), for validate and environments.
- `schemas`: the request and reply models of app/api/python_lab.py.

The sandbox image itself is built from `pylab-runtime/` (its harness and `lab` module run inside the container,
never in the app).
"""
