FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 国内环境构建依赖时建议用镜像源（可在构建时用 --build-arg 覆盖）
ARG PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -i ${PIP_INDEX_URL} --trusted-host mirrors.cloud.tencent.com -r /app/requirements.txt

COPY app /app/app
COPY jobs /app/jobs

# 用于本地/容器持久化：上传图片、sqlite（如果你不用mysql也可）
RUN mkdir -p /app/data/static/uploads

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]






