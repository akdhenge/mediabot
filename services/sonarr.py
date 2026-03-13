import requests
import logging

logger = logging.getLogger(__name__)


class SonarrService:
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
            results = self._get("series/lookup", params={"term": query})
            return results[:5]
        except Exception as e:
            logger.error(f"Sonarr search error: {e}")
            return []

    def add(self, series: dict) -> tuple[bool, str]:
        try:
            # Check if already exists
            existing = self._get("series")
            for s in existing:
                if s.get("tvdbId") == series.get("tvdbId"):
                    return True, f"*{series['title']}* is already in your Sonarr library! 📚"

            # Get quality profiles
            profiles = self._get("qualityprofile")
            profile_id = profiles[0]["id"] if profiles else 1

            # Get language profiles (Sonarr v3)
            try:
                lang_profiles = self._get("languageprofile")
                lang_profile_id = lang_profiles[0]["id"] if lang_profiles else 1
            except Exception:
                lang_profile_id = 1

            # Get root folders
            root_folders = self._get("rootfolder")
            root_path = root_folders[0]["path"] if root_folders else "/tv"

            payload = {
                "title": series["title"],
                "tvdbId": series["tvdbId"],
                "year": series.get("year"),
                "qualityProfileId": profile_id,
                "languageProfileId": lang_profile_id,
                "rootFolderPath": root_path,
                "monitored": True,
                "seasonFolder": True,
                "addOptions": {
                    "searchForMissingEpisodes": True,
                    "monitor": "all"
                },
                "images": series.get("images", []),
                "titleSlug": series.get("titleSlug", ""),
                "seasons": series.get("seasons", []),
            }

            self._post("series", payload)
            return True, f"✅ *{series['title']}* added to Sonarr! Searching for episodes now..."
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 400:
                return True, f"*{series['title']}* is already in your Sonarr library! 📚"
            logger.error(f"Sonarr add error: {e}")
            return False, f"Failed to add: {str(e)}"
        except Exception as e:
            logger.error(f"Sonarr add error: {e}")
            return False, f"Failed to add: {str(e)}"

    def get_queue(self) -> list:
        try:
            result = self._get("queue")
            return result.get("records", [])
        except Exception as e:
            logger.error(f"Sonarr queue error: {e}")
            return []
