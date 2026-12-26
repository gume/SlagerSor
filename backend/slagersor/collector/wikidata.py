from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .http import JsonHttpClient


@dataclass
class WikidataDate:
    qid: str
    year: int
    date: str
    url: str


def _qid_from_uri(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _year_from_wikidata_time(value: str) -> tuple[int, str] | None:
    match = re.match(r"^[+-]?(\d{1,4})-(\d{2})-(\d{2})", value or "")
    if not match:
        return None
    year_str = match.group(1).zfill(4)
    date_str = f"{year_str}-{match.group(2)}-{match.group(3)}"
    return int(year_str), date_str


class WikidataClient(JsonHttpClient):
    provider_name = "wikidata"
    cache_ttl_s = 30 * 24 * 3600

    def __init__(self, *, endpoint: str, user_agent: str, **kwargs: Any):
        self.endpoint = endpoint
        super().__init__(
            base_url=endpoint,
            user_agent=user_agent,
            headers={"Accept": "application/sparql-results+json"},
            **kwargs,
        )

    def dates_for_mbids(
        self,
        recording_mbid: str | None,
        release_group_mbid: str | None,
        *,
        refresh: bool = False,
    ) -> list[WikidataDate]:
        mbids = [mbid for mbid in (recording_mbid, release_group_mbid) if mbid]
        if not mbids:
            return []
        values = " ".join(f'"{mbid}"' for mbid in mbids)
        query = f"""
SELECT ?item ?date WHERE {{
  VALUES ?mbid {{ {values} }}
  {{ ?item wdt:P4404 ?mbid . }}
  UNION
  {{ ?item wdt:P436 ?mbid . }}
  OPTIONAL {{ ?item wdt:P577 ?date . }}
}}
""".strip()
        data = self.get_json(
            self.endpoint,
            {"query": query, "format": "json"},
            use_cache=not refresh,
        )
        bindings = (((data or {}).get("results") or {}).get("bindings")) or []
        found: dict[tuple[str, str], WikidataDate] = {}
        for row in bindings:
            uri = (row.get("item") or {}).get("value")
            date_value = (row.get("date") or {}).get("value")
            if not uri or not date_value:
                continue
            parsed = _year_from_wikidata_time(str(date_value))
            if not parsed:
                continue
            year, date_str = parsed
            qid = _qid_from_uri(str(uri))
            found[(qid, date_str)] = WikidataDate(
                qid=qid,
                year=year,
                date=date_str,
                url=f"https://www.wikidata.org/wiki/{qid}",
            )
        return sorted(found.values(), key=lambda item: (item.qid, item.date))
