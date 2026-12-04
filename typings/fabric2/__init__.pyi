from collections.abc import Callable
from typing import Any, overload

from invoke.context import Context
from invoke.runners import Result
from invoke.tasks import Task as _InvokeTask

class Connection(Context):
    host: str
    user: str
    port: int
    def __init__(
        self,
        host: str,
        user: str | None = None,
        port: int | None = None,
        **kwargs: Any,
    ) -> None: ...
    def run(self, command: str, **kwargs: Any) -> Result: ...
    def sudo(self, command: str, **kwargs: Any) -> Result: ...

class Task[F: Callable[..., object]](_InvokeTask[F]): ...

@overload
def task[F: Callable[..., object]](func: F, /) -> Task[F]: ...
@overload
def task[F: Callable[..., object]](
    *,
    help: dict[str, str] | None = None,
    **kwargs: Any,
) -> Callable[[F], Task[F]]: ...
