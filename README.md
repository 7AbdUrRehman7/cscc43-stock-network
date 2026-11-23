# cscc43-stock-network
CSCC43 Fall 2026 final project: a social network for stocks (Python and PostgreSQL)

## Running Instructions

### 1. Initial Setup (First Time Only)

```bash
# Clone repository (ensure SSH agent forwarding is active)
git clone git@github.com:7AbdUrRehman7/cscc43-stock-network.git
cd cscc43-stock-network

# Create virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Start & Run (Also Use After VM Restarts)

```bash
cd ~/cscc43-stock-network

# Start PostgreSQL (skip if already started by a teammate)
sudo -u postgres /data/pg19/bin/pg_ctl -D /data/pg19/data -l /home/postgres/pg_server.log start

# Activate environment and run app
source .venv/bin/activate
python app/main.py
```

### 3. Useful Checks

```bash
# Verify PostgreSQL is accepting connections
/data/pg19/bin/pg_isready -h localhost -p 5432

# Stop PostgreSQL (if needed)
sudo -u postgres /data/pg19/bin/pg_ctl -D /data/pg19/data stop
```

## Viewing Data in Databases
```bash
sudo -u postgres /data/pg19/bin/psql -d stocknet
\dt
SELECT * FROM table_name LIMIT 20;
```