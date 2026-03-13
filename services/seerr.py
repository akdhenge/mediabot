import requests
import logging

logger = logging.getLogger(__name__)


class SeerrService:
    def __init__(self, url: str, api_key: str):
        self.base_url = url.rstrip("/")
        self.headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}

    def get_pending_requests(self) -> list:
        try:
            resp = requests.get(
                f"{self.base_url}/api/v1/request",
                headers=self.headers,
                params={"filter": "pending", "take": 20},
                timeout=10,
            )
            resp.raise_for_status()
            return resp.json().get("results", [])
        except Exception as e:
            logger.error(f"Seerr get_pending error: {e}")
            return []

    def approve_request(self, request_id: int) -> bool:
        try:
            resp = requests.post(
                f"{self.base_url}/api/v1/request/{request_id}/approve",
                headers=self.headers,
                timeout=10,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Seerr approve error: {e}")
            return False

    def get_media_details(self, tmdb_id: int, media_type: str) -> dict:
        try:
            endpoint = "movie" if media_type == "movie" else "tv"
            resp = requests.get(
                f"{self.base_url}/api/v1/{endpoint}/{tmdb_id}",
                headers=self.headers,
                timeout=10,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Seerr get_media_details error: {e}")
            return {}

    def decline_request(self, request_id: int) -> bool:
        try:
            resp = requests.post(
                f"{self.base_url}/api/v1/request/{request_id}/decline",
                headers=self.headers,
                timeout=10,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"Seerr decline error: {e}")
            return False
