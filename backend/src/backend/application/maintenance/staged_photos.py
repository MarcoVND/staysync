from backend.application.maintenance.store_maintenance_photo import StoreMaintenancePhoto


class StagedMaintenancePhotos:
    """The photos a request stored and whose transaction has not been committed yet (HU-28).

    The file and the database cannot share a transaction, so the photo is stored first and stays «staged»
    until the commit: whoever owns the transaction calls `confirm` right after it, and `discard_unconfirmed`
    when the request ends. Whatever fails in between (a rule, the insert or the commit itself) leaves no
    orphan file, and a problem AFTER the commit never deletes the photo of a saved report.
    """

    def __init__(self, store: StoreMaintenancePhoto) -> None:
        self._store = store
        self._staged: list[str] = []

    async def store(self, hotel_id: int, content: bytes) -> str:
        path = await self._store.execute(hotel_id, content)
        self._staged.append(path)
        return path

    def confirm(self) -> None:
        self._staged.clear()

    async def discard_unconfirmed(self) -> None:
        while self._staged:
            await self._store.discard(self._staged.pop())
