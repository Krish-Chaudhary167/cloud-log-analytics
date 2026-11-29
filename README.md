# Cloud-Based Log Analytics Pipeline

A cloud computing system that collects, stores, processes and analyzes application and user-activity logs. A RESTful service on **AWS EC2** receives mock log data and stores it in **AWS S3**. The logs are then processed with **Hadoop HDFS and MapReduce** to compute error trends, daily active users, request counts and possible security anomalies. The aggregated results are stored in **MongoDB (NoSQL)** and shown on a live analytics dashboard.


## Dashboard

The live Flask + Chart.js dashboard visualizes the aggregated MongoDB metrics with interactive controls:

![Dashboard overview — KPI cards, endpoint requests, and daily active users](docs/dashboard_top.png)

![Dashboard details — hourly traffic and errors, error rate by hour, and security anomalies](docs/dashboard_bottom.png)

- **5 KPI summary cards** with contextual details (daily request average, top endpoint share, peak error hour, error-rate health status badge, Peak/Avg/Min DAU, and total failed login attempts)
- **Requests per endpoint** horizontal bar chart showing funnel distribution and traffic share percentages
- **Daily active users (DAU)** bar chart with day-of-week labels, weekend/peak shading, and a 7-day average reference line
- **Hourly traffic & errors** trend chart with **Traffic vs Errors**, **Errors only**, and **Error rate (%)** view toggles plus a per-day filter dropdown
- **Error rate by hour of day (%)** bar chart highlighting the 2–4 PM spike by severity threshold
- **Security anomalies** table showing attacker IPs (`>= 20` HTTP `401` attempts), proportional attempt bars, share of failed logins, and `Critical` / `High` / `Medium` severity badges
- **Refresh** and **Auto-refresh (30s)** header controls

<!--
Optional screenshots you can add to the docs/ folder and uncomment:
![S3 bucket](docs/01-s3-bucket.png)
![Hadoop daemons (jps)](docs/02-jps-hadoop.png)
![MapReduce job](docs/04-mapreduce-job.png)
![MongoDB collections](docs/05-mongodb-collections.png)
-->

## Architecture

<img width="2400" height="1110" alt="image" src="https://github.com/user-attachments/assets/296625e2-303e-467e-ba47-1420f2d0bb3e" />


| Stage | Component | What it does |
|---|---|---|
| 1 | Mock log generator | Creates realistic web-traffic logs, including planted error spikes and brute-force attackers |
| 2 | RESTful API (Flask on EC2) | `POST /logs` receives log batches. `GET /analytics` returns results as JSON. `GET /` serves the dashboard |
| 3 | AWS S3 | Stores raw log batches, organized by date (`logs/YYYY-MM-DD/batch-*.log`) |
| 4 | HDFS + MapReduce | Distributed storage and processing of the logs using Hadoop Streaming with Python |
| 5 | MongoDB Atlas | Stores the aggregated results, one collection per metric |
| 6 | Analytics dashboard | Single web page with KPI cards and charts, served by the Flask API |

## Technologies

| Component | Technology | Purpose |
|---|---|---|
| Cloud compute | AWS EC2 (Ubuntu 24.04, c7i-flex.large) | Hosts the REST API and the Hadoop processing |
| Data collection | AWS S3 | Stores incoming log files |
| Big data | Hadoop 3.3.6 (HDFS, YARN, MapReduce), pseudo-distributed mode | Distributed storage and log processing |
| Database | MongoDB Atlas (M0 free tier) | Stores aggregated analytics |
| API | Python, Flask, boto3, pymongo | Receives logs and exposes analytics |
| Frontend | HTML, Chart.js | Charts for the analytics dashboard |
| Security | IAM user and IAM role, security groups, `.env` for secrets | Least-privilege access to AWS services |

## Log format

One line per request, comma-separated:

```
timestamp,user_id,ip,endpoint,method,status,response_time_ms
2026-11-25 14:32:10,user12,192.168.1.34,/cart,GET,200,123
```

The generator plants realistic traffic patterns and anomalies across 7 full calendar days:

- **400 registered users** with mapped IPs, weekday/weekend active cohorts, and Zipf-weighted request frequencies so Daily Active Users fluctuates naturally
- **8 endpoints** weighted like a real web funnel (`/home` and `/products` highest, `/checkout` lowest)
- **Diurnal hourly traffic curve** (low overnight volume, busy daytime and evening hours)
- **Error spike between 2 PM and 4 PM** (plus an occasional incident spike)
- **4 attacker IPs** with distinct brute-force intensities repeatedly failing `/login` with status `401`

## MapReduce jobs

Each job is a Python mapper and reducer run with Hadoop Streaming.

