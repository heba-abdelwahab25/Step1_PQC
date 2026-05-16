import logging
import json
from datetime import datetime, timezone
from flask import request, has_request_context

class CBOMFormatter(logging.Formatter):
    def __init__(self, app_name="Unknown"):
        super().__init__()
        self.app_name = app_name

    def format(self, record):
        # Extract request context if running in Flask
        req_path = "N/A"
        if has_request_context():
            req_path = f"{request.method} {request.full_path}"
            
        # Or fall back to record attribute if manually passed
        req_path = getattr(record, 'request', req_path)

        log_record = {
            "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
            "app_name": self.app_name,
            "level": record.levelname,
            "message": record.getMessage(),
            "algorithm": getattr(record, 'algorithm', "NONE"),
            "request": req_path,
        }
        
        # Include exception info if present
        if record.exc_info:
            log_record["exception"] = self.formatException(record.exc_info)
            
        return json.dumps(log_record)

def setup_logger(app_name: str) -> logging.Logger:
    """
    Initializes and configures the logger for the given app.
    Ensures that logs are emitted in JSON format for CBOM telemetry.
    """
    logger = logging.getLogger(app_name)
    logger.setLevel(logging.INFO)
    
    # Avoid adding multiple handlers if setup_logger is called multiple times
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = CBOMFormatter(app_name=app_name)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
    # Prevent propagation to the root logger to avoid duplicate standard logs
    logger.propagate = False 
    
    return logger
