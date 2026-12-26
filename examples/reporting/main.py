"""Test a reporting service without replacing global configuration.

Run: uv run python examples/reporting/main.py

A report depends on a repository, which depends on the named data source.
The container validates this chain before building any objects. Singleton
factories normally cache both layers; override creates an isolated view that
also rebuilds affected parents. The same report query reads fixture data in
the test block and the original source again afterwards. No registry or network
is needed when an internal service only needs dependency resolution.
"""

import json
from dataclasses import dataclass
from typing import Annotated

import anyio

from fastinvoke import DependencyContainer, Depends


@dataclass(frozen=True)
class Repository:
    rows: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    repository: Repository

    def latest(self) -> str:
        return self.repository.rows[-1]


def repository(rows: Annotated[tuple, Depends("source")]) -> Repository:
    return Repository(rows)


def report(store: Annotated[Repository, Depends()]) -> Report:
    return Report(store)


async def main() -> None:
    async with DependencyContainer() as services:
        services.register_singleton(tuple, ("production",), name="source")
        services.register_factory(Repository, repository)
        services.register_factory(Report, report)
        services.validate()
        original = await services.resolve(Report)
        with services.override(tuple, ("fixture",), name="source"):
            test = await services.resolve(Report)
        restored = await services.resolve(Report)
        if original is not restored or test is original:
            raise RuntimeError("Unexpected report cache lifetime")
        print(json.dumps([original.latest(), test.latest(), restored.latest()]))


if __name__ == "__main__":
    anyio.run(main)
