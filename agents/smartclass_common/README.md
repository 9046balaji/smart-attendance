# SmartClass Common Library

Shared utilities and components for the SmartClass Attendance System agents.

## Components

- **FAISSIndex**: Thread-safe FAISS index wrapper with encryption and DPDP compliance
- **Crypto utilities**: AES-256-GCM encryption for biometric data protection
- **Logging**: Centralized logging configuration for all agents

## Installation

```bash
pip install -e .
```

## Usage

```python
from smartclass_common.faiss_search import FAISSIndex
from smartclass_common.crypto import encrypt_bytes, decrypt_bytes
from smartclass_common.logging import setup_agent_logging

# Initialize logging
logger = setup_agent_logging("my-agent")

# Create FAISS index
index = FAISSIndex("data/index.bin", auto_load=True)
```

## Version History

- **1.1.0**: Production release with encryption and DPDP compliance
- **1.0.0**: Initial release