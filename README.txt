RetailPulse dashboard permissions hotfix

Why this change:
The dashboard image runs as UID 10001. Airflow containers commonly create
shared files with GID 0 (root group). Running the dashboard as UID 10001 and
GID 0 keeps it non-root while allowing group-readable report files to be read.
The report mount remains read-only and the dashboard remains bound to localhost.

Apply:
1. Extract this ZIP into the project root and overwrite docker-compose.dashboard.yml.
2. From the project root, run:

   docker compose -f docker-compose.yml -f docker-compose.dashboard.yml up -d --force-recreate dashboard

3. Refresh http://localhost:8501.

If the error remains, collect diagnostics with:

   docker compose -f docker-compose.yml -f docker-compose.dashboard.yml exec dashboard sh -lc 'id; ls -ldn /app/data /app/data/reports; ls -ln /app/data/reports/latest.json /app/data/reports/latest_daily_sales.csv'

Do not change Airflow volumes or delete the reports directory.
