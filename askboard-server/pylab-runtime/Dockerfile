# The Python Lab sandbox image (plan 11 section 4.4, "Runtime image"): one throw-away container per run.
#   docker compose build pylab-runtime        -> algoinsight-pylab:base
#
# What it holds: Python 3.12, the pinned package set of requirements.txt, the harness (/opt/lab/harness.py) and
# the `lab` module, and a non-root user `sandbox` (uid 10001). No compilers, no database drivers, no app code, no
# secrets. The runner (app/pylab/sandbox.py) starts it with no network, a read-only root, a 64 MB /tmp, capped CPU,
# memory and processes, as 10001:10001 with every capability dropped, and the command at the end of this file.
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libseccomp for the harness's own syscall filter (pyseccomp loads it through ctypes). Nothing else from apt.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libseccomp2 \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /opt/lab/requirements.txt
RUN pip install -r /opt/lab/requirements.txt \
 && python -c "import json, importlib.metadata as m; \
json.dump(sorted([{'name': d.metadata['Name'], 'version': d.version} for d in m.distributions()], \
key=lambda p: p['name'].lower()), open('/opt/lab/packages.json', 'w'), indent=1)"

RUN groupadd --gid 10001 sandbox \
 && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --shell /usr/sbin/nologin sandbox

COPY lab/ /opt/lab/

# Matplotlib's font list, built once here: runs start with an empty /tmp, and the harness copies this into it so
# a first plot doesn't spend a second scanning fonts.
RUN MPLCONFIGDIR=/opt/lab/mpl python -c "import matplotlib.font_manager" \
 && python -m compileall -q /opt/lab \
 && chmod -R a+rX,go-w /opt/lab

# The only environment a run sees (the container gets nothing from the host).
ENV MPLBACKEND=Agg \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_MAX_THREADS=1 \
    POLARS_MAX_THREADS=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp

USER 10001:10001
WORKDIR /tmp
CMD ["python", "-I", "-X", "faulthandler", "/opt/lab/harness.py", "/job/in/spec.json"]
