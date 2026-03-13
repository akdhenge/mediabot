import requests
import logging

logger = logging.getLogger(__name__)


class RadarrService:
    def __init__(self, url: str, api_key: str):
        self.base_url = url.rstrip("/")
        self.api_key = api_key
        self.headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}

    def _get(self, endpoint: str, params: dict = None):
        url = f"{self.base_url}/api/v3/{endpoint}"
        resp = requests.get(url, headers=self.headers, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def _post(self, endpoint: str, payload: dict):
        url = f"{self.base_url}/api/v3/{endpoint}"
        resp = requests.post(url, headers=self.headers, json=payload, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def search(self, query: str) -> list:
        try:
            results = self._get("movie/lookup", params={"term": query})
            return results[:5]
        except Exception as e:
            logger.error(f"Radarr search error: {e}")
            return []

    def add(self, movie: dict) -> tuple[bool, str]:
        try:
            # Check if already exists
            existing = self._get("movie")
            for m in existing:
                if m.get("tmdbId") == movie.get("tmdbId"):
                    return True, f"*{movie['title']}* is already in your Radarr library! 📚"

            # Get quality profiles
            profiles = self._get("qualityprofile")
            profile_id = profiles[0]["id"] if profiles else 1

            # Get root folders
            root_folders = self._get("rootfolder")
            root_path = root_folders[0]["path"] if root_folders else "/movies"

            payload = {
                "title": movie["title"],
                "tmdbId": movie["tmdbId"],
                "year": movie.get("year"),
                "qualityProfileId": profile_id,
                "rootFolderPath": root_path,
                "monitored": True,
                "addOptions": {
                    "searchForMovie": True
                },
                "images": movie.get("images", []),
                "titleSlug": movie.get("titleSlug", ""),
            }

            self._post("movie", payload)
            return True, f"✅ *{movie['title']}* added to Radarr! Searching for a download now..."
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 400:
                return True, f"*{movie['title']}* is already in your Radarr library! 📚"
            logger.error(f"Radarr add error: {e}")
            return False, f"Failed to add: {str(e)}"
        except Exception as e:
            logger.error(f"Radarr add error: {e}")
            return False, f"Failed to add: {str(e)}"

    def get_queue(self) -> list:
        try:
            result = self._get("queue")
            return result.get("records", [])
        except Exception as e:
            logger.error(f"Radarr queue error: {e}")
            return []
