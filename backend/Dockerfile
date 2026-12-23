FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=300 \
    PIP_RETRIES=20 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# 仅复制依赖声明并先安装基础依赖，业务代码变更时复用依赖层缓存。
COPY pyproject.toml ./
RUN python - <<'PY' > /tmp/requirements.txt
import tomllib

data = tomllib.load(open("pyproject.toml", "rb"))
print("\n".join(data["project"]["dependencies"]))
PY
RUN pip install --index-url https://pypi.tuna.tsinghua.edu.cn/simple -r /tmp/requirements.txt

COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
