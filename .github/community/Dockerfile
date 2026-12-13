FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
COPY pyproject.toml /policy/pyproject.toml
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('/policy/pyproject.toml','rb'))['project']['dependencies']))" > /tmp/requirements.txt && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && \
    pip install --no-cache-dir -r /tmp/requirements.txt 'bandit==1.9.4'
