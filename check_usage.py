from utils.database import run_query

print(run_query("PRAGMA table_info(customer_usage)"))
