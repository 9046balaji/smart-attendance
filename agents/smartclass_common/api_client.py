"""
SmartClass API Client
====================
HTTP client for integrating agents with the main backend API.
"""

import os
import json
import logging
from typing import Dict, Any, Optional
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class SmartClassAPIClient:
    """HTTP client for SmartClass backend API integration."""
    
    def __init__(self, base_url: str = None, api_key: str = None, timeout: int = 30):
        """
        Initialize API client.
        
        Args:
            base_url: Base URL of the API (default from env var)
            api_key: API key for authentication (default from env var)
            timeout: Request timeout in seconds
        """
        self.base_url = base_url or os.environ.get("SMARTCLASS_API_URL", "http://localhost:8000")
        self.api_key = api_key or os.environ.get("SMARTCLASS_API_KEY")
        self.timeout = timeout
        
        # Configure session with retries
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Set default headers
        self.session.headers.update({
            "Content-Type": "application/json",
            "User-Agent": "SmartClass-Agent/1.1.0"
        })
        
        if self.api_key:
            self.session.headers.update({
                "Authorization": f"Bearer {self.api_key}"
            })
    
    def health_check(self) -> Dict[str, Any]:
        """Check API health status."""
        try:
            response = self.session.get(f"{self.base_url}/health", timeout=self.timeout)
            response.raise_for_status()
            return {"status": "healthy", "data": response.json()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
    
    def get_faiss_bundle(self, section_id: str) -> Dict[str, Any]:
        """Download FAISS bundle for a section."""
        try:
            url = f"{self.base_url}/api/v1/faiss/bundles/{section_id}"
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            return {"success": True, "data": response.content}
        except Exception as e:
            logger.error(f"Failed to get FAISS bundle for {section_id}: {e}")
            return {"success": False, "error": str(e)}
    
    def upload_faiss_bundle(self, section_id: str, bundle_data: bytes) -> Dict[str, Any]:
        """Upload FAISS bundle for a section."""
        try:
            url = f"{self.base_url}/api/v1/faiss/bundles/{section_id}"
            files = {"bundle": ("bundle.zip", bundle_data, "application/zip")}
            response = self.session.post(url, files=files, timeout=self.timeout)
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"Failed to upload FAISS bundle for {section_id}: {e}")
            return {"success": False, "error": str(e)}
    
    def get_students(self, section: str = None, limit: int = 100) -> Dict[str, Any]:
        """Get student list from backend."""
        try:
            params = {"limit": limit}
            if section:
                params["section"] = section
            
            url = f"{self.base_url}/api/v1/students"
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"Failed to get students: {e}")
            return {"success": False, "error": str(e)}
    
    def submit_attendance_events(self, events: list) -> Dict[str, Any]:
        """Submit attendance events to backend."""
        try:
            url = f"{self.base_url}/api/v1/attendance/events"
            response = self.session.post(
                url, 
                json={"events": events}, 
                timeout=self.timeout
            )
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"Failed to submit attendance events: {e}")
            return {"success": False, "error": str(e)}
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get overall system status."""
        try:
            url = f"{self.base_url}/api/v1/system/status"
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"Failed to get system status: {e}")
            return {"success": False, "error": str(e)}
    
    def authenticate(self, username: str, password: str) -> Dict[str, Any]:
        """Authenticate with the backend and get access token."""
        try:
            url = f"{self.base_url}/api/v1/auth/login"
            response = self.session.post(
                url,
                json={"username": username, "password": password},
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            
            # Update session with new token
            if "access_token" in data:
                self.api_key = data["access_token"]
                self.session.headers.update({
                    "Authorization": f"Bearer {self.api_key}"
                })
            
            return {"success": True, "data": data}
        except Exception as e:
            logger.error(f"Authentication failed: {e}")
            return {"success": False, "error": str(e)}


# Convenience function for agents
def get_api_client() -> SmartClassAPIClient:
    """Get configured API client instance."""
    return SmartClassAPIClient()