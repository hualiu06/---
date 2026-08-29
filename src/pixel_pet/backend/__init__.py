"""Local administration backend used to simulate the library system."""

from .model import LibraryLoan
from .repository import JsonBackendRepository
from .service import BackendService

__all__ = ["BackendService", "JsonBackendRepository", "LibraryLoan"]
from .tcp_client import TcpLibraryClient
from .tcp_server import TcpLibraryServer

__all__ = ["TcpLibraryClient", "TcpLibraryServer"]
