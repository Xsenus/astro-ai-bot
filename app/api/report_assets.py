"""Выдаёт версии публичных PDF по ссылкам витрины и читалки."""

import re
from asyncio import to_thread

from starlette.datastructures import QueryParams
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.services.reports.samples import report_sample_asset_file, sample_directory


_SAMPLE_PATH = re.compile(r"samples/(?:(worksheets)/)?([a-z_][a-z0-9_]{0,63})\.pdf")


class ReportAssets(StaticFiles):
    """Оставляет URL образцов прежними и учитывает указанную версию."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Выдаёт PDF. Долгий кеш разрешён только для закреплённой версии."""
        relative = path.replace("\\", "/")
        sample = _SAMPLE_PATH.fullmatch(relative)
        if not sample:
            if relative == "samples/reading.json":
                directory = await to_thread(sample_directory)
                if directory.name != "samples":
                    path = f"samples/{directory.name}/reading.json"
            response = await super().get_response(path, scope)
            if relative == "samples/reading.json":
                response.headers["Cache-Control"] = "no-cache"
                response.headers["Vary"] = "Cookie, X-Astro-Language"
            return response
        if scope["method"] not in ("GET", "HEAD"):
            raise HTTPException(status_code=405)
        worksheet, code = sample.groups()
        version = QueryParams(scope.get("query_string", b"")).get("v")
        asset = await to_thread(report_sample_asset_file, code, worksheet=bool(worksheet), version=version)
        if asset is None:
            raise HTTPException(status_code=404)
        try:
            stat = await to_thread(asset.stat)
        except FileNotFoundError:
            raise HTTPException(status_code=404) from None
        response = self.file_response(asset, stat, scope)
        response.headers["Vary"] = "Cookie, X-Astro-Language"
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if version else "no-cache"
        return response
