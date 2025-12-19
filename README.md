## 微商客户分层 & 订单管理系统（课程大作业）

这是一个面向微商/私域的轻量 Web 系统：
- **客户访问（公开页）**：浏览产品介绍（不暴露订单/客户数据）
- **管理员访问（后台）**：录入订单、查询销量记录、管理产品与话术库
- **大数据作业亮点**：从业务数据做ETL，生成“数仓表/指标表”，计算 **RFM 分层** 与 **复购/流失预警**

### 1) 环境要求
- Python 3.10+

### 2) 安装依赖

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3) 配置环境变量
参考 `config.example.txt` 配置环境变量（推荐做法：创建 `.env` 或直接在系统环境变量里设置）。

必须项（都有默认值，课程项目可先不改）：
- `APP_SECRET`
- `ADMIN_USERNAME`
- `ADMIN_PASSWORD`
- `DB_URL`（默认 sqlite：`sqlite:///./data/app.db`）

### 3.1) 连接 MySQL（更“正规”的部署方式，Navicat 可直接管理）
1) 先在 MySQL 里建库，例如：`weishang`（字符集建议 `utf8mb4`）
2) 设置环境变量 `DB_URL`（把账号密码/地址/库名改成你的）：

```bash
DB_URL=mysql+pymysql://用户名:密码@127.0.0.1:3306/weishang?charset=utf8mb4
```

3) 启动项目后会自动建表（首次启动即可）

### 4) 启动

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问：
- 公开页：`http://127.0.0.1:8000/`
- 管理后台：`http://127.0.0.1:8000/admin`

### 5) 计算客户分层/指标（ETL）
两种方式：
- 在后台点击“刷新RFM分层”（会同时生成 `customer_rfm` 和 `daily_sales`）
- 或命令行执行：

```bash
python -m jobs.build_warehouse
```

### 6) 报告/答辩可写的“大数据技术点”
- **数据采集**：日常录入订单/客户信息（业务库：`orders/customers/products`）
- **数据清洗与建模**：客户去重（微信号/电话）、字段规范化（日期/金额）
- **离线ETL**：`jobs/build_warehouse.py` 从业务库抽取，生成数仓/指标表：
  - `customer_rfm`（R/F/M + 分层 + 流失预警）
  - `daily_sales`（按日汇总订单数、销售额）
- **可视化与决策**：后台看板展示“今日/累计/近7天”，RFM 页面用于精准触达与复购维护