| Job | Mapper emits | Reducer produces | MongoDB collection |
|---|---|---|---|
| `requests_per_endpoint` | `endpoint -> 1` | request count per endpoint | `requests_per_endpoint` |
| `errors_per_hour` | `hour -> (1, is_error)` | total requests and errors per hour | `errors_per_hour` |
| `daily_active_users` | `date -> user_id` | number of unique users per day | `daily_active_users` |
| `anomalies` | `ip -> 1` for each 401 response | IPs with 20 or more failed requests | `anomalies` |

## Results

From a 10,000-request run across 7 days on EC2:

| Metric | Value |
|---|---|
| Total requests | 10,000 (~1,429/day avg, top endpoint `/home` at 23.3%) |
| Total errors (4xx/5xx) | 935 (9.35%, peak 32 errors at 14:00) |
| Daily active users | Peak 204 / Avg 180.7 / Min 141 |
| Suspicious IPs detected | 4 (364 failed login attempts) |

The DAU chart reflects natural weekday peaks and weekend dips against the 7-day average, the hour-of-day chart highlights the planted 2 to 4 PM error spike, and the anomaly table ranks all 4 attacker IPs by severity.

## Project structure

```
cloud-log-analytics/
├── api/
│   └── app.py                  Flask REST API (/logs, /analytics, dashboard)
├── generator/
│   ├── generate_logs.py        mock log generator
│   └── send_logs.py            sends generated logs to the API
├── mapreduce/
│   ├── requests_per_endpoint/  mapper.py, reducer.py
│   ├── errors_per_hour/        mapper.py, reducer.py
│   ├── daily_active_users/     mapper.py, reducer.py
│   ├── anomalies/              mapper.py, reducer.py
│   └── local_test.py           runs map -> sort -> reduce locally for testing
├── loader/
│   ├── loader.py               HDFS output -> MongoDB
│   └── test_connection.py      checks the MongoDB connection
├── dashboard/
│   └── index.html              analytics dashboard (Chart.js)
├── scripts/
│   └── run_pipeline.sh         runs the whole pipeline with one command
├── docs/                       screenshots
├── requirements.txt
└── README.md
```

## Setup and run

### 1. Local setup

```bash
git clone https://github.com/Krish-Chaudhary167/cloud-log-analytics.git
cd cloud-log-analytics
python -m venv venv
# Windows: venv\Scripts\activate    Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root (it is listed in `.gitignore` and must never be committed):

```
AWS_ACCESS_KEY_ID=your_key           # local use only; on EC2 use an IAM role
AWS_SECRET_ACCESS_KEY=your_secret    # local use only
AWS_DEFAULT_REGION=ap-south-1
S3_BUCKET=your-bucket-name
MONGO_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
MONGO_DB=log_analytics
```

### 2. Test the MapReduce logic locally

```bash
python generator/generate_logs.py --count 5000 --days 7
python mapreduce/local_test.py requests_per_endpoint
python mapreduce/local_test.py anomalies
```

### 3. Deploy on AWS

1. Create an S3 bucket.
2. Launch an Ubuntu EC2 instance (4 GB RAM or more) with an IAM role that allows S3 access. Open port 5000 in the security group only to your own IP.
3. Install Java 11 and Hadoop 3.3.6 and configure pseudo-distributed mode. Then run `hdfs namenode -format`, `start-dfs.sh` and `start-yarn.sh`.
4. Create a MongoDB Atlas free cluster and allow the EC2 server's IP under Network Access.
5. Install the AWS CLI on the server and clone this repository.

### 4. Run the pipeline

On the EC2 server, start the API:

```bash
source ~/venv/bin/activate
nohup python api/app.py > api.log 2>&1 &
```

From any machine, send logs to the API:

```bash
python generator/send_logs.py http://<EC2_PUBLIC_IP>:5000
```

On the EC2 server, process everything with one command:

```bash
./scripts/run_pipeline.sh
```

The script syncs logs from S3, loads them into HDFS, runs the 4 MapReduce jobs and loads the results into MongoDB. Then open `http://<EC2_PUBLIC_IP>:5000` to see the dashboard.

## Hadoop configuration notes

| Setting | Value | Reason |
|---|---|---|
| `dfs.replication` | 1 | Single node. A real cluster would use 3 |
| `yarn.nodemanager.resource.memory-mb` | 3072 | Fits within the 4 GB instance |
| `mapreduce.map.memory.mb` / `mapreduce.reduce.memory.mb` | 512 | Small containers for a small machine |
| `yarn.nodemanager.vmem-check-enabled` | false | Avoids healthy tasks being killed by the virtual-memory check |

## Security

- Secrets (AWS keys, MongoDB connection string, `.pem` key) are kept in `.env` or outside the repository and are excluded by `.gitignore`.
- The EC2 server reads S3 through an IAM role, so no AWS keys are stored on it.
- The EC2 security group allows SSH and port 5000 only from the developer's IP.
- MongoDB Atlas accepts connections only from the allowed IP list.

## Author

Krish Chaudhary,
Kudrat Aggarwal
