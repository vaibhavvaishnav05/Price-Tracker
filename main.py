from logging_config import setup_logging
from scheduler import start_scheduler
 
if __name__ == "__main__":
    setup_logging()
    start_scheduler()