import os
import logging
import json
import time

def setup_agent_logging(agent_name: str, level=logging.INFO):
    """
    Standardizes logging across all SmartClass agents.
    Supports JSON structured logging if environment variable LOG_FORMAT=json.
    """
    log_format = os.getenv("LOG_FORMAT", "text").lower()
    
    logger = logging.getLogger()
    logger.setLevel(level)
    
    # Clear existing handlers
    if logger.handlers:
        logger.handlers.clear()
        
    if log_format == "json":
        class JsonFormatter(logging.Formatter):
            def format(self, record):
                log_record = {
                    "timestamp": self.formatTime(record, self.datefmt),
                    "level": record.levelname,
                    "agent": agent_name,
                    "message": record.getMessage(),
                    "module": record.module,
                    "line": record.lineno
                }
                if record.exc_info:
                    log_record["exception"] = self.formatException(record.exc_info)
                return json.dumps(log_record)
        
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    else:
        logging.basicConfig(
            level=level,
            format=f"%(asctime)s [%(levelname)s] {agent_name} - %(name)s: %(message)s",
            force=True
        )
    
    return logging.getLogger(agent_name)
