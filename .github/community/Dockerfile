FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

# pypandoc needs the executable before the offline DOCX tests run.
RUN apt-get update && \
    apt-get install -y --no-install-recommends pandoc && \
    find /var/lib/apt/lists -type f -delete

COPY pyproject.toml /policy/pyproject.toml
RUN python -c "import tomllib; p=tomllib.load(open('/policy/pyproject.toml','rb'))['project']; print('\n'.join(p['dependencies'] + p['optional-dependencies']['test']))" > /tmp/requirements.txt && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && \
    pip install --no-cache-dir -r /tmp/requirements.txt 'bandit==1.9.4' 'build>=1.2,<2' wheel setuptools
